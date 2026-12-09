"""Exclusive local recovery ledger for an experimental Runner lifecycle."""

import fcntl
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


class RestLedger:
    """Hold a cooperative process lock until close; restart recovery conservatively."""

    def __init__(self, path):
        self.path = Path(path).absolute()
        self.lock_path = self.path.with_suffix(".lock")
        if (
            not self.path.parent.is_dir()
            or self.path.parent != self.path.parent.resolve()
            or self.path.is_symlink()
            or self.lock_path.is_symlink()
        ):
            raise ValueError("invalid rest ledger path")
        self.lock = self.lock_path.open("ab")
        self.failed = False
        try:
            fcntl.flock(self.lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.record = self._read()
        except BaseException:
            self.lock.close()
            raise

    def _read(self):
        if not self.path.exists():
            return None
        if not self.path.is_file() or self.path.stat().st_size > 1024:
            raise ValueError("invalid rest ledger")
        record = json.loads(self.path.read_text(encoding="utf-8"))
        if (
            not isinstance(record, dict)
            or set(record) != {"schema", "state", "delay_seconds"}
            or type(record["schema"]) is not int
            or record["schema"] != 1
            or record["state"] not in ("inflight", "rest")
            or type(record["delay_seconds"]) is not int
            or not 15 <= record["delay_seconds"] <= 120
            or (record["state"] == "inflight" and record["delay_seconds"] != 120)
        ):
            raise ValueError("invalid rest ledger contract")
        return record

    @classmethod
    def inspect(cls, path):
        """Read the atomic record without acquiring the writer lease or creating files."""
        reader = cls.__new__(cls)
        reader.path = Path(path).absolute()
        if (
            reader.path.parent != reader.path.parent.resolve()
            or reader.path.is_symlink()
        ):
            raise ValueError("invalid rest ledger path")
        return reader._read()

    def restore(self, gate, now):
        if self.record is not None:
            # Monotonic epochs may change across reboot. Never subtract wall time.
            gate.complete(now, self.record["delay_seconds"], discarded=False)

    def _write(self, state, delay):
        if self.failed or self.lock.closed:
            raise RuntimeError("rest ledger unavailable")
        record = {"schema": 1, "state": state, "delay_seconds": delay}
        partial = None
        try:
            with NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self.path.parent, delete=False
            ) as out:
                partial = Path(out.name)
                json.dump(record, out, sort_keys=True)
                out.flush()
                os.fsync(out.fileno())
            os.replace(partial, self.path)
            fd = os.open(self.path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
            self.record = record
        except BaseException:
            self.failed = True
            raise
        finally:
            if partial is not None:
                partial.unlink(missing_ok=True)

    def begin(self):
        self._write("inflight", 120)

    def finish(self, delay):
        self._write("rest", delay)

    def close(self):
        self.lock.close()
