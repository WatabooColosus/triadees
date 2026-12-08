"""Education admission is cooperative, experimental and bounded."""

import json
import unittest

from echo_metabolic_lab import EchoMetabolicLab
from triade.models.android_native_provider import MODEL_SHA, AndroidNativeProvider


class EchoMetabolicTests(unittest.TestCase):
    def test_denials_and_post_generation_revocation(self):
        reading = {
            "ramMiB": 4096,
            "diskGiB": 10,
            "thermal": 0,
            "batteryPercent": 80,
            "charging": False,
            "cpuCount": 8,
            "lowMemory": False,
            "powerSave": False,
            "ageMillis": 0,
        }
        state = {"allowed": True, "foreground": False, "revoke": False}
        calls = []

        def transport(system, prompt, limit):
            calls.append(limit)
            if state["revoke"]:
                state["foreground"] = True
            return json.dumps(
                {
                    "status": "PASS",
                    "model_sha256": MODEL_SHA,
                    "cpu_threads": 2,
                    "gpu_layers": 0,
                    "context": 1024,
                    "response": "SI",
                    "generated_tokens": 2,
                    "prompt_tokens": 100,
                }
            )

        lab = EchoMetabolicLab(
            AndroidNativeProvider(transport),
            permitted=lambda: state["allowed"],
            foreground_pending=lambda: state["foreground"],
            read_resources=lambda: reading.copy(),
        )
        for key, value in (
            ("ramMiB", 2000),
            ("thermal", 1),
            ("batteryPercent", 40),
            ("ageMillis", 5001),
            ("powerSave", True),
            ("lowMemory", True),
        ):
            with self.subTest(key=key):
                old = reading[key]
                reading[key] = value
                result = lab.step("echo-1", phase="baseline")
                self.assertEqual(result["status"], "DEFERRED")
                self.assertNotIn("report", result)
                reading[key] = old
        for key, value in (("allowed", False), ("foreground", True)):
            old = state[key]
            state[key] = value
            self.assertEqual(
                lab.step("echo-1", phase="baseline")["status"], "DEFERRED"
            )
            state[key] = old
        self.assertEqual(calls, [])
        good = lab.step("echo-1", phase="baseline")
        self.assertEqual(good["status"], "MEASURED")
        self.assertFalse(good["execution_authorized"])
        self.assertTrue(good["report"]["passed"])
        state["revoke"] = True
        discarded = lab.step("echo-1", phase="assisted")
        self.assertEqual(discarded["status"], "DISCARDED")
        self.assertEqual(discarded["reason"], "foreground")
        self.assertNotIn("report", discarded)
        self.assertEqual(calls, [8, 8])
        self.assertEqual(
            lab.step("echo-1", phase="baseline")["status"], "DEFERRED"
        )
        self.assertEqual(calls, [8, 8])
        print("PV27_EDUCATION_METABOLIC_PASS fixture=true native=false")
