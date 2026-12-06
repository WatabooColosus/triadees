"""Review H7.3F CI evidence without extracting or loading a driver."""

import hashlib
import json
import re
import stat
import sys
import zipfile
from pathlib import Path

SOURCE = "59217efeac3b64e7ced958324b9db7494f1e0741aeb22d780276514cc1b8f206"
MAX_ZIP = 64 * 1024 * 1024
MAX_MEMBER = 32 * 1024 * 1024
MAX_TOTAL = 128 * 1024 * 1024
REQUIRED = {
    "source-check.txt",
    "license-file-hashes.txt",
    "host-packages.txt",
    "python-packages.txt",
    "meson-version.txt",
    "compiler.txt",
    "cross.txt",
    "configure.txt",
    "build-options.json",
    "build.txt",
    "elf.txt",
    "driver-sha256.txt",
    "driver-size.txt",
    "dependency-audit.json",
    "result.txt",
}


def require(value, message):
    if not value:
        raise ValueError(message)


def review(path, zip_sha):
    require(re.fullmatch(r"[0-9a-f]{64}", zip_sha), "invalid archive digest")
    path = Path(path)
    with path.open("rb") as stream:
        size = path.stat().st_size
        require(0 < size <= MAX_ZIP, "archive size")
        digest = hashlib.sha256()
        total = 0
        for chunk in iter(lambda: stream.read(65536), b""):
            total += len(chunk)
            require(total <= MAX_ZIP, "archive grew")
            digest.update(chunk)
        require(digest.hexdigest() == zip_sha, "archive digest mismatch")
        stream.seek(0)
        with zipfile.ZipFile(stream) as archive:
            members = archive.infolist()
            names = [item.filename for item in members]
            require(
                len(names) == len(set(names)) and set(names) == REQUIRED,
                "missing, duplicate or unexpected members",
            )
            require(sum(item.file_size for item in members) <= MAX_TOTAL, "total size")
            for item in members:
                kind = stat.S_IFMT(item.external_attr >> 16)
                require(
                    kind in (0, stat.S_IFREG)
                    and 0 < item.file_size <= MAX_MEMBER
                    and not item.flag_bits & 1
                    and item.compress_type
                    in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
                    "unsafe archive member",
                )

            def read(name, limit=65536):
                require(archive.getinfo(name).file_size <= limit, "metadata too large")
                return archive.read(name).decode("utf-8").strip()

            source = read("source-check.txt")
            require(source == "/tmp/mesa-release.tar.xz: OK", "source check failed")
            driver = read("driver-sha256.txt")
            require(re.fullmatch(r"[0-9a-f]{64}", driver), "driver digest")
            length = read("driver-size.txt")
            require(re.fullmatch(r"[1-9][0-9]{0,8}", length), "driver size syntax")
            require(64 <= int(length) <= 128 * 1024 * 1024, "driver size bounds")
            audit = json.loads(read("dependency-audit.json"))
            require(isinstance(audit, dict), "audit schema")
            require(
                audit.get("sha256") == driver
                and audit.get("soname") == "libvulkan_freedreno.so"
                and audit.get("audit_only") is True
                and audit.get("source_provenance_verified") is False
                and audit.get("load_authorized") is False
                and audit.get("physical") is False,
                "inconsistent dependency audit",
            )
            from audit_dynamic import ALLOWED

            needed = audit.get("needed")
            require(
                isinstance(needed, list)
                and all(isinstance(name, str) for name in needed)
                and len(needed) == len(set(needed))
                and set(needed) <= ALLOWED,
                "dependency policy",
            )
            require(read("meson-version.txt") == "1.9.1", "Meson mismatch")
            require(
                read("result.txt")
                == "H7_MESA_BUILD_AUDIT_PASS source_archive_pinned=true "
                "license_review=false load=false physical=false production=false",
                "missing terminal build evidence",
            )
            # Logs are retained for review, not trusted as a binary attestation.
            for name in REQUIRED:
                with archive.open(name) as member:
                    while member.read(65536):
                        pass
    return {
        "evidence_consistency": "PASS",
        "archive_sha256": zip_sha,
        "reported_driver_sha256": driver,
        "reported_driver_size": int(length),
        "expected_source_sha256": SOURCE,
        "reported_dependencies": sorted(needed),
        "binary_independently_verified": False,
        "license_review": False,
        "load_authorized": False,
        "physical": False,
        "production": False,
    }


if __name__ == "__main__":
    try:
        require(len(sys.argv) == 3, "usage: review_build.py ZIP SHA256")
        print(json.dumps(review(sys.argv[1], sys.argv[2]), sort_keys=True))
    except (OSError, ValueError, TypeError, zipfile.BadZipFile) as exc:
        print(f"MESA_EVIDENCE_DENIED: {exc}", file=sys.stderr)
        sys.exit(2)
