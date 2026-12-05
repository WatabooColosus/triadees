"""Entry point exclusively for the isolated Android certification activity."""

import hashlib
import json
import os
import sys
import zipfile
from pathlib import Path
from tempfile import mkdtemp


def run(archive, cache, telemetry_json, transport):
    if not hasattr(sys, "getandroidapilevel"):
        raise RuntimeError("Android runtime required")
    if any(name == "triade" or name.startswith("triade.") for name in sys.modules):
        raise RuntimeError("Full Runner requires a fresh isolated Python process")
    root = Path(mkdtemp(prefix="full-probe-", dir=cache)).resolve()
    package = root / "package"
    package.mkdir()
    with zipfile.ZipFile(archive) as bundle:
        manifest = json.loads(bundle.read("FULL_PACKAGE_MANIFEST.json"))
        expected = manifest["sha256"]
        names = bundle.namelist()
        if len(names) != len(set(names)):
            raise ValueError("duplicate package entries")
        if set(names) != set(expected) | {"FULL_PACKAGE_MANIFEST.json"}:
            raise ValueError("package entries differ from manifest")
        if (
            len(expected) > 1000
            or sum(i.file_size for i in bundle.infolist()) > 64 * 1024**2
        ):
            raise ValueError("package budget exceeded")
        for name, digest in expected.items():
            dest = (package / name).resolve()
            if not dest.is_relative_to(package):
                raise ValueError("package path traversal")
            data = bundle.read(name)
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError("source hash mismatch")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
    work = root / "work"
    work.mkdir()
    for name in ("home", "tmp", "data", "cache"):
        (root / name).mkdir()
    report = root / "FULL_DEVICE_REPORT.json"
    os.environ.update(
        {
            "HOME": str(root / "home"),
            "TMPDIR": str(root / "tmp"),
            "XDG_DATA_HOME": str(root / "data"),
            "XDG_CACHE_HOME": str(root / "cache"),
            "TRIADE_RUNTIME_SCOPE": "test",
            "TRIADE_TEST_ROOT": str(root / "tmp"),
            "TRIADE_FULL_SOURCE": str(package),
            "TRIADE_FULL_REPORT": str(report),
            "TRIADE_DISABLE_BACKGROUND": "1",
            "TRIADE_POST_RUN_LEARNING": "0",
        }
    )
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(package))
    os.chdir(work)
    # A Python audit hook in verify_runner is permanent within this dedicated
    # process. Do not run this entry point in the production conversation process.
    from verify_runner import main

    main(native_transport=transport, native_telemetry=json.loads(telemetry_json))
    result = json.loads(report.read_text(encoding="utf-8"))
    result["packaged_source_files"] = len(expected)
    return json.dumps(result, ensure_ascii=False)
