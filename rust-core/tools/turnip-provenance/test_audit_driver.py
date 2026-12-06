import hashlib
import json
import os
import struct
import tempfile
import unittest
from pathlib import Path

from audit_driver import CATALOG, audit


def fixture(machine=183, align=16384, flags=5):
    ident = b"\x7fELF\x02\x01\x01" + bytes(9)
    header = struct.pack(
        "<16sHHIQQQIHHHHHH", ident, 3, machine, 1, 0, 64, 0, 0, 64, 56, 2, 0, 0, 0
    )
    load = struct.pack("<IIQQQQQQ", 1, flags, 0, 0, 0, 192, 192, align)
    dynamic = struct.pack("<IIQQQQQQ", 2, 4, 176, 176, 0, 16, 16, 8)
    return header + load + dynamic + bytes(16)


def catalog(data):
    return {
        "schema": 1,
        "approved": [
            {
                "id": "synthetic",
                "source": "https://gitlab.freedesktop.org/mesa/mesa.git",
                "revision": "a" * 40,
                "sha256": hashlib.sha256(data).hexdigest(),
                "size": len(data),
                "abi": "arm64-v8a",
                "min_api": 29,
                "license": "reviewed",
            }
        ],
    }


class DriverAudit(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "libvulkan_freedreno.so"
        self.data = fixture()
        self.path.write_bytes(self.data)
        self.catalog = catalog(self.data)

    def test_synthetic_pass_never_load_authorized(self):
        result = audit(self.path, self.catalog, "synthetic", 29)
        self.assertFalse(result["load_authorized"])
        self.assertFalse(result["physical"])

    def test_repository_empty_catalog_denies(self):
        approved = json.loads(CATALOG.read_text(encoding="utf-8"))
        self.assertEqual(approved["approved"], [])
        with self.assertRaisesRegex(ValueError, "not approved"):
            audit(self.path, approved, "synthetic", 29)

    def test_hash_mismatch(self):
        self.path.write_bytes(self.data[:-1] + b"x")
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            audit(self.path, self.catalog, "synthetic", 29)

    def test_wrong_arch_alignment_writable_executable(self):
        for data in (fixture(machine=62), fixture(align=4096), fixture(flags=7)):
            with self.subTest(data=data[:24]):
                self.path.write_bytes(data)
                with self.assertRaises(ValueError):
                    audit(self.path, catalog(data), "synthetic", 29)

    def test_symlink_and_hardlink(self):
        other = self.path.with_name("other.so")
        self.path.rename(other)
        self.path.symlink_to(other)
        with self.assertRaises(OSError):
            audit(self.path, self.catalog, "synthetic", 29)
        self.path.unlink()
        os.link(other, self.path)
        with self.assertRaisesRegex(ValueError, "unexpected file"):
            audit(self.path, self.catalog, "synthetic", 29)

    def test_source_and_api(self):
        with self.assertRaisesRegex(ValueError, "API unsupported"):
            audit(self.path, self.catalog, "synthetic", 28)
        self.catalog["approved"][0]["source"] = "https://example.org/"
        with self.assertRaisesRegex(ValueError, "source or hash"):
            audit(self.path, self.catalog, "synthetic", 29)

    def test_duplicate_or_unknown_id(self):
        with self.assertRaisesRegex(ValueError, "not approved"):
            audit(self.path, self.catalog, "other", 29)
        self.catalog["approved"].append(self.catalog["approved"][0])
        with self.assertRaisesRegex(ValueError, "duplicate approval"):
            audit(self.path, self.catalog, "synthetic", 29)


if __name__ == "__main__":
    unittest.main()
