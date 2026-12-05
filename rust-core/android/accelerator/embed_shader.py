"""Convert little-endian SPIR-V to aligned uint32_t C words."""
import pathlib
import struct
import sys

source, target = map(pathlib.Path, sys.argv[1:])
data = source.read_bytes()
if len(data) < 20 or len(data) > 65536 or len(data) % 4:
    raise ValueError("invalid shader length")
words = struct.unpack(f"<{len(data) // 4}I", data)
if words[0] != 0x07230203:
    raise ValueError("invalid SPIR-V magic")
target.write_text("#include <stdint.h>\nstatic const uint32_t shader_words[] = {"
                  + ",".join(f"0x{word:08x}u" for word in words) + "};\n")
