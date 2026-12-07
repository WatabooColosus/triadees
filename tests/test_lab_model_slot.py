"""Real POSIX lock contention tests, not physical model residency tests."""

import os
import subprocess
import sys

import pytest

from triade.learning.lab_model_slot import ModelSlotDenied, acquire_model_slot

pytestmark = pytest.mark.skipif(
    sys.platform != "linux", reason="Linux host slot protocol"
)


def contender(path):
    script = (
        "import fcntl,sys; f=open(sys.argv[1],'a+b'); "
        "fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)"
    )
    return subprocess.run(
        [
            sys.executable,
            "-c",
            script,
            str(path),
        ],
        capture_output=True,
        timeout=5,
        check=False,
    )


def test_slot_shared_with_other_process(tmp_path):
    tmp_path.chmod(0o700)
    path = tmp_path / "native.slot"
    with acquire_model_slot(tmp_path) as fd:
        inode = os.fstat(fd).st_ino
        assert contender(path).returncode != 0
        with (
            pytest.raises(ModelSlotDenied, match="model_slot_busy"),
            acquire_model_slot(tmp_path),
        ):
            pytest.fail("second acquisition must not succeed")
    assert contender(path).returncode == 0
    assert path.stat().st_ino == inode


def test_callback_failure_releases_slot(tmp_path):
    tmp_path.chmod(0o700)
    with (
        pytest.raises(RuntimeError, match="worker failed"),
        acquire_model_slot(tmp_path),
    ):
        raise RuntimeError("worker failed")
    with acquire_model_slot(tmp_path):
        pass


def test_private_directory_required(tmp_path):
    tmp_path.chmod(0o755)
    with (
        pytest.raises(ModelSlotDenied, match="directory_not_private"),
        acquire_model_slot(tmp_path),
    ):
        pytest.fail("public directory accepted")


def test_symlink_slot_rejected(tmp_path):
    tmp_path.chmod(0o700)
    target = tmp_path / "other"
    target.write_text("unchanged")
    (tmp_path / "native.slot").symlink_to(target)
    with (
        pytest.raises(ModelSlotDenied, match="slot_unavailable"),
        acquire_model_slot(tmp_path),
    ):
        pytest.fail("symlink accepted")
    assert target.read_text() == "unchanged"
