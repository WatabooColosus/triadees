"""Exploratory ablation and strict multi-case regression; software Vulkan only."""

import itertools
import json
import os
import pathlib
import re
import statistics
import subprocess
import sys

root = pathlib.Path(sys.argv[1])
flags = ["GGML_VK_DISABLE_FUSION", "GGML_VK_DISABLE_COOPMAT", "GGML_VK_DISABLE_F16"]
safe = dict.fromkeys(flags, "1")
profiles = {
    "cpu": ("cpu", {}),
    "cpu-no-fa": ("cpu-no-fa", {}),
    "vulkan-safe-all": ("safe-all", safe),
    "vulkan-safe-12": ("safe-12", safe),
}
# With Flash Attention already disabled, explore which conservative
# flags are necessary. These are exploratory, not deployment defaults.
for n in range(3):
    for subset in itertools.combinations(flags, n):
        label = "ablation-" + (
            "-".join(flags.index(k).__str__() for k in subset) or "none"
        )
        profiles[label] = ("safe-all", dict.fromkeys(subset, "1"))
cases = ("color", "arithmetic", "classification", "spanish")
report = {
    "physical_gpu": False,
    "android": False,
    "engine": "8b8de44c287ae2390adbb7a6d7e251f514602c43",
    "model_sha256": "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db",
    "profiles": {},
    "cases": cases,
    "selection_approved": False,
}


def save():
    (root / "regression-summary.json").write_text(json.dumps(report, indent=2) + "\n")


for name, (mode, options) in profiles.items():
    samples = []
    gpu = not name.startswith("cpu")
    # Complete three independent executions per case for the known
    # candidates; ablations use one color test for diagnosis only.
    exploratory = name.startswith("ablation-")
    selected_cases = ("color",) if exploratory else cases
    repetitions = 1 if exploratory else 3
    for case in selected_cases:
        for rep in range(1, repetitions + 1):
            prefix = f"{name}-{case}-{rep}"
            stdout, stderr = root / f"{prefix}.txt", root / f"{prefix}.log"
            env = {
                k: v
                for k, v in os.environ.items()
                if not k.startswith("GGML_VK_") or k == "GGML_VK_VISIBLE_DEVICES"
            }
            env.update(options)
            with stdout.open("w") as out, stderr.open("w") as err:
                try:
                    rc = subprocess.run(
                        [
                            str(root / "build/triade_backend_bench"),
                            str(root / "qwen.gguf"),
                            mode,
                            case,
                        ],
                        check=False,
                        stdout=out,
                        stderr=err,
                        env=env,
                        timeout=180,
                    ).returncode
                except subprocess.TimeoutExpired:
                    rc = 124
            log = stderr.read_text(errors="replace")
            receipt = stdout.read_text(errors="replace")
            offload = re.search(r"offloaded (\d+)/(\d+) layers to GPU", log)
            layers = int(offload.group(1)) if offload else 0
            buffer = re.search(
                r"Vulkan\d+ model buffer size =\s*([0-9.]+)", log, re.IGNORECASE
            )
            mib = float(buffer.group(1)) if buffer else 0
            elapsed = re.search(r"\belapsed_ms=(\d+)", receipt)
            rss = re.search(r"\bpeak_rss_kib=(\d+)", receipt)
            output = re.search(r"BENCH_OUTPUT_HEX=([0-9a-f]+)", log)
            correct = rc == 0 and " valid=1 " in receipt
            verified = correct and (
                (layers > 0 and mib > 0) if gpu else layers == 0 and mib == 0
            )
            sample = {
                "case": case,
                "rep": rep,
                "rc": rc,
                "correct": correct,
                "verified": verified,
                "layers": layers,
                "buffer_mib": mib,
                "elapsed_ms": int(elapsed.group(1)) if elapsed else None,
                "peak_rss_kib": int(rss.group(1)) if rss else None,
                "output_hex": output.group(1) if output else None,
            }
            samples.append(sample)
            print(name, sample, flush=True)
            if exploratory and not verified:
                break
        # Full candidate cases are always completed to measure regression rate.
    passed = len(samples) == len(selected_cases) * repetitions and all(
        s["verified"] for s in samples
    )
    report["profiles"][name] = {
        "mode": mode,
        "flags": options,
        "exploratory": exploratory,
        "passed": passed,
        "samples": samples,
        "median_ms": statistics.median(s["elapsed_ms"] for s in samples)
        if passed
        else None,
    }
    save()
passed = [
    name
    for name in ("vulkan-safe-all", "vulkan-safe-12")
    if report["profiles"][name]["passed"]
]
report["regression_candidates"] = passed
save()
if not all(report["profiles"][name]["passed"] for name in ("cpu", "cpu-no-fa")):
    raise SystemExit("CPU_BASELINE_NOT_VALIDATED: benchmark cannot certify GPU")
if not passed:
    raise SystemExit("GPU_PROFILE_REGRESSION_FAILED")
print(
    "GPU_PROFILE_REGRESSION_PASS cases=4 repetitions=3 software_vulkan=true physical_gpu=false production=false"
)
