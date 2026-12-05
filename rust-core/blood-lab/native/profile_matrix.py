"""Isolated profiles: correctness before speed, no physical-GPU claims."""

import json
import os
import pathlib
import re
import statistics
import subprocess
import sys

root = pathlib.Path(sys.argv[1])
profiles = {
    "cpu": ("cpu", {}),
    "cpu-no-fa": ("cpu-no-fa", {}),
    "vulkan-default": ("vulkan", {}),
    "vulkan-no-fa": ("safe-all", {}),
    "vulkan-safe-all": (
        "safe-all",
        {
            "GGML_VK_DISABLE_FUSION": "1",
            "GGML_VK_DISABLE_COOPMAT": "1",
            "GGML_VK_DISABLE_F16": "1",
        },
    ),
    "vulkan-safe-4": (
        "safe-4",
        {
            "GGML_VK_DISABLE_FUSION": "1",
            "GGML_VK_DISABLE_COOPMAT": "1",
            "GGML_VK_DISABLE_F16": "1",
        },
    ),
    "vulkan-safe-12": (
        "safe-12",
        {
            "GGML_VK_DISABLE_FUSION": "1",
            "GGML_VK_DISABLE_COOPMAT": "1",
            "GGML_VK_DISABLE_F16": "1",
        },
    ),
}
report = {
    "physical_gpu": False,
    "android": False,
    "scope": "fixed color smoke test",
    "profiles": {},
}
for name, (mode, flags) in profiles.items():
    samples = []
    for rep in range(1, 4):
        stdout = root / f"{name}-{rep}.txt"
        stderr = root / f"{name}-{rep}.log"
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith("GGML_VK_") or k == "GGML_VK_VISIBLE_DEVICES"
        }
        env.update(flags)
        with stdout.open("w") as out, stderr.open("w") as err:
            try:
                proc = subprocess.run(
                    [
                        str(root / "build/triade_backend_bench"),
                        str(root / "qwen.gguf"),
                        mode,
                    ],
                    check=False,
                    env=env,
                    stdout=out,
                    stderr=err,
                    timeout=180,
                )
                rc = proc.returncode
            except subprocess.TimeoutExpired:
                rc = 124
        log = stderr.read_text(errors="replace")
        receipt = stdout.read_text(errors="replace").strip()
        offload = re.search(r"offloaded (\d+)/(\d+) layers to GPU", log)
        layers = int(offload.group(1)) if offload else 0
        buffer = re.search(
            r"Vulkan\d+ model buffer size =\s*([0-9.]+)", log, re.IGNORECASE
        )
        buffer_mib = float(buffer.group(1)) if buffer else 0
        time = re.search(r"\belapsed_ms=(\d+)", receipt)
        rss = re.search(r"\bpeak_rss_kib=(\d+)", receipt)
        raw = re.search(r"BENCH_OUTPUT_HEX=([0-9a-f]+)", log)
        valid = rc == 0 and " valid=1 " in receipt
        gpu = name.startswith("vulkan")
        verified = valid and (
            (layers > 0 and buffer_mib > 0) if gpu else layers == 0 and buffer_mib == 0
        )
        samples.append(
            {
                "rep": rep,
                "rc": rc,
                "valid": valid,
                "verified": verified,
                "layers": layers,
                "buffer_mib": buffer_mib,
                "elapsed_ms": int(time.group(1)) if time else None,
                "peak_rss_kib": int(rss.group(1)) if rss else None,
                "output_hex": raw.group(1) if raw else None,
            }
        )
        print(name, samples[-1], flush=True)
        if not verified:
            break  # fail-fast within profile, continue different profiles
    passed = len(samples) == 3 and all(s["verified"] for s in samples)
    report["profiles"][name] = {
        "passed": passed,
        "flags": flags,
        "samples": samples,
        "median_elapsed_ms": statistics.median(s["elapsed_ms"] for s in samples)
        if passed
        else None,
    }
    (root / "profile-summary.json").write_text(json.dumps(report, indent=2) + "\n")
passed = [
    n for n, p in report["profiles"].items() if n.startswith("vulkan") and p["passed"]
]
report["validated_smoke_profiles"] = passed
(root / "profile-summary.json").write_text(json.dumps(report, indent=2) + "\n")
if not all(report["profiles"][n]["passed"] for n in ("cpu", "cpu-no-fa")) or not passed:
    raise SystemExit("PROFILE_MATRIX_NO_VALIDATED_GPU_ROUTE")
print("PROFILE_MATRIX_PASS software_vulkan=true physical_gpu=false production=false")
