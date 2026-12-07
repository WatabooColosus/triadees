"""Host execution of the same bounded Rust C ABI; no Android claims."""

import ctypes as C
import sys
import tempfile
import time
from pathlib import Path

lib = C.CDLL(sys.argv[1])
read_type = C.CFUNCTYPE(C.c_int32, C.c_void_p, C.POINTER(C.c_int64))


@read_type
def reading(_ctx, out):
    out[0] = time.monotonic_ns() // 1_000_000
    out[1] = 4 * 1024 * 1024
    return 0


pulse = lib.triade_cognitive_pulse_android
pulse.argtypes = [
    C.c_char_p,
    C.c_size_t,
    C.c_int32,
    C.c_int64,
    C.c_int64,
    C.c_int32,
    C.c_int32,
    C.c_int32,
    C.c_int32,
    C.c_int32,
    C.c_void_p,
    read_type,
]
pulse.restype = C.c_int64
dash = lib.triade_dashboard
dash.argtypes = [C.c_char_p, C.c_size_t, C.POINTER(C.c_int64), C.c_size_t]
dash.restype = C.c_int32
needs = lib.triade_resident_needs_v132
needs.argtypes = [C.c_char_p, C.c_size_t, C.POINTER(C.c_int64), C.c_size_t, C.c_int32]
needs.restype = C.c_int32


def call(root, op):
    return pulse(
        root,
        len(root),
        op,
        time.monotonic_ns() // 1_000_000,
        4096,
        0,
        90,
        0,
        0,
        2,
        None,
        reading,
    )


def main():
    with tempfile.TemporaryDirectory() as d:
        base = Path(d)
        a, b = base / "a", base / "b"
        a.mkdir()
        b.mkdir()
        root, other = str(a).encode(), str(b).encode()
        values = (C.c_int64 * 18)()
        assert dash(root, len(root), values, 18) < 0
        backlog = (C.c_int64 * 8)()
        assert needs(root, len(root), backlog, 8, 0) == -1
        assert needs(root, len(root), backlog, 8, 1) < 0
        start = call(root, 0)
        assert start > 0, start
        assert call(root, 0) < 0
        assert call(other, 0) < 0
        assert call(root, 1) >= 0
        cycle = call(root, 3)
        assert cycle > start
        assert dash(root, len(root), values, 18) == 0
        assert values[0] == 1 and values[16] == 0 and values[17] == 0
        assert needs(root, len(root), backlog, 8, 1) == 0
        assert list(backlog) == [0] * 8
        assert needs(other, len(other), backlog, 8, 1) < 0
        assert needs(root, len(root), backlog, 7, 1) == -2
        assert call(root, 2) == 0
        assert needs(root, len(root), backlog, 8, 1) < 0
        assert dash(root, len(root), values, 18) < 0
        assert call(root, 0) > cycle
        assert call(root, 2) == 0
        assert not list(b.iterdir())
    print("RESIDENT_RUST_HOST_LIFECYCLE_PASS")


if __name__ == "__main__":
    main()
