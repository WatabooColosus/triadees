"""H13.87 controlled comparison on software Vulkan, never physical attestation."""

import json
import os
import pathlib
import re
import statistics
import subprocess
import sys

exe, model, out = map(pathlib.Path, sys.argv[1:])
out.mkdir(exist_ok=True)
report = {
    "environment": "software_vulkan",
    "physical_gpu": False,
    "production": False,
    "activation_allowed": False,
    "profiles": {},
}
cases = ("color", "arithmetic", "classification", "spanish")
safe = {
    "GGML_VK_DISABLE_FUSION": "1",
    "GGML_VK_DISABLE_COOPMAT": "1",
    "GGML_VK_DISABLE_F16": "1",
}
for mode in ("cpu", "safe-all", "safe-12"):
    rows = []
    for case in cases:
        for rep in range(3):
            prefix = out / f"{mode}-{case}-{rep}"
            env = {k: v for k, v in os.environ.items() if not k.startswith("GGML_VK_")}
            if mode != "cpu":
                env.update(safe)
                # llama.cpp excludes CPU-type Vulkan devices by default.
                # The workflow pins the lavapipe-only ICD, so index 0 is explicit.
                env["GGML_VK_VISIBLE_DEVICES"] = "0"
            with (
                prefix.with_suffix(".txt").open("w") as stdout,
                prefix.with_suffix(".log").open("w") as stderr,
            ):
                try:
                    rc = subprocess.run(
                        [str(exe.resolve()), str(model.resolve()), mode, case],
                        check=False,
                        env=env,
                        stdout=stdout,
                        stderr=stderr,
                        timeout=180,
                    ).returncode
                except subprocess.TimeoutExpired:
                    rc = 124
            log = prefix.with_suffix(".log").read_text(errors="replace")
            receipt = prefix.with_suffix(".txt").read_text(errors="replace")
            fields = dict(re.findall(r"(\w+)=(-?\d+)", receipt))
            layers = re.search(r"offloaded (\d+)/(\d+) layers to GPU", log)
            buffer = re.search(
                r"Vulkan\d+ model buffer size =\s*([0-9.]+)", log, re.IGNORECASE
            )
            offload = bool(
                layers and int(layers[1]) > 0 and buffer and float(buffer[1]) > 0
            )
            correct = rc == 0 and fields.get("valid") == "1"
            elapsed = int(fields.get("elapsed_ms", "0"))
            rss = int(fields.get("peak_rss_kib", "0"))
            verified = (
                correct and elapsed > 0 and rss > 0 and (offload == (mode != "cpu"))
            )
            print(
                f"{mode} {case} rep={rep} rc={rc} correct={correct} offload={offload} ms={elapsed} rss={rss}",
                flush=True,
            )
            if rc != 0:
                print(log[-1800:], flush=True)
            rows.append(
                {
                    "case": case,
                    "rep": rep,
                    "rc": rc,
                    "correct": correct,
                    "offload": offload,
                    "elapsed_ms": elapsed,
                    "peak_rss_kib": rss,
                    "verified": verified,
                }
            )
    passed = len(rows) == 12 and all(r["verified"] for r in rows)
    report["profiles"][mode] = {
        "complete": passed,
        "rows": rows,
        "median_ms": statistics.median(r["elapsed_ms"] for r in rows)
        if passed
        else None,
    }
    (out / "comparison.json").write_text(json.dumps(report, indent=2) + "\n")
cpu = report["profiles"]["cpu"]
assert cpu["complete"], "CPU baseline failed"
report["validated_software_profiles"] = [
    p for p in ("safe-all", "safe-12") if report["profiles"][p]["complete"]
]
(out / "comparison.json").write_text(json.dumps(report, indent=2) + "\n")
assert report["validated_software_profiles"], (
    "No validated software Vulkan inference profile"
)
print("H1387_SOFTWARE_VULKAN_PASS physical_gpu=false activation_allowed=false")
