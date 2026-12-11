"""PV51 physical lab. Operator-run only; never grants runtime admission."""

import argparse
import hashlib
import json
import pathlib
import re
import shlex
import statistics
import subprocess
import time
import unittest

MODEL_SHA = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"
FILES = ("triade_htp_bench", "libggml-htp-v73.so")
CASES = ("color", "arithmetic", "classification", "spanish")
MODES = ("cpu-no-fa", "htp")


def parse_trial(log, rc, mode):
    rows = re.findall(
        r"^BENCH mode=(\S+) valid=(\d+) prompt_tokens=(\d+) generated_tokens=(\d+)"
        r" elapsed_ms=(\d+) peak_rss_kib=(\d+) requested_gpu_layers=(-?\d+)\s*$",
        log,
        re.MULTILINE,
    )
    raw = re.findall(r"^BENCH_OUTPUT_HEX=([0-9a-f]+)\s*$", log, re.MULTILINE)
    offload = re.findall(r"offloaded (\d+)/(\d+) layers to GPU", log)
    htp = re.findall(r"HTP0(?::\d+)? model buffer size\s*=\s*([0-9.]+)\s*MiB", log)
    session = bool(re.search(r"ggml-hex:\s+HTP0(?::\d+)? new session\s*:", log))
    op = bool(
        re.search(r"ggml-hex:\s+HTP0(?::\d+)? profile-op\s+.*?usec\s+[1-9]\d*", log)
    )
    layers = int(offload[-1][0]) if offload else 0
    buffer = max(map(float, htp), default=0)
    result = {
        "exit_code": rc,
        "correct": False,
        "offload_observed": False,
        "htp_profile_observed": op,
        "htp_session": session,
        "layers": layers,
        "htp_model_mib": buffer,
        "elapsed_ms": None,
        "peak_rss_kib": None,
        "passed": False,
    }
    if len(rows) != 1 or len(raw) != 1:
        return result
    device, valid, prompt, generated, elapsed, rss, requested = rows[0]
    prompt, generated, elapsed, rss, requested = map(
        int, (prompt, generated, elapsed, rss, requested)
    )
    result.update(
        correct=rc == 0 and device == mode and valid == "1",
        output_hex=raw[0],
        prompt_tokens=prompt,
        generated_tokens=generated,
        elapsed_ms=elapsed,
        peak_rss_kib=rss,
    )
    result["offload_observed"] = layers > 0 and buffer > 0 and session
    route_ok = (
        (requested == -1 and result["offload_observed"] and op)
        if mode == "htp"
        else (requested == 0 and layers == 0 and buffer == 0 and not op)
    )
    result["passed"] = bool(
        result["correct"]
        and route_ok
        and 0 < elapsed <= 180000
        and 0 < rss <= 65536 * 1024
        and 0 < prompt <= 512
        and 0 < generated <= 16
    )
    return result


def adb(*args, timeout=30):
    return subprocess.run(
        ["adb", *args],
        capture_output=True,
        text=True,
        errors="replace",
        timeout=timeout,
        check=False,
    )


def shell(command, timeout=30):
    p = adb("shell", command, timeout=timeout)
    if p.returncode:
        raise RuntimeError("ADB shell failed: " + p.stderr[-500:])
    return p.stdout


def telemetry():
    mem = shell("grep MemAvailable /proc/meminfo")
    thermal = shell("dumpsys thermalservice")
    battery = shell("dumpsys battery")
    m = re.search(r"MemAvailable:\s*(\d+)", mem)
    t = re.search(r"Thermal Status:\s*(\d+)", thermal, re.IGNORECASE)
    level = re.search(r"^\s*level:\s*(\d+)", battery, re.MULTILINE)
    power = re.findall(
        r"^\s*(?:AC|USB|Wireless|Dock) powered:\s*(true|false)",
        battery,
        re.MULTILINE | re.IGNORECASE,
    )
    if not (m and t and level and power):
        raise RuntimeError("Required telemetry unavailable; stop without inference")
    return {
        "available_mib": int(m[1]) // 1024,
        "thermal": int(t[1]),
        "battery_percent": int(level[1]),
        "external": any(x.lower() == "true" for x in power),
    }


