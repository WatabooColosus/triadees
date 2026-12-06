"""Synthetic fixtures only; no physical execution or journal authority."""

import pathlib
import tempfile
import unittest

from review_physical_evidence import CASES, ENGINE_REV, MODEL_HASH, review


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = pathlib.Path(self.temp.name)

    def write(self, name, value):
        (self.root / name).write_text(value, encoding="utf-8")

    def fixture(self, mode="cpu"):
        gpu = mode != "cpu"
        self.write(
            "metadata.txt",
            "\n".join(
                [
                    "schema=h64-raw-v1",
                    f"mode={mode}",
                    f"model_sha256={MODEL_HASH}",
                    f"engine_revision={ENGINE_REV}",
                    "suite_revision=four-v2",
                    "context_tokens=1024",
                    "api=35",
                    "abi=aarch64",
                    "device_model=FIXTURE",
                    "build_id=FIXTURE",
                    "environment=operator-reported-unverified",
                    "route_approved=false",
                    "benchmark_sha256=" + "a" * 64,
                    "started_utc=2026-12-05T00:00:00Z",
                ]
            )
            + "\n",
        )
        lines = ["case\trepetition\texit_code"]
        for case, answer in zip(CASES, ("blue", "4", "a", "cálido")):
            for rep in range(3):
                prefix = f"{case}-{rep}"
                lines.append(f"{case}\t{rep}\t0")
                self.write(prefix + ".started", "2026-12-05T00:00:00Z\n")
                self.write(
                    prefix + ".txt",
                    f"BENCH mode={mode} valid=1 prompt_tokens=12 generated_tokens=1 "
                    f"elapsed_ms=600 peak_rss_kib=512000 requested_gpu_layers={12 if mode == 'safe-12' else -1 if gpu else 0}\n",
                )
                self.write(
                    prefix + ".log",
                    f"BENCH_OUTPUT_HEX={answer.encode().hex()}\n"
                    + (
                        "offloaded 12/20 layers to GPU\nVulkan0 model buffer size = 12.0 MiB\n"
                        if gpu
                        else ""
                    ),
                )
        self.write("trials.tsv", "\n".join(lines) + "\n")
        self.write("status.txt", "COLLECTION_COMPLETE_UNREVIEWED\n")

    def test_cpu_complete_never_attested(self):
        self.fixture()
        result = review(self.root)
        self.assertTrue(result["structural_semantic_pass"])
        self.assertFalse(result["physical_attested"])
        self.assertFalse(result["route_approved"])
        self.assertFalse(result["journal_import_allowed"])

    def test_gpu_requires_offload(self):
        self.fixture("safe-all")
        self.assertTrue(review(self.root)["structural_semantic_pass"])
        self.write("color-0.log", "BENCH_OUTPUT_HEX=626c7565\n")
        self.assertFalse(review(self.root)["structural_semantic_pass"])

    def test_partial_profile_limit(self):
        self.fixture("safe-12")
        self.assertTrue(review(self.root)["structural_semantic_pass"])
        self.write(
            "color-0.log",
            "BENCH_OUTPUT_HEX=626c7565\n"
            "offloaded 13/20 layers to GPU\n"
            "Vulkan0 model buffer size = 12.0 MiB\n",
        )
        self.assertFalse(review(self.root)["structural_semantic_pass"])

    def test_wrong_answer_even_with_valid_flag(self):
        self.fixture()
        self.write("color-0.log", "BENCH_OUTPUT_HEX=726564\n")
        self.assertFalse(review(self.root)["structural_semantic_pass"])

    def test_duplicate_and_missing(self):
        self.fixture()
        p = self.root / "trials.tsv"
        self.write("trials.tsv", p.read_text().replace("color\t1\t0", "color\t0\t0"))
        with self.assertRaises(ValueError):
            review(self.root)
        self.fixture()
        self.write("trials.tsv", "case\trepetition\texit_code\n")
        with self.assertRaises(ValueError):
            review(self.root)

    def test_failure_retained(self):
        self.fixture()
        self.write("status.txt", "TRIAL_FAILED\n")
        self.write("trials.tsv", "case\trepetition\texit_code\ncolor\t0\t124\n")
        self.write("color-0.txt", "")
        result = review(self.root)
        self.assertFalse(result["structural_semantic_pass"])
        self.assertEqual(result["trials"][0]["exit_code"], 124)

    def test_reject_symlink_and_model_mismatch(self):
        self.fixture()
        (self.root / "color-0.log").unlink()
        (self.root / "color-0.log").symlink_to("metadata.txt")
        with self.assertRaises(ValueError):
            review(self.root)
        (self.root / "color-0.log").unlink()
        self.fixture()
        p = self.root / "metadata.txt"
        self.write("metadata.txt", p.read_text().replace(MODEL_HASH, "0" * 64))
        with self.assertRaises(ValueError):
            review(self.root)


if __name__ == "__main__":
    unittest.main()
