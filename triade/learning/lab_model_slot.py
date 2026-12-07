"""Laboratory POSIX lease compatible with the H13 Rust flock protocol.

Use the same app-private directory and native.slot inode as the Rust launcher.
This lease is for synchronous in-process work only: unload the model before
leaving the context. Exec workers must retain their own inherited descriptor.
No Android device, model residency, or production enforcement is certified here.
"""

from __future__ import annotations

import os
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

try:
    import fcntl
except ImportError:
    fcntl = None  # type: ignore[assignment]


class ModelSlotDenied(RuntimeError):
    """A lease cannot safely be acquired."""


@contextmanager
def acquire_model_slot(private_dir: Path) -> Iterator[int]:
    """Acquire the existing native slot without waiting or unlinking it."""
    if fcntl is None or not hasattr(os, "O_NOFOLLOW"):
        raise ModelSlotDenied("platform_not_supported")
    directory_fd = None
    fd = None
    try:
        directory_fd = os.open(
            private_dir, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        )
        directory = os.fstat(directory_fd)
        if directory.st_uid != os.getuid() or directory.st_mode & 0o077:
            raise ModelSlotDenied("directory_not_private")
        fd = os.open(
            "native.slot",
            os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK,
            0o600,
            dir_fd=directory_fd,
        )
        file = os.fstat(fd)
        if (
            not stat.S_ISREG(file.st_mode)
            or file.st_uid != os.getuid()
            or file.st_mode & 0o077
            or file.st_nlink != 1
        ):
            raise ModelSlotDenied("invalid_slot_inode")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ModelSlotDenied("model_slot_busy") from exc
    except OSError as exc:
        if fd is not None:
            os.close(fd)
        raise ModelSlotDenied("slot_unavailable") from exc
    except ModelSlotDenied:
        if fd is not None:
            os.close(fd)
        raise
    finally:
        if directory_fd is not None:
            os.close(directory_fd)
    assert fd is not None
    try:
        yield fd
    finally:
        if fd is not None:
            os.close(fd)
