"""Compare raw H6.4 benchmark directories without granting route authority."""

import argparse
import json
import statistics

from review_physical_evidence import CASES, review

IDENTITY = (
    "engine_revision",
    "model_sha256",
    "suite_revision",
    "context_tokens",
    "api",
    "abi",
    "device_model",
    "build_id",
    "benchmark_sha256",
)


def compare(cpu_dir, gpu_dir):
    cpu = review(cpu_dir)
    gpu = review(gpu_dir)
    if cpu["mode"] != "cpu" or gpu["mode"] not in ("safe-all", "safe-12"):
        raise ValueError("expected CPU baseline and Vulkan candidate")
    if not cpu["structural_semantic_pass"] or not gpu["structural_semantic_pass"]:
        raise ValueError("both complete semantic batches are required")
    if any(cpu["metadata"][k] != gpu["metadata"][k] for k in IDENTITY):
        raise ValueError("reported benchmark identity mismatch")

    def median(receipt, case):
        return statistics.median(
            t["elapsed_ms"] for t in receipt["trials"] if t["case"] == case
        )

    cases = {}
    for case in CASES:
        baseline = median(cpu, case)
        candidate = median(gpu, case)
        cases[case] = {
            "cpu_median_ms": baseline,
            "gpu_median_ms": candidate,
            "latency_reduction_pct": round(100 * (1 - candidate / baseline), 2),
        }
    return {
        "schema": "h64-comparison-v1",
        "gpu_mode": gpu["mode"],
        "reported_identity_match": True,
        "physical_attested": False,
        "route_approved": False,
        "journal_import_allowed": False,
        "energy_measured": False,
        "total_gpu_memory_measured": False,
        "cases": cases,
        "all_cases_faster": all(v["latency_reduction_pct"] > 0 for v in cases.values()),
        "cpu_peak_rss_kib": cpu["peak_rss_kib"],
        "gpu_peak_rss_kib": gpu["peak_rss_kib"],
        "cpu_metadata_sha256": cpu["source_sha256"]["metadata.txt"],
        "gpu_metadata_sha256": gpu["source_sha256"]["metadata.txt"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cpu_dir")
    parser.add_argument("gpu_dir")
    args = parser.parse_args()
    try:
        result = compare(args.cpu_dir, args.gpu_dir)
    except (OSError, ValueError) as error:
        print(json.dumps({"error": str(error), "route_approved": False}))
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
