"""H7.3F.9.2: conservative static NDK ELF precheck; never authorizes loading."""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

PRIVATE_LIBS = {
    "libcutils.so",
    "libhardware.so",
    "libutils.so",
    "libbinder.so",
    "libui.so",
    "libgui.so",
    "libsync.so",
}
PRIVATE_SYMBOLS = {
    "AHardwareBuffer_getNativeHandle",
    "atrace_begin_body",
    "atrace_end_body",
    "atrace_get_enabled_tags",
    "atrace_init",
    "hw_get_module",
    "property_get",
    "sync_wait",
}


def readelf(tool, flag, path):
    return subprocess.run(
        [str(tool), "-W", flag, str(path)],
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
    ).stdout


def symbols(output, undefined):
    result = set()
    for line in output.splitlines():
        fields = line.split()
        if len(fields) < 8 or not re.fullmatch(r"\d+:", fields[0]):
            continue
        if (fields[6] == "UND") != undefined:
            continue
        if fields[4] not in {"GLOBAL", "WEAK", "UNIQUE"}:
            continue
        if not undefined and fields[5] not in {"DEFAULT", "PROTECTED"}:
            continue
        name = fields[7]
        if not name or name == "0":
            continue
        result.add(name.replace("@@", "@"))
        if not undefined and "@@" in name:
            result.add(name.split("@@", 1)[0])
    return result


def inspect_segments(output):
    issues, loads, stacks = [], 0, 0
    for line in output.splitlines():
        f = line.split()
        if not f or f[0] not in {"LOAD", "GNU_STACK"}:
            continue
        flags = "".join(f[6:-1])
        if f[0] == "LOAD":
            loads += 1
            if int(f[-1], 0) < 16384:
                issues.append("LOAD_ALIGNMENT_BELOW_16K")
            if (int(f[1], 0) - int(f[2], 0)) % 16384:
                issues.append("LOAD_OFFSET_VADDR_NOT_16K_CONGRUENT")
            if "W" in flags and "E" in flags:
                issues.append("WRITABLE_EXECUTABLE_LOAD")
        else:
            stacks += 1
            if "E" in flags:
                issues.append("EXECUTABLE_STACK")
    if not loads:
        issues.append("NO_LOAD_SEGMENTS")
    if stacks != 1:
        issues.append("MISSING_OR_DUPLICATE_GNU_STACK")
    return issues


def audit(tool, ndk_libdir, lib):
    h = readelf(tool, "-h", lib)
    d = readelf(tool, "-d", lib)
    p = readelf(tool, "-l", lib)
    u = symbols(readelf(tool, "--dyn-syms", lib), True)
    needed = sorted(set(re.findall(r"Shared library: \[([^\]]+)\]", d)))
    issues = inspect_segments(p)
    if not re.search(r"Class:\s+ELF64", h):
        issues.append("NOT_ELF64")
    if not re.search(r"Machine:\s+AArch64", h):
        issues.append("NOT_AARCH64")
    if not re.search(r"Type:\s+DYN\b", h):
        issues.append("NOT_ET_DYN")
    if re.search(r"\((?:RPATH|RUNPATH|TEXTREL)\)|\bTEXTREL\b", d):
        issues.append("FORBIDDEN_DYNAMIC_TAG")
    if not needed:
        issues.append("NO_NEEDED_ENTRIES")
    exports, absent = set(), []
    for dep in needed:
        if dep in PRIVATE_LIBS or not re.fullmatch(r"lib[\w.+-]+\.so", dep):
            absent.append(dep)
            continue
        stub = ndk_libdir / dep
        if not stub.is_file():
            absent.append(dep)
            continue
        exports |= symbols(readelf(tool, "--dyn-syms", stub), False)
    blocked_symbols = sorted(x for x in u if x.split("@")[0] in PRIVATE_SYMBOLS)
    unresolved = sorted(u - exports)
    if absent:
        issues.append("DEPENDENCIES_OUTSIDE_REVIEWED_NDK_STUB_SET")
    if blocked_symbols:
        issues.append("KNOWN_PRIVATE_SYMBOLS")
    if unresolved:
        issues.append("IMPORTS_NOT_RESOLVED_BY_DIRECT_NDK_STUBS")
    return {
        "status": "STATIC_PRECHECK_BLOCKED" if issues else "STATIC_PRECHECK_PASS",
        "issues": sorted(set(issues)),
        "sha256": hashlib.sha256(lib.read_bytes()).hexdigest(),
        "needed": needed,
        "unreviewed_dependencies": absent,
        "known_private_imports": blocked_symbols,
        "unresolved_imports": unresolved,
        "reviewed_ndk_libdir": str(ndk_libdir),
        "audit_only": True,
        "load_authorized": False,
        "physical": False,
        "production": False,
    }


def self_test():
    table = """  1: 0000 0 FUNC GLOBAL DEFAULT UND foo@LIBC (2)
  2: 0010 4 FUNC GLOBAL DEFAULT 12 foo@@LIBC
  3: 0010 4 FUNC GLOBAL HIDDEN 12 hidden
  4: 0000 0 NOTYPE WEAK DEFAULT UND optional
"""
    assert symbols(table, True) == {"foo@LIBC", "optional"}
    assert symbols(table, False) == {"foo", "foo@LIBC"}
    valid = """ LOAD 0x0000 0x0000 0x0000 0x100 0x100 R E 0x4000
 GNU_STACK 0x0000 0x0000 0x0000 0x000 0x000 RW 0x10"""
    assert inspect_segments(valid) == []
    invalid = valid.replace("R E 0x4000", "RWE 0x1000")
    assert set(inspect_segments(invalid)) == {
        "LOAD_ALIGNMENT_BELOW_16K",
        "WRITABLE_EXECUTABLE_LOAD",
    }
    print("PARSER_SELF_TEST_PASS")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--readelf", type=Path)
    parser.add_argument("--ndk-libdir", type=Path)
    parser.add_argument("--elf", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    if not all((args.readelf, args.ndk_libdir, args.elf, args.report)):
        parser.error("all audit arguments are required")
    try:
        if not args.ndk_libdir.is_dir() or not args.elf.is_file():
            raise ValueError("missing reviewed NDK library directory or ELF")
        report = audit(args.readelf, args.ndk_libdir, args.elf)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        report = {
            "status": "STATIC_PRECHECK_BLOCKED",
            "issues": [str(exc)],
            "audit_only": True,
            "load_authorized": False,
            "physical": False,
            "production": False,
        }
    args.report.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "STATIC_PRECHECK_PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
