"""Generate a bounded symbol contract from the pinned engine's ELF dynsym."""

import re
import sys
from pathlib import Path


def symbols(text):
    names = set()
    for line in text.splitlines():
        fields = line.split()
        if len(fields) < 8 or fields[6] != "UND":
            continue
        name = fields[7].split("@", 1)[0]
        if re.fullmatch(r"cl[A-Z][A-Za-z0-9]{1,100}", name):
            names.add(name)
    if not 10 <= len(names) <= 256:
        raise ValueError("unexpected OpenCL import count")
    if not {"clGetPlatformIDs", "clGetDeviceIDs", "clGetDeviceInfo"} <= names:
        raise ValueError("missing fundamental device symbols")
    return sorted(names)


def main():
    source, output = map(Path, sys.argv[1:])
    if source.stat().st_size > 16 * 1024 * 1024:
        raise ValueError("oversized ELF symbol listing")
    names = symbols(source.read_text(encoding="utf-8"))
    output.write_text(
        "static const char* const required_cl_symbols[] = {\n"
        + "".join(f'    "{name}",\n' for name in names)
        + "};\n",
        encoding="ascii",
    )
    print(f"OPENCL_IMPORT_CONTRACT count={len(names)}")


if __name__ == "__main__":
    main()
