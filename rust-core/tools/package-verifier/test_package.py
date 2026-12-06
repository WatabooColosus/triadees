import hashlib
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from verify_multimotor_package import (
    APK,
    FILES,
    MARKER,
    PACKAGE,
    PERMS,
    REQUIRED,
    verify,
)


class PackageTest(unittest.TestCase):
    def test_archive_and_manifest_gates(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            apk = root / APK
            archive = root / "artifact.zip"
            with zipfile.ZipFile(apk, "w") as z:
                for name in REQUIRED:
                    z.writestr(name, b"fixture")
            sha = hashlib.sha256(apk.read_bytes()).hexdigest()
            signature = "Signer #1 certificate SHA-256 digest: " + "a" * 64
            with zipfile.ZipFile(archive, "w") as z:
                z.write(apk, APK)
                for name in FILES - {APK}:
                    value = {
                        "SHA256SUMS.txt": sha + "  " + APK + "\n",
                        "signature.txt": signature,
                        "package-result.txt": MARKER,
                    }.get(name, "fixture")
                    z.writestr(name, value)
            expected = hashlib.sha256(archive.read_bytes()).hexdigest()
            badging = (
                "package: name='"
                + PACKAGE
                + "' versionCode='2'\n"
                + "\n".join("uses-permission: name='" + p + "'" for p in PERMS)
            )
            with patch(
                "verify_multimotor_package.command",
                side_effect=[signature, badging, ":isolated_cpu :isolated_vulkan"],
            ):
                result = verify(archive, expected, root)
                self.assertEqual(result["physical_test"], "NOT_RUN")
                self.assertEqual(result["version_code"], 2)
            with self.assertRaises(ValueError):
                verify(archive, "0" * 64, root)
            for outputs in (
                [signature, badging + "\napplication-debuggable"],
                [
                    signature,
                    badging + "\nuses-permission: name='android.permission.CAMERA'",
                ],
                [signature, badging, "E: instrumentation"],
            ):
                with (
                    patch("verify_multimotor_package.command", side_effect=outputs),
                    self.assertRaises(ValueError),
                ):
                    verify(archive, expected, root)


if __name__ == "__main__":
    unittest.main()
