"""Offline, deny-by-default driver audit. Never loads, installs or extracts code."""

import hashlib
import json
import os
import re
import stat
import struct
import sys
from pathlib import Path

MAX_BYTES = 128 * 1024 * 1024
CATALOG = Path(__file__).with_name("approved.json")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def sha(value, length):
    return (
        isinstance(value, str)
        and re.fullmatch(rf"[0-9a-f]{{{length}}}", value) is not None
    )


def validate_entry(entry):
    require(
        isinstance(entry, dict)
        and set(entry)
        == {
            "id",
            "source",
            "revision",
            "sha256",
            "size",
            "abi",
            "min_api",
            "license",
        },
        "entry schema",
    )
    require(
        isinstance(entry["id"], str)
        and re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}", entry["id"]) is not None,
        "entry id",
    )
    require(
        entry["source"] == "https://gitlab.freedesktop.org/mesa/mesa.git"
        and sha(entry["revision"], 40)
        and sha(entry["sha256"], 64),
        "source or hash",
    )
    require(
        type(entry["size"]) is int and 64 <= entry["size"] <= MAX_BYTES,
        "size",
    )
    require(
        entry["abi"] == "arm64-v8a"
        and type(entry["min_api"]) is int
        and 29 <= entry["min_api"] <= 35
        and entry["license"] == "reviewed",
        "ABI, API or license review",
    )


def validate_catalog(catalog):
    require(
        isinstance(catalog, dict)
        and set(catalog) == {"schema", "approved"}
        and type(catalog["schema"]) is int
        and catalog["schema"] == 1
        and isinstance(catalog["approved"], list)
        and len(catalog["approved"]) <= 32,
        "catalog schema",
    )
    ids = set()
    for entry in catalog["approved"]:
        validate_entry(entry)
        require(entry["id"] not in ids, "duplicate approval")
        ids.add(entry["id"])


def inspect_elf(stream, size):
    stream.seek(0)
    header = stream.read(64)
    require(len(header) == 64, "ELF header")
    fields = struct.unpack("<16sHHIQQQIHHHHHH", header)
    ident, kind, machine, version = fields[:4]
    require(
        ident[:7] == b"\x7fELF\x02\x01\x01"
        and kind == 3
        and machine == 183
        and version == 1,
        "expected ARM64 little-endian shared ELF",
    )
    phoff, ehsize, phentsize, phnum = fields[5], fields[8], fields[9], fields[10]
    require(
        ehsize == 64
        and phentsize == 56
        and 1 <= phnum <= 128
        and 64 <= phoff <= size - phnum * 56,
        "program header bounds",
    )
    stream.seek(phoff)
    loads = 0
    dynamics = 0
    for _ in range(phnum):
        raw = stream.read(56)
        require(len(raw) == 56, "program header")
        kind, flags, offset, vaddr, _, filesz, memsz, align = struct.unpack(
            "<IIQQQQQQ", raw
        )
        require(offset <= size and filesz <= size - offset, "segment bounds")
        if kind == 1:
            loads += 1
            require(
                filesz <= memsz
                and align >= 16384
                and align <= 2**30
                and align & (align - 1) == 0
                and offset % align == vaddr % align
                and flags & 3 != 3,
                "unsafe load segment",
            )
        elif kind == 2:
            dynamics += 1
            require(filesz >= 16 and filesz % 16 == 0, "dynamic segment")
        elif kind == 3:
            raise ValueError("executable interpreter")
        elif kind == 0x6474E551:
            require(flags & 1 == 0, "executable stack")
    require(loads > 0 and dynamics == 1, "missing shared library segments")


def audit(path, catalog, entry_id, api):
    """Trusted catalog is supplied by the caller, not by the driver bundle."""
    validate_catalog(catalog)
    entries = [e for e in catalog["approved"] if e["id"] == entry_id]
    require(len(entries) == 1, "not approved")
    entry = entries[0]
    require(type(api) is int and entry["min_api"] <= api <= 35, "API unsupported")
    require(Path(path).name == "libvulkan_freedreno.so", "unexpected filename")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        require(
            stat.S_ISREG(before.st_mode)
            and before.st_size == entry["size"]
            and before.st_nlink == 1,
            "unexpected file",
        )
        digest = hashlib.sha256()
        remaining = before.st_size
        while remaining:
            block = stream.read(min(65536, remaining))
            require(bool(block), "truncated file")
            remaining -= len(block)
            digest.update(block)
        require(not stream.read(1), "file grew")
        require(digest.hexdigest() == entry["sha256"], "hash mismatch")
        inspect_elf(stream, before.st_size)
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
        "id": entry["id"],
        "sha256": entry["sha256"],
        "revision": entry["revision"],
        "audit_only": True,
        "load_authorized": False,
        "physical": False,
    }


def main():
    require(len(sys.argv) == 4, "usage: audit_driver.py ID API FILE")
    require(CATALOG.stat().st_size <= 65536, "catalog too large")
    result = audit(
        sys.argv[3],
        json.loads(CATALOG.read_text(encoding="utf-8")),
        sys.argv[1],
        int(sys.argv[2]),
    )
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError) as exc:
        print(f"TURNIP_AUDIT_DENIED: {exc}", file=sys.stderr)
        sys.exit(2)
