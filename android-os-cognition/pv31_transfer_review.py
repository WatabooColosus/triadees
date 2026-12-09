"""Independent offline review of native transfer observations."""

import json
import sys
from hashlib import sha256
from pathlib import Path

from pv31_independent_review import MODEL_SHA, digest
from pv31_transfer_evaluation import CASES, manifest, score


def verify(evidence):
    if (
        evidence["scope"] != "pv31_native_transfer_instrumentation"
        or evidence["completed"] != len(CASES)
        or len(evidence["records"]) != len(CASES)
        or evidence["scope_released"] is not True
        or evidence["production"] is not False
        or evidence["physical_device_verified"] is not False
        or evidence["learning_admitted"] is not False
    ):
        raise ValueError("transfer evidence contract mismatch")
    contract = manifest()["manifest_sha256"]
    measurements = []
    for index, (case, record) in enumerate(
        zip(CASES, evidence["records"], strict=True)
    ):
        receipt = record["receipt"]
        report = receipt["report"]
        call = record["native_call"]
        raw = call["synthetic_answer"]
        if not isinstance(raw, str) or not 1 <= len(raw.encode("utf-8")) <= 4096:
            raise ValueError("transfer answer invalid")
        observed = {"si": True, "sí": True, "no": False}.get(raw.strip().casefold())
        if (
            receipt["status"] != "MEASURED"
            or receipt["transport_calls"] != 1
            or receipt["transfer_index"] != index
            or receipt["transfer_manifest_sha256"] != contract
            or receipt["recovery"]["status"] != "REST"
            or report["case_id"] != case[0]
            or report["phase"] != "unassisted_repeat"
            or report["expected"] is not case[3]
            or report["observed"] is not observed
            or report["passed"] is not (observed is case[3])
            or report["status"] != ("unscorable" if observed is None else "scored")
            or report["curriculum_sha256"] is not None
            or report["answer_sha256"] != sha256(raw.encode("utf-8")).hexdigest()
            or report["generation_ok"] is not True
            or report["weights_updated"] is not False
            or report["learning_demonstrated"] is not False
            or report["promotion_allowed"] is not False
            or call["role"] != "educator"
            or call["status"] != "PASS"
            or call["model_sha256"] != MODEL_SHA
            or (call["cpu_threads"], call["gpu_layers"], call["context"])
            != (2, 0, 1024)
            or type(call["generated_tokens"]) is not int
            or not 1 <= call["generated_tokens"] <= 8
            or type(call["prompt_tokens"]) is not int
            or not 1 <= call["prompt_tokens"] <= 512
            or report["generated_tokens"] != call["generated_tokens"]
            or report["prompt_tokens"] != call["prompt_tokens"]
            or any(
                receipt.get(flag) is not False
                for flag in (
                    "production",
                    "native_execution_attested",
                    "learning_admitted",
                    "promotion_allowed",
                )
            )
        ):
            raise ValueError(f"transfer measurement mismatch at index {index}")
        measurements.append({"case_id": case[0], "answer": raw})
    return {
        **score(measurements, contract),
        "input_sha256": digest(evidence),
        "model_calls": 0,
        "native_attestation_independent": False,
    }


if __name__ == "__main__":
    path = Path(sys.argv[1])
    if path.stat().st_size > 1048576:
        raise ValueError("transfer evidence exceeds budget")
    print(json.dumps(verify(json.loads(path.read_text(encoding="utf-8")))))
