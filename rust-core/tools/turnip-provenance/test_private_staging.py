import os
import tempfile
import unittest
from pathlib import Path

from audit_driver import CATALOG
from audit_dynamic import SONAME
from private_staging import review_private
from test_audit_driver import catalog
from test_audit_dynamic import fixture


class PrivateStaging(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / SONAME
        self.data = fixture()
        self.path.write_bytes(self.data)
        self.path.chmod(0o400)
        self.catalog = catalog(self.data)
        self.fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        self.addCleanup(os.close, self.fd)

    def review(self, api=29):
        return review_private(self.fd, self.catalog, "synthetic", api)

    def test_snapshot_never_grants_authorization(self):
        result = self.review()
        self.assertEqual(result["private_snapshot"], "PASS")
        self.assertFalse(result["load_authorized"])
        self.assertFalse(result["android_runtime_verified"])

    def test_api_boundary(self):
        with self.assertRaisesRegex(ValueError, "API unsupported"):
            self.review(36)

    def test_empty_catalog(self):
        import json

        with self.assertRaisesRegex(ValueError, "not approved"):
            review_private(self.fd, json.loads(CATALOG.read_text()), "synthetic", 29)

    def test_public_directory(self):
        self.root.chmod(0o755)
        with self.assertRaisesRegex(ValueError, "owner-private directory"):
            self.review()

    def test_writable_driver(self):
        self.path.chmod(0o600)
        with self.assertRaisesRegex(ValueError, "read-only driver"):
            self.review()

    def test_symlink(self):
        other = self.root / "other.so"
        self.path.rename(other)
        self.path.symlink_to(other)
        with self.assertRaises(OSError):
            self.review()

    def test_hardlink(self):
        os.link(self.path, self.root / "alias.so")
        with self.assertRaisesRegex(ValueError, "read-only driver"):
            self.review()

    def test_replaced_bytes(self):
        self.path.unlink()
        self.path.write_bytes(self.data[:-1] + b"x")
        self.path.chmod(0o400)
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            self.review()


if __name__ == "__main__":
    unittest.main()
