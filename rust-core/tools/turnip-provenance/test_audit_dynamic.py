import hashlib
import io
import struct
import tempfile
import unittest
from pathlib import Path

from audit_dynamic import SONAME, audit_dynamic, inspect_dynamic


def fixture(needed="libc.so", soname=SONAME, extra=(), straddr=512):
    strings = b"\0" + soname.encode() + b"\0" + needed.encode() + b"\0"
    tags = [
        (5, straddr),
        (10, len(strings)),
        (14, 1),
        (1, len(soname) + 2),
        *extra,
        (0, 0),
    ]
    table = b"".join(struct.pack("<qQ", *item) for item in tags)
    ident = b"\x7fELF\x02\x01\x01" + bytes(9)
    header = struct.pack(
        "<16sHHIQQQIHHHHHH", ident, 3, 183, 1, 0, 64, 0, 0, 64, 56, 2, 0, 0, 0
    )
    load = struct.pack("<IIQQQQQQ", 1, 5, 0, 0, 0, 1024, 1024, 16384)
    dyn = struct.pack("<IIQQQQQQ", 2, 4, 256, 256, 0, len(table), len(table), 8)
    data = bytearray(1024)
    data[:176] = header + load + dyn
    data[256 : 256 + len(table)] = table
    data[512 : 512 + len(strings)] = strings
    return bytes(data)


class DynamicAudit(unittest.TestCase):
    def check(self, data):
        return inspect_dynamic(io.BytesIO(data), len(data))

    def test_valid(self):
        self.assertEqual(self.check(fixture())["needed"], ["libc.so"])

    def test_dependency_denial(self):
        for needed in ("libvendor.so", "/vendor/lib64/libc.so", "libvulkan.so"):
            with self.subTest(needed=needed), self.assertRaises(ValueError):
                self.check(fixture(needed=needed))

    def test_soname_denial(self):
        with self.assertRaisesRegex(ValueError, "SONAME"):
            self.check(fixture(soname="libvulkan.so"))

    def test_dynamic_tag_denial(self):
        for item in ((15, 1), (29, 1), (22, 0), (30, 4), (0x7FFFFFFF, 1)):
            with self.subTest(item=item), self.assertRaises(ValueError):
                self.check(fixture(extra=(item,)))

    def test_bad_mapping_and_duplicates(self):
        for data in (
            fixture(straddr=99999),
            fixture(extra=((14, 1),)),
            fixture(extra=((1, len(SONAME) + 2),)),
        ):
            with self.assertRaises(ValueError):
                self.check(data)

    def test_hash_and_no_load_authorization(self):
        data = fixture()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / SONAME
            path.write_bytes(data)
            result = audit_dynamic(path, hashlib.sha256(data).hexdigest())
            self.assertFalse(result["load_authorized"])
            self.assertFalse(result["source_provenance_verified"])
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                audit_dynamic(path, "0" * 64)


if __name__ == "__main__":
    unittest.main()
