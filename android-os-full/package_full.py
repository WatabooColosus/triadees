"""Stage tracked Python/SQL sources for an isolated Full Runner package test.

No production data, models, credentials or APK release is produced here.
"""

import hashlib
import json
import subprocess
import sys
from pathlib import Path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def package(source, target):
    source = Path(source).resolve()
    target = Path(target).resolve()
    if target.exists() or target.is_relative_to(source):
        raise ValueError("fresh destination outside repository required")
    tracked = (
        subprocess.check_output(
            ["git", "-C", str(source), "ls-files", "-z", "--", "triade"]
        )
        .decode("utf-8")
        .split("\0")
    )
    target.mkdir(parents=True)
    manifest = {}
    for relative in sorted(filter(None, tracked)):
        path = Path(relative)
        if path.suffix not in {".py", ".sql"}:
            continue
        if any(part.startswith(".") for part in path.parts):
            continue
        src = source / path
        if src.is_symlink() or not src.is_file():
            raise ValueError("unexpected source type: " + relative)
        dst = target / path
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(src.read_bytes())
        manifest[relative] = digest(dst)
        assert manifest[relative] == digest(src)
    for relative, dest in (
        (
            "android-os-bridge/android_native_provider.py",
            "triade/models/android_native_provider.py",
        ),
        ("android-os-full/verify_runner.py", "verify_runner.py"),
        ("android-os-full/platform_adapters.py", "platform_adapters.py"),
    ):
        src, dst = source / relative, target / dest
        assert not src.is_symlink()
        if dst.exists():
            raise ValueError("unexpected source collision: " + dest)
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(src.read_bytes())
        manifest[dest] = digest(dst)
    for required in (
        "triade/core/runner.py",
        "triade/memory/schemas.sql",
        "triade/memory/migrations/001_9A_semantic_memory.sql",
    ):
        assert required in manifest, required
    report = {
        "profile": "full_source_host_staging",
        "file_count": len(manifest),
        "sql_count": sum(name.endswith(".sql") for name in manifest),
        "sha256": manifest,
        "android_certified": False,
    }
    (target / "FULL_PACKAGE_MANIFEST.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    print("FULL_PACKAGE_FILES:", len(manifest))
    print("FULL_PACKAGE_SQL:", report["sql_count"])


if __name__ == "__main__":
    package(sys.argv[1], sys.argv[2])
