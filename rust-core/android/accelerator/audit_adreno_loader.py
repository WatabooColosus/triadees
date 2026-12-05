"""Cross-build audit only. Never loads a driver or installs an APK."""

import pathlib
import re
import subprocess
import sys

reader, folder = sys.argv[1:]
root = pathlib.Path(folder)
expected = {
    "libadrenotools.so",
    "libhook_impl.so",
    "libmain_hook.so",
    "libfile_redirect_hook.so",
    "libgsl_alloc_hook.so",
    "libc++_shared.so",
}
assert {p.name for p in root.glob("*.so")} == expected
allowed = expected | {"libc.so", "libdl.so", "libm.so", "libandroid.so", "liblog.so"}
for name in sorted(expected):
    data = subprocess.check_output(
        [reader, "-h", "-lW", "-d", "-Ws", str(root / name)], text=True
    )
    (root / (name + ".elf.txt")).write_text(data)
    assert re.search(r"Machine:\s+AArch64", data), name
    assert re.search(r"Class:\s+ELF64", data), name
    assert not re.search(r"\b(?:RPATH|RUNPATH)\b", data), name
    deps = set(re.findall(r"Shared library: \[([^\]]+)\]", data))
    assert deps <= allowed, (name, deps)
    loads = [
        line.split() for line in data.splitlines() if line.strip().startswith("LOAD ")
    ]
    assert loads and all(int(fields[-1], 16) >= 16384 for fields in loads), name
    if name == "libadrenotools.so":
        assert re.search(
            r"\bGLOBAL\s+DEFAULT\s+\d+\s+adrenotools_open_libvulkan\b", data
        )
print("ADRENO_LOADER_ELF_PASS abi=arm64-v8a page_alignment=16384")