def admit(s):
    return (
        s["available_mib"] >= 2048
        and 0 <= s["thermal"] <= 1
        and 30 <= s["battery_percent"] <= 100
        and s["external"]
    )


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def run(args):
    root = pathlib.Path(args.artifact).resolve()
    out = pathlib.Path(args.output).resolve()
    out.mkdir(parents=True, exist_ok=False)
    manifest = {}
    for line in (root / "SHA256SUMS.txt").read_text().splitlines():
        sha, name = line.split()
        if (
            name not in FILES
            or name in manifest
            or not re.fullmatch("[0-9a-f]{64}", sha)
        ):
            raise ValueError("Unexpected checksum entry")
        manifest[name] = sha
    if set(manifest) != set(FILES) or any(
        digest(root / n) != h for n, h in manifest.items()
    ):
        raise ValueError("Artifact digest mismatch")
    if shell("uname -m").strip() != "aarch64":
        raise RuntimeError("ARM64 required")
    model = shlex.quote(args.model)
    if shell("sha256sum " + model, timeout=120).split()[0] != MODEL_SHA:
        raise RuntimeError("Wrong model")
    remote = "/data/local/tmp/triade-pv51-" + str(time.time_ns())
    shell("mkdir -m 700 " + remote)
    for name in FILES:
        p = adb("push", str(root / name), remote + "/" + name, timeout=120)
        if (
            p.returncode
            or shell("sha256sum " + remote + "/" + name).split()[0] != manifest[name]
        ):
            raise RuntimeError("Device artifact digest mismatch")
    shell("chmod 700 " + remote + "/triade_htp_bench")
    report = {
        "scope": "operator_adb_shell_lab",
        "production": False,
        "apk_verified": False,
        "model_sha256": MODEL_SHA,
        "artifact_sha256": manifest,
        "remote": remote,
        "device": shell("getprop ro.soc.model").strip(),
        "trials": [],
        "complete": False,
    }

    def save():
        tmp = out / "summary.tmp"
        tmp.write_text(json.dumps(report, indent=2) + "\n")
        tmp.replace(out / "summary.json")

    save()
    for mode in MODES:
        for case in CASES:
            for rep in range(3):
                before = telemetry()
                if not admit(before):
                    report["stopped"] = "resource_gate_before"
                    save()
                    return 3
                cmd = (
                    f'cd {remote} && export LD_LIBRARY_PATH="$PWD" ADSP_LIBRARY_PATH="$PWD" '
                    'GGML_HEXAGON_LIBHTP_DIR="$PWD" GGML_HEXAGON_PROFILE=1 GGML_HEXAGON_VERBOSE=1 && '
                    f"timeout 180 ./triade_htp_bench {model} {mode} {case} 2>&1"
                )
                try:
                    p = adb("shell", cmd, timeout=200)
                    log, rc = p.stdout + p.stderr, p.returncode
                except subprocess.TimeoutExpired as e:
                    log, rc = as_text(e.stdout) + as_text(e.stderr), 124
                (out / f"{mode}-{case}-{rep}.log").write_text(log)
                trial = parse_trial(log, rc, mode)
                trial.update(mode=mode, case=case, repetition=rep, before=before)
                report["trials"].append(trial)
                save()
                try:
                    trial["after"] = telemetry()
                except (RuntimeError, OSError, ValueError, subprocess.TimeoutExpired):
                    report["stopped"] = "telemetry_after_unavailable"
                    save()
                    return 3
                save()
                print(
                    mode, case, rep, "PASS" if trial["passed"] else "FAIL", flush=True
                )
                if not trial["passed"] or not admit(trial["after"]):
                    report["stopped"] = "failed_trial_or_resource_gate"
                    save()
                    return 3
    report["complete"] = len(report["trials"]) == 24 and all(
        t["passed"] for t in report["trials"]
    )
    report["median_elapsed_ms"] = {
        mode: statistics.median(
            t["elapsed_ms"] for t in report["trials"] if t["mode"] == mode
        )
        for mode in MODES
    }
    save()
    print("PV51_PHYSICAL_SUITE_COMPLETE", report["complete"], "production=false")
    return 0 if report["complete"] else 3


def as_text(x):
    return x.decode(errors="replace") if isinstance(x, bytes) else (x or "")


class ParserTests(unittest.TestCase):
    def fixture(self, mode="htp"):
        requested = -1 if mode == "htp" else 0
        extra = (
            "offloaded 25/25 layers to GPU\nHTP0 model buffer size = 123.5 MiB\n"
            "ggml-hex: HTP0 new session : session-id 0\n"
            "ggml-hex: HTP0 profile-op MUL_MAT|usec 10 cycles 20\n"
            if mode == "htp"
            else ""
        )
        return extra + (
            "BENCH_OUTPUT_HEX=626c7565\n"
            f"BENCH mode={mode} valid=1 prompt_tokens=20 generated_tokens=1 "
            f"elapsed_ms=1000 peak_rss_kib=800000 requested_gpu_layers={requested}\n"
        )

    def test_cpu_and_htp(self):
        for mode in MODES:
            self.assertTrue(parse_trial(self.fixture(mode), 0, mode)["passed"])

    def test_fail_closed(self):
        log = self.fixture()
        for bad in (
            log.replace("profile-op", "other"),
            log.replace("valid=1", "valid=0"),
            log.replace("25/25", "0/25"),
            log + log,
            log.replace("123.5", "0"),
        ):
            self.assertFalse(parse_trial(bad, 0, "htp")["passed"])
        self.assertFalse(parse_trial(log, 137, "htp")["passed"])
        self.assertFalse(parse_trial(log, 0, "cpu-no-fa")["passed"])

    def test_gate(self):
        good = {
            "available_mib": 2048,
            "thermal": 1,
            "battery_percent": 30,
            "external": True,
        }
        self.assertTrue(admit(good))
        for change in (
            {"available_mib": 2047},
            {"thermal": 2},
            {"external": False},
            {"battery_percent": 29},
        ):
            self.assertFalse(admit({**good, **change}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--artifact")
    parser.add_argument("--output")
    parser.add_argument("--model", default="/sdcard/Download/TRIADE_MODELOS/qwen.gguf")
    args = parser.parse_args()
    if args.self_test:
        unittest.main(argv=["pv51"], exit=True)
    if not args.artifact or not args.output:
        parser.error("--artifact and --output required")
    raise SystemExit(run(args))
