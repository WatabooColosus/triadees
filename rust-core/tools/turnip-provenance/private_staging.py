"""Host-only pre-admission audit of a private driver directory.

No staging writes, dynamic linking, Android permission changes or authorization.
The supplied directory descriptor must come from a trusted caller.
"""

import hashlib
import os
import stat

from audit_driver import MAX_BYTES, require, validate_catalog
from audit_dynamic import SONAME, inspect_dynamic


def identity(info):
    return (
        info.st_dev,
        info.st_ino,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
        info.st_mode,
        info.st_uid,
        info.st_nlink,
    )


def review_private(directory_fd, catalog, entry_id, api):
    validate_catalog(catalog)
    matches = [entry for entry in catalog["approved"] if entry["id"] == entry_id]
    require(len(matches) == 1, "not approved")
    entry = matches[0]
    require(type(api) is int and entry["min_api"] <= api <= 35, "API unsupported")
    directory = os.fstat(directory_fd)
    require(
        stat.S_ISDIR(directory.st_mode)
        and directory.st_uid == os.geteuid()
        and stat.S_IMODE(directory.st_mode) == 0o700,
        "not an owner-private directory",
    )
    fd = os.open(
        SONAME,
        os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
        dir_fd=directory_fd,
    )
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        require(
            stat.S_ISREG(before.st_mode)
            and before.st_uid == os.geteuid()
            and stat.S_IMODE(before.st_mode) == 0o400
            and before.st_nlink == 1
            and before.st_size == entry["size"]
            and 64 <= before.st_size <= MAX_BYTES,
            "not an owner-private read-only driver",
        )
        digest = hashlib.sha256()
        remaining = before.st_size
        while remaining:
            block = stream.read(min(65536, remaining))
            require(bool(block), "file truncated")
            digest.update(block)
            remaining -= len(block)
        require(not stream.read(1), "file grew")
        require(digest.hexdigest() == entry["sha256"], "hash mismatch")
        result = inspect_dynamic(stream, before.st_size)
        require(identity(before) == identity(os.fstat(stream.fileno())), "file changed")
        current = os.stat(SONAME, dir_fd=directory_fd, follow_symlinks=False)
        require(identity(before) == identity(current), "path changed")
        require(
            identity(directory) == identity(os.fstat(directory_fd)), "directory changed"
        )
    return {
        **result,
        "sha256": entry["sha256"],
        "private_snapshot": "PASS",
        "audit_only": True,
        "android_runtime_verified": False,
        "load_authorized": False,
        "physical": False,
    }
