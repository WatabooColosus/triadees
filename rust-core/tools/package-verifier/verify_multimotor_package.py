"""Verify a downloaded experimental artifact. No installation, network or device access."""

import argparse
import hashlib
import json
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path

APK = "triade-os-experimental.apk"
PACKAGE = "co.wataboo.triade.multimotor.experimental"
PINNED_ZIP = "936c1d8f2a4db8adc20c5f19f85d11b78832486f9d0e10e8767aeb3f00528fa1"
REQUIRED = {
    f"lib/{abi}/{lib}"
    for abi in ("arm64-v8a", "x86_64")
    for lib in (
        "libtriade_cognitive.so",
        "libtriade_llama_bridge.so",
        "libtriade_isolated_inference.so",
    )
}
REQUIRED.update(
    {
        "lib/arm64-v8a/libtriade_llama_vulkan_bridge.so",
        "lib/arm64-v8a/libtriade_isolated_vulkan.so",
        "AndroidManifest.xml",
        "classes.dex",
    }
)
FILES = {
    APK,
    "SHA256SUMS.txt",
    "signature.txt",
    "badging.txt",
    "package-result.txt",
    "locked.png",
}
PERMS = {
    "android.permission.FOREGROUND_SERVICE",
    "android.permission.FOREGROUND_SERVICE_SPECIAL_USE",
    "android.permission.POST_NOTIFICATIONS",
    "android.permission.SYSTEM_ALERT_WINDOW",
    "android.permission.INTERNET",
    "android.permission.ACCESS_NETWORK_STATE",
}
MARKER = (
    "EXPERIMENTAL_PACKAGE_PASS non_debug=true no_test_manifest=true "
    "separate_package=true no_model=true locked_launch=true production=false"
)


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def command(tool, *args):
    result = subprocess.run(
        [str(tool), *map(str, args)],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    return result.stdout + result.stderr


def cert(text):
    found = re.findall(
        r"Signer #\d+ certificate SHA-256 digest: ([a-fA-F0-9]{64})", text
    )
    require(len(found) == 1, "expected one signer")
    return found[0].lower()


def verify(archive, expected, tools):
    require(
        re.fullmatch(r"[a-f0-9]{64}", expected) is not None, "invalid expected digest"
    )
    require(archive.stat().st_size <= 200 * 1024 * 1024, "archive too large")
    require(digest(archive) == expected, "ZIP digest mismatch")
    with tempfile.TemporaryDirectory() as temp:
        apk = Path(temp) / APK
        with zipfile.ZipFile(archive) as z:
            names = z.namelist()
            require(
                len(names) == len(FILES) and set(names) == FILES,
                "unexpected ZIP entries",
            )
            require(
                all(i.file_size <= 160 * 1024 * 1024 for i in z.infolist()),
                "oversized entry",
            )
            for name in FILES - {APK, "locked.png"}:
                require(z.getinfo(name).file_size <= 65536, "oversized receipt")
            with z.open(APK) as src, apk.open("wb") as dst:
                import shutil

                shutil.copyfileobj(src, dst)
            receipt = z.read("SHA256SUMS.txt").decode("ascii").strip()
            require(receipt == digest(apk) + "  " + APK, "APK digest mismatch")
            prior_cert = cert(z.read("signature.txt").decode("utf-8"))
            require(
                MARKER in z.read("package-result.txt").decode(), "missing package gate"
            )
        with zipfile.ZipFile(apk) as z:
            names = z.namelist()
            require(len(names) == len(set(names)), "duplicate APK entry")
            require(REQUIRED.issubset(names), "missing native library or dex")
            require(
                not any(
                    n.lower().endswith((".gguf", ".sqlite3", ".jks", ".db"))
                    for n in names
                ),
                "forbidden packaged data",
            )
        signer = command(
            tools / "apksigner", "verify", "--verbose", "--print-certs", apk
        )
        require(cert(signer) == prior_cert, "signer mismatch")
        badging = command(tools / "aapt2", "dump", "badging", apk)
        require("package: name='" + PACKAGE + "'" in badging, "wrong package")
        versions = re.findall(
            r"^package:.*\bversionCode='([0-9]+)'", badging, re.MULTILINE
        )
        require(len(versions) == 1, "missing or ambiguous version code")
        version = int(versions[0])
        require(0 < version <= 2100000000, "invalid version code")
        require("application-debuggable" not in badging, "debuggable")
        permissions = set(
            re.findall(r"uses-permission(?:-sdk-\d+)?: name='([^']+)'", badging)
        )
        require(permissions == PERMS, "unexpected permission set")
        manifest = command(
            tools / "aapt2", "dump", "xmltree", "--file", "AndroidManifest.xml", apk
        )
        require("E: instrumentation" not in manifest, "instrumentation packaged")
        require(
            ":isolated_cpu" in manifest and ":isolated_vulkan" in manifest,
            "missing isolated service declarations",
        )
        return {
            "package": PACKAGE,
            "version_code": version,
            "zip_sha256": expected,
            "apk_sha256": digest(apk),
            "certificate_sha256": prior_cert,
            "package_checks": "PASS",
            "physical_test": "NOT_RUN",
            "production": False,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--build-tools", type=Path, required=True)
    parser.add_argument("--expected-zip-sha256", default=PINNED_ZIP)
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                verify(args.archive, args.expected_zip_sha256, args.build_tools),
                indent=2,
            )
        )
    except (ValueError, OSError, zipfile.BadZipFile, subprocess.SubprocessError) as e:
        parser.exit(1, f"PACKAGE_VERIFICATION_FAIL: {e}\n")


if __name__ == "__main__":
    main()
