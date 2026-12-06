import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from review_build import REQUIRED, review


class EvidenceReview(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "evidence.zip"
        self.files = {name: "fixture" for name in REQUIRED}
        self.files.update(
            {
                "source-check.txt": "/tmp/mesa-release.tar.xz: OK",
                "driver-sha256.txt": "a" * 64,
                "driver-size.txt": "1024",
                "meson-version.txt": "1.9.1",
                "dependency-audit.json": json.dumps(
                    {
                        "sha256": "a" * 64,
                        "soname": "libvulkan_freedreno.so",
                        "needed": ["libc.so"],
                        "audit_only": True,
                        "source_provenance_verified": False,
                        "load_authorized": False,
                        "physical": False,
                    }
                ),
                "result.txt": (
                    "H7_MESA_BUILD_AUDIT_PASS source_archive_pinned=true "
                    "license_review=false load=false physical=false production=false"
                ),
            }
        )

    def archive(self):
        with zipfile.ZipFile(self.path, "w") as out:
            for name, value in self.files.items():
                out.writestr(name, value)
        return hashlib.sha256(self.path.read_bytes()).hexdigest()

    def test_consistency_never_grants_authorization(self):
        result = review(self.path, self.archive())
        self.assertEqual(result["evidence_consistency"], "PASS")
        self.assertFalse(result["binary_independently_verified"])
        self.assertFalse(result["load_authorized"])

    def test_archive_hash(self):
        self.archive()
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            review(self.path, "0" * 64)

    def test_extra_file(self):
        self.files["../outside"] = "bad"
        with self.assertRaisesRegex(ValueError, "unexpected"):
            review(self.path, self.archive())

    def test_missing_terminal_receipt(self):
        del self.files["result.txt"]
        with self.assertRaisesRegex(ValueError, "missing"):
            review(self.path, self.archive())

    def test_driver_digest_mismatch(self):
        self.files["driver-sha256.txt"] = "b" * 64
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            review(self.path, self.archive())

    def test_no_fake_load_approval(self):
        audit = json.loads(self.files["dependency-audit.json"])
        audit["load_authorized"] = True
        self.files["dependency-audit.json"] = json.dumps(audit)
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            review(self.path, self.archive())

    def test_vendor_dependency_denial(self):
        audit = json.loads(self.files["dependency-audit.json"])
        audit["needed"] = ["libvendor.so"]
        self.files["dependency-audit.json"] = json.dumps(audit)
        with self.assertRaisesRegex(ValueError, "dependency policy"):
            review(self.path, self.archive())


if __name__ == "__main__":
    unittest.main()
