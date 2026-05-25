"""MoodleBackupWriter spool behaviour.

Covers the spool round-trip, the bounded-fd contract (no held fd per
spooled blob), and the ``recover`` fallback for a spool file unlinked
before flush — the XProtect-style async-delete failure mode.
"""

from __future__ import annotations

import io
import os
import tarfile

import pytest

from canvas_export.package.moodle_writer import MoodleBackupWriter


def _read_member(mbz_path, arcname: str) -> bytes:
    with tarfile.open(mbz_path, "r:gz") as tf:
        fh = tf.extractfile(arcname)
        assert fh is not None, f"{arcname} missing from {mbz_path}"
        return fh.read()


def test_write_stream_round_trips(tmp_path):
    target = tmp_path / "out.mbz"
    blob = b"hello world\n" * 1000
    with MoodleBackupWriter(target) as w:
        w.write_text("moodle_backup.xml", "<x/>")
        w.write_stream("files/ab/blob", lambda: io.BytesIO(blob), len(blob))
    assert _read_member(target, "files/ab/blob") == blob


def test_content_hash_round_trips(tmp_path):
    target = tmp_path / "out.mbz"
    blob = b"content-addressed payload " * 300
    with MoodleBackupWriter(target) as w:
        w.write_text("moodle_backup.xml", "<x/>")
        chash, size = w.write_stream_with_content_hash(lambda: io.BytesIO(blob))
    assert size == len(blob)
    assert _read_member(target, f"files/{chash[:2]}/{chash}") == blob


def test_spool_does_not_hold_one_fd_per_entry(tmp_path):
    """The fd-exhaustion regression guard: spooling N blobs must not leak
    N open fds. Pre-fix each spool entry held its read fd until __exit__,
    so a file-heavy course under many workers blew past RLIMIT_NOFILE."""
    fd_dir = "/dev/fd"
    if not os.path.isdir(fd_dir):
        pytest.skip("no /dev/fd on this platform")
    target = tmp_path / "out.mbz"
    n = 64
    with MoodleBackupWriter(target) as w:
        w.write_text("moodle_backup.xml", "<x/>")
        before = len(os.listdir(fd_dir))
        for i in range(n):
            data = f"blob-{i}".encode() * 64
            w.write_stream(f"files/ab/blob{i:03d}", lambda d=data: io.BytesIO(d), len(data))
        grew = len(os.listdir(fd_dir)) - before
    # Generous slack for incidental fds; pre-fix this grew by ~n.
    assert grew < 8, f"open fds grew by {grew} across {n} spooled entries"


def test_recover_runs_when_spool_file_deleted_before_flush(tmp_path):
    """A spool dirent unlinked after the write (XProtect-style) is rescued
    by the ``recover`` callable instead of stranding the build."""
    target = tmp_path / "out.mbz"
    blob = b"recovered bytes " * 500
    with MoodleBackupWriter(target) as w:
        w.write_text("moodle_backup.xml", "<x/>")
        w.write_stream(
            "files/ab/blob",
            lambda: io.BytesIO(blob),
            len(blob),
            recover=lambda: io.BytesIO(blob),
        )
        spool_path, _size, _recover = w._spool["files/ab/blob"]
        spool_path.unlink()  # simulate the async delete
        assert not spool_path.exists()
    assert target.exists()
    assert _read_member(target, "files/ab/blob") == blob


def test_content_hash_recover_runs_when_spool_deleted(tmp_path):
    target = tmp_path / "out.mbz"
    blob = b"content-addressed recovery " * 400
    with MoodleBackupWriter(target) as w:
        w.write_text("moodle_backup.xml", "<x/>")
        chash, _size = w.write_stream_with_content_hash(
            lambda: io.BytesIO(blob),
            recover=lambda: io.BytesIO(blob),
        )
        arcname = f"files/{chash[:2]}/{chash}"
        spool_path, _size, _recover = w._spool[arcname]
        spool_path.unlink()
    assert _read_member(target, arcname) == blob


def test_missing_spool_without_recover_fails_the_build(tmp_path):
    """No ``recover`` supplied: a vanished spool file fails loudly and
    leaves neither the final .mbz nor the .tmp behind."""
    target = tmp_path / "out.mbz"
    blob = b"x" * 256
    with pytest.raises(FileNotFoundError), MoodleBackupWriter(target) as w:
        w.write_text("moodle_backup.xml", "<x/>")
        w.write_stream("files/ab/blob", lambda: io.BytesIO(blob), len(blob))
        spool_path, _size, _recover = w._spool["files/ab/blob"]
        spool_path.unlink()
    assert not target.exists()
    assert not (tmp_path / "out.mbz.tmp").exists()
