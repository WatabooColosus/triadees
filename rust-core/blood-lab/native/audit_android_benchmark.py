"""Reject incorrect architecture, host linkage and 16KiB-incompatible ELF."""

import pathlib
import re
import subprocess
import sys

readelf, directory = sys.argv[1:]
root = pathlib.Path(directory)
allowed = {
    "libtriade_llama_bridge.so",
    "libvulkan.so",
    "libc.so",
    "libm.so",
    "libdl.so",
    "liblog.so",
    "libandroid.so",
}
for name in ("triade_backend_bench", "libtriade_llama_bridge.so"):
    p = root / name
    out = subprocess.check_output(
        [readelf, "-h", "-lW", "-d", "-Ws", str(p)], text=True
    )
    (root / (name + ".elf.txt")).write_text(out)
    assert re.search(r"Machine:\s+AArch64", out), name
    assert re.search(r"Class:\s+ELF64", out), name
    assert not re.search(r"\b(?:RPATH|RUNPATH)\b", out), name
    deps = set(re.findall(r"Shared library: \[([^\]]+)\]", out))
    assert deps and deps <= allowed, (name, deps)
    loads = [
        line.split() for line in out.splitlines() if line.strip().startswith("LOAD ")
    ]
    assert loads and all(int(fields[-1], 16) >= 16384 for fields in loads), name
    if name.endswith(".so"):
        assert "libvulkan.so" in deps, deps
        assert "triade_llama_benchmark_v1" in out
    else:
        assert "libtriade_llama_bridge.so" in deps
        assert "/system/bin/linker64" in out
print("ANDROID_ELF_AUDIT_PASS abi=arm64-v8a alignment=16384 host_linkage=false")
