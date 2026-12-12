"""Re-evaluate immutable captured Android output without runtime dependencies."""

import json
import sys
from pathlib import Path

from f1_education_recall_review import NATIVE_SHA, manifest, review_recall


def evaluate(source_path, log_path, instrumentation_path, output):
    source = json.loads(source_path.read_text())
    if log_path.stat().st_size > 1048576:
        raise ValueError("log budget exceeded")
    lines = log_path.read_text().splitlines()
    instrumentation = instrumentation_path.read_text().splitlines()
    complete = "F1_RECALL_COMPLETE cases=16 production=false"
    if (
        instrumentation.count("INSTRUMENTATION_RESULT: stream=" + complete) != 1
        or instrumentation.count("INSTRUMENTATION_CODE: -1") != 1
        or sum(line.endswith(complete) for line in lines) != 1
    ):
        raise ValueError("instrumentation incomplete")
    manifests = [
        line.split("F1_RECALL_MANIFEST ", 1)[1]
        for line in lines
        if "F1_RECALL_MANIFEST " in line
    ]
    anchors = [
        json.loads(line.split("F1_RECALL_PROVENANCE ", 1)[1])
        for line in lines
        if "F1_RECALL_PROVENANCE " in line
    ]
    records = [
        json.loads(line.split("F1_RECALL_RECORD ", 1)[1])
        for line in lines
        if "F1_RECALL_RECORD " in line
    ]
    if (
        manifests != [manifest(source)["contract_sha256"]]
        or len(anchors) != 1
        or anchors[0]["source_sha256"] != NATIVE_SHA
        or not anchors[0]["storage_id"]
        or not anchors[0]["packet_id"]
        or len(records) != 16
    ):
        raise ValueError("capture provenance mismatch")
    evidence = {
        "contract_sha256": manifests[0],
        "production": False,
        "promotion_allowed": False,
        "records": records,
    }
    output.mkdir(parents=True, exist_ok=True)
    (output / "f1-recall-native-evidence.json").write_text(
        json.dumps(evidence, indent=2)
    )
    result = review_recall(source, evidence, storage_id=anchors[0]["storage_id"])
    if result["permanent_learning_demonstrated"] is not False:
        raise ValueError("invalid learning claim")
    (output / "f1-recall-native-review.json").write_text(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    if len(sys.argv) != 5:
        raise ValueError("source, log, instrumentation, output required")
    print(
        "F1_NATIVE_RECALL_REVIEW "
        + json.dumps(evaluate(*(Path(arg) for arg in sys.argv[1:])), sort_keys=True)
    )
