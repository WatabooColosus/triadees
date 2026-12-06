"""H7.3E: offline ARM64 dynamic dependency audit; never authorizes loading."""

import hashlib
import json
import os
import stat
import struct
import sys
from pathlib import Path

from audit_driver import MAX_BYTES, inspect_elf, require, sha

SONAME = "libvulkan_freedreno.so"
# Conservative public Android NDK library subset. Additional dependencies
# require an explicit review; a candidate cannot extend this policy.
ALLOWED = frozenset(
    {"libc.so", "libm.so", "libdl.so", "liblog.so", "libz.so", "libandroid.so"}
)
FORBIDDEN = frozenset(
    {15, 22, 29, 0x6FFFFEFA, 0x6FFFFEFB, 0x6FFFFEFC, 0x7FFFFFFD, 0x7FFFFFFF}
)


def read_at(stream, offset, length, size):
    require(0 <= offset <= size and 0 <= length <= size - offset, "read bounds")
    stream.seek(offset)
    data = stream.read(length)
    require(len(data) == length, "short read")
    return data


def inspect_dynamic(stream, size):
    """Read the loader's program headers, not optional ELF section metadata."""
    inspect_elf(stream, size)
    header = struct.unpack("<16sHHIQQQIHHHHHH", read_at(stream, 0, 64, size))
    loads = []
    dynamic = None
    for index in range(header[10]):
        entry = struct.unpack(
            "<IIQQQQQQ", read_at(stream, header[5] + index * 56, 56, size)
        )
        kind, _, offset, address, _, filesz, _, _ = entry
        if kind == 1:
            loads.append((offset, address, filesz))
        elif kind == 2:
            dynamic = (offset, address, filesz)
    require(dynamic is not None, "missing dynamic segment")

    def mapped(address, length):
        matches = [
            off + address - va
            for off, va, count in loads
            if va <= address and length <= count - (address - va)
        ]
        require(len(matches) == 1, "ambiguous or unbacked virtual address")
        return matches[0]

    offset, address, length = dynamic
    require(length <= 65536, "dynamic table too large")
    require(mapped(address, length) == offset, "dynamic mapping mismatch")
    entries = {}
    ended = False
    raw = read_at(stream, offset, length, size)
    for tag, value in struct.iter_unpack("<qQ", raw):
        if ended:
            require(tag == 0 and value == 0, "nonzero dynamic tail")
            continue
        if tag == 0:
            ended = True
            continue
        require(tag not in FORBIDDEN, "forbidden dynamic tag")
        require(not (tag == 30 and value & 4), "text relocations")
        entries.setdefault(tag, []).append(value)
    require(ended, "unterminated dynamic table")

    def single(tag):
        values = entries.get(tag, [])
        require(len(values) == 1, "missing or duplicate dynamic singleton")
        return values[0]

    count = single(10)
    require(1 <= count <= 1024 * 1024, "dynamic string table size")
    strings = read_at(stream, mapped(single(5), count), count, size)

    def name(index):
        require(index < len(strings), "string offset")
        end = strings.find(b"\0", index, min(len(strings), index + 256))
        require(end > index, "unterminated or empty name")
        return strings[index:end].decode("ascii")

    require(name(single(14)) == SONAME, "unexpected SONAME")
    needed = [name(index) for index in entries.get(1, [])]
    require(len(needed) == len(set(needed)), "duplicate dependency")
    require(set(needed) <= ALLOWED, "dependency outside reviewed policy")
    return {"soname": SONAME, "needed": sorted(needed)}


def audit_dynamic(path, expected):
    require(sha(expected, 64), "expected SHA256")
    require(Path(path).name == SONAME, "unexpected filename")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        require(
            stat.S_ISREG(before.st_mode)
            and before.st_nlink == 1
            and 64 <= before.st_size <= MAX_BYTES,
            "unexpected file",
        )
        digest = hashlib.sha256()
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
            require(stream.tell() <= before.st_size, "file grew")
        require(digest.hexdigest() == expected, "hash mismatch")
        result = inspect_dynamic(stream, before.st_size)
        after = os.fstat(stream.fileno())
        require(
            (
                before.st_dev,
                before.st_ino,
                before.st_size,
                before.st_mtime_ns,
                before.st_ctime_ns,
            )
            == (
                after.st_dev,
                after.st_ino,
                after.st_size,
                after.st_mtime_ns,
                after.st_ctime_ns,
            ),
            "file changed during audit",
        )
    return {
        **result,
        "sha256": expected,
        "audit_only": True,
        "source_provenance_verified": False,
        "load_authorized": False,
        "physical": False,
    }


if __name__ == "__main__":
    try:
        require(len(sys.argv) == 3, "usage: audit_dynamic.py SHA256 FILE")
        print(json.dumps(audit_dynamic(sys.argv[2], sys.argv[1]), sort_keys=True))
    except (OSError, ValueError, TypeError) as exc:
        print(f"TURNIP_DEPENDENCY_DENIED: {exc}", file=sys.stderr)
        sys.exit(2)
