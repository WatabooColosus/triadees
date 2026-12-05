"""Measured end-to-end throughput, not decode-only or device VRAM."""

import json
import pathlib
import statistics
import sys

root = pathlib.Path(sys.argv[1])
summary = {
    "physical_gpu": False,
    "android": False,
    "backend": "lavapipe",
    "timing": "model_load_plus_prompt_plus_generation",
    "runs": {},
}
for mode in ("cpu", "vulkan"):
    runs = []
    for rep in range(1, 4):
        (line,) = (root / f"{mode}-{rep}.txt").read_text().splitlines()
        fields = dict(field.split("=", 1) for field in line.split()[1:])
        assert fields["mode"] == mode and fields["valid"] == "1"
        values = {k: int(v) for k, v in fields.items() if k != "mode"}
        assert values["elapsed_ms"] > 0 and values["peak_rss_kib"] > 0
        values["end_to_end_tokens_per_second"] = (
            values["generated_tokens"] * 1000 / values["elapsed_ms"]
        )
        runs.append(values)
    summary["runs"][mode] = {
        "samples": runs,
        "median_elapsed_ms": statistics.median(r["elapsed_ms"] for r in runs),
        "median_peak_rss_kib": statistics.median(r["peak_rss_kib"] for r in runs),
    }
(root / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
print("HOST_VULKAN_BENCH_PASS runs=6 physical_gpu=false android=false production=false")
