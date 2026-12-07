"""Cross-process writer/reader lease test, not the production model installer."""

import hashlib
import os
import runpy
import select
import subprocess
import sys
import tempfile
from pathlib import Path

# Execute the exact standalone lease module without importing unrelated
# package-level learning, database or psutil dependencies.
_lease = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "triade/learning/lab_model_slot.py")
)
ModelSlotDenied = _lease["ModelSlotDenied"]
acquire_model_slot = _lease["acquire_model_slot"]


def write_fixture(directory: Path, payload: bytes, expected: str) -> None:
    # Trusted local directory; no network and no unverified commit.
    with acquire_model_slot(directory):
        if hashlib.sha256(payload).hexdigest() != expected:
            raise ValueError("invalid SHA-256")
        fd, name = tempfile.mkstemp(dir=directory, suffix=".part")
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name, directory / "qwen.gguf")
        finally:
            Path(name).unlink(missing_ok=True)


def receive_ready(process: subprocess.Popen[str], expected: str) -> None:
    assert process.stdout is not None
    assert select.select([process.stdout], [], [], 10)[0]
    assert process.stdout.readline().strip() == "READY " + expected


def main() -> None:
    binary = sys.argv[1]
    with tempfile.TemporaryDirectory(prefix="triade-writer-") as root:
        directory = Path(root)
        target = directory / "qwen.gguf"
        initial, replacement = b"original", b"replacement"
        initial_hash = hashlib.sha256(initial).hexdigest()
        replacement_hash = hashlib.sha256(replacement).hexdigest()
        write_fixture(directory, initial, initial_hash)
        original_inode = target.stat().st_ino
        with subprocess.Popen(
            [binary, str(target)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        ) as reader:
            try:
                receive_ready(reader, "original")
                try:
                    write_fixture(directory, replacement, replacement_hash)
                except ModelSlotDenied:
                    pass
                else:
                    raise AssertionError("writer entered active reader lease")
                assert target.read_bytes() == initial
                assert target.stat().st_ino == original_inode
                assert reader.stdin is not None
                reader.stdin.write("release\n")
                reader.stdin.flush()
                assert reader.wait(timeout=10) == 0
            finally:
                if reader.poll() is None:
                    reader.kill()
                    reader.wait(timeout=10)
        try:
            write_fixture(directory, replacement, initial_hash)
        except ValueError:
            pass
        else:
            raise AssertionError("bad digest accepted")
        assert target.read_bytes() == initial
        write_fixture(directory, replacement, replacement_hash)
        assert target.read_bytes() == replacement
        assert target.stat().st_ino != original_inode
        with acquire_model_slot(directory):
            denied = subprocess.run(
                [binary, str(target)],
                input="release\n",
                text=True,
                capture_output=True,
                timeout=10,
                check=False,
            )
            assert denied.returncode == 3
        recovered = subprocess.run(
            [binary, str(target)],
            input="release\n",
            text=True,
            capture_output=True,
            timeout=10,
            check=True,
        )
        assert recovered.stdout.strip() == "READY replacement"
        assert not list(directory.glob("*.part"))
    print(
        "MODEL_WRITER_INTEROP_PASS reader_blocks_writer=true "
        "writer_blocks_reader=true invalid_hash_denied=true "
        "replacement_verified=true recovered=true physical_android=false"
    )


if __name__ == "__main__":
    main()
