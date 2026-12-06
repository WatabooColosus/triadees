"""H6.4 raw receipt review: structural consistency, never device attestation."""

import argparse
import hashlib
import json
import math
import pathlib
import re
import stat
import statistics

CASES = ("color", "arithmetic", "classification", "spanish")
EXPECTED = {
    "color": {"blue"},
    "arithmetic": {"4"},
    "classification": {"a"},
    "spanish": {"caliente", "cálido"},
}
MODES = {"cpu": 0, "safe-all": -1, "safe-12": 12}
MODEL_HASH = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"
ENGINE_REV = "8b8de44c287ae2390adbb7a6d7e251f514602c43"
FIELDS = {
    "schema",
    "mode",
    "model_sha256",
    "engine_revision",
    "suite_revision",
    "context_tokens",
    "api",
    "abi",
    "device_model",
    "build_id",
    "environment",
    "route_approved",
    "benchmark_sha256",
    "started_utc",
}
RECEIPT = re.compile(
    r"BENCH mode=(cpu|safe-all|safe-12) valid=([01]) "
    r"prompt_tokens=(\d+) generated_tokens=(\d+) elapsed_ms=(\d+) "
    r"peak_rss_kib=(\d+) requested_gpu_layers=(-?\d+)"
)


def read(root, name, limit):
    path = root / name
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
        raise ValueError(f"unsafe or oversized file: {name}")
    with path.open("rb") as handle:
        data = handle.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"oversized file: {name}")
    return data


def review(root):
    root = pathlib.Path(root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("expected a regular evidence directory")
    digests = {}

    def get(name, limit=16384):
        data = read(root, name, limit)
        digests[name] = hashlib.sha256(data).hexdigest()
        return data.decode("utf-8")

    metadata = {}
    for line in get("metadata.txt").splitlines():
        key, sep, value = line.partition("=")
        if not sep or not value or key in metadata:
            raise ValueError("invalid or duplicate metadata")
        metadata[key] = value
    if set(metadata) != FIELDS:
        raise ValueError("unexpected metadata fields")
    mode = metadata["mode"]
    if (
        mode not in MODES
        or metadata["schema"] != "h64-raw-v1"
        or metadata["model_sha256"] != MODEL_HASH
        or metadata["engine_revision"] != ENGINE_REV
        or metadata["suite_revision"] != "four-v2"
        or metadata["context_tokens"] != "1024"
        or metadata["abi"] != "aarch64"
        or not re.fullmatch(r"[0-9]{2,3}", metadata["api"])
        or int(metadata["api"]) < 28
        or metadata["environment"] != "operator-reported-unverified"
        or metadata["route_approved"] != "false"
        or not re.fullmatch(r"[a-f0-9]{64}", metadata["benchmark_sha256"])
    ):
        raise ValueError("metadata contract mismatch")
    status = get("status.txt").strip()
    if status not in {
        "COLLECTION_COMPLETE_UNREVIEWED",
        "TRIAL_FAILED",
        "OPERATOR_STOPPED",
        "INTERRUPTED",
        "INCOMPLETE",
    }:
        raise ValueError("unknown collection status")
    lines = get("trials.tsv").splitlines()
    if not lines or lines[0] != "case\trepetition\texit_code":
        raise ValueError("invalid trial header")
    slots = [(case, rep) for case in CASES for rep in range(3)]
    if len(lines) > 13:
        raise ValueError("too many trials")
    trials = []
    for i, line in enumerate(lines[1:]):
        fields = line.split("\t")
        if len(fields) != 3:
            raise ValueError("invalid trial row")
        case, rep = slots[i]
        if fields[:2] != [case, str(rep)] or not re.fullmatch(r"\d{1,3}", fields[2]):
            raise ValueError("missing, duplicate or reordered trial")
        rc = int(fields[2])
        if rc > 255 or (rc != 0 and i != len(lines) - 2):
            raise ValueError("invalid exit sequence")
        prefix = f"{case}-{rep}"
        get(prefix + ".started", 128)
        stdout = get(prefix + ".txt")
        log = get(prefix + ".log", 2 * 1024 * 1024)
        row = {
            "case": case,
            "repetition": rep,
            "exit_code": rc,
            "correct": False,
            "offload_observed": False,
        }
        match = RECEIPT.fullmatch(stdout.strip())
        outputs = re.findall(r"^BENCH_OUTPUT_HEX=([0-9a-f]+)$", log, re.MULTILINE)
        if match and len(outputs) == 1 and len(outputs[0]) <= 4096:
            answer = bytes.fromhex(outputs[0]).decode("utf-8").lower().strip(" \r\n\t")
            answer = answer.rstrip(". \r\n\t")
            actual_mode, valid, prompt, generated, elapsed, rss, requested = (
                match.groups()
            )
            prompt, generated, elapsed, rss, requested = map(
                int, (prompt, generated, elapsed, rss, requested)
            )
            layer_pairs = re.findall(r"offloaded (\d+)/(\d+) layers to GPU", log)
            buffers = re.findall(
                r"Vulkan\d+ model buffer size\s*=\s*([0-9.]+)\s*MiB",
                log,
                re.IGNORECASE,
            )
            gpu = (
                bool(layer_pairs)
                and len(layer_pairs) == 1
                and all(0 < int(n) <= int(total) for n, total in layer_pairs)
                and (mode != "safe-12" or int(layer_pairs[0][0]) <= 12)
                and len(buffers) == 1
                and all(
                    math.isfinite(float(v)) and 0 < float(v) <= 65536 for v in buffers
                )
            )
            cpu = not buffers and all(int(n) == 0 for n, _ in layer_pairs)
            row.update(
                elapsed_ms=elapsed,
                peak_rss_kib=rss,
                offload_observed=gpu,
                correct=(
                    rc == 0
                    and valid == "1"
                    and actual_mode == mode
                    and requested == MODES[mode]
                    and answer in EXPECTED[case]
                    and 1 <= prompt <= 512
                    and 1 <= generated <= 16
                    and 1 <= elapsed <= 180000
                    and 1 <= rss <= 65536 * 1024
                    and (cpu if mode == "cpu" else gpu)
                ),
            )
        trials.append(row)
    complete = (
        status == "COLLECTION_COMPLETE_UNREVIEWED"
        and len(trials) == 12
        and all(t["correct"] for t in trials)
    )
    if status == "COLLECTION_COMPLETE_UNREVIEWED" and (
        len(trials) != 12 or any(t["exit_code"] for t in trials)
    ):
        raise ValueError("completion claim contradicts trial journal")
    if status == "TRIAL_FAILED" and (not trials or trials[-1]["exit_code"] == 0):
        raise ValueError("failure claim contradicts trial journal")
    return {
        "schema": "h64-review-v1",
        "mode": mode,
        "metadata": metadata,
        "collection_status": status,
        "structural_semantic_pass": complete,
        "physical_attested": False,
        "route_approved": False,
        "journal_import_allowed": False,
        "median_ms": statistics.median(t["elapsed_ms"] for t in trials)
        if complete
        else None,
        "peak_rss_kib": max(t["peak_rss_kib"] for t in trials) if complete else None,
        "trials": trials,
        "source_sha256": digests,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=pathlib.Path)
    args = parser.parse_args()
    try:
        result = review(args.directory)
    except (OSError, ValueError) as error:
        print(json.dumps({"error": str(error), "route_approved": False}))
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["structural_semantic_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
