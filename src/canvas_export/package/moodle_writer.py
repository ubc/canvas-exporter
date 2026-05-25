"""Moodle .mbz writer: deterministic gzipped tar with atomic rename.

Mirrors :class:`ZipWriter`'s contract — small entries buffer in memory, large
binary entries spool to disk (so multi-GB embeds don't fan out into RAM).
Both flush to ``<dest>.tmp`` on ``__exit__`` and ``os.replace`` to the final
path on clean exit. Two exports of the same bundle must be byte-identical.

Determinism details:
- Tar header ``mtime``, ``uid``, ``gid``, ``uname``, ``gname`` are pinned.
- Gzip header ``mtime`` is pinned (default would carry the build time).

Spool readback: large binary entries spool to disk and are reopened by
path at flush. The spool fd is deliberately *not* held open between write
and flush — one held fd per blob would exhaust ``RLIMIT_NOFILE`` on
parallel runs of file-heavy courses, where open fds scale as
``workers × unique blobs``. Instead each spool entry carries an optional
``recover`` callable: if the spool file has been unlinked by the time
flush reopens it, ``recover`` re-streams the bytes from the original
source. macOS XProtect is the known trigger — it can silently delete a
spool file whose *contents* match a YARA rule (real case: a course PDF),
unlinking the dirent seconds after the rename.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import os
import shutil
import tarfile
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import IO, Self

from isal import igzip

_CHUNK = 1 << 20  # 1 MiB

# A spool entry's flush-time fallback: re-streams the blob from its
# original source when the spool file was unlinked before flush.
_Recover = Callable[[], IO[bytes]] | None


class MoodleBackupWriter:
    """Buffered, deterministic gzipped-tar writer for Moodle .mbz backups.

    Small entries (XML, JSON) sit in an in-memory dict; large binary entries
    written via :meth:`write_stream` spool to a temp dir on the same
    filesystem as the output and are streamed into the tar at flush time.
    """

    _ORDER_PREFIXES = (
        "moodle_backup.xml",
        "course/",
        "sections/",
        "activities/",
    )

    def __init__(self, dest_path: Path):
        self.dest = Path(dest_path)
        self.tmp = self.dest.with_suffix(self.dest.suffix + ".tmp")
        self._buffer: dict[str, bytes] = {}
        # arcname -> (spool_path, size, recover). No fd is held: the spool
        # file is reopened by path at flush, with ``recover`` as the
        # fallback if it vanished meanwhile. See module docstring.
        self._spool: dict[str, tuple[Path, int, _Recover]] = {}
        self._spool_dir: Path | None = None

    def __enter__(self) -> Self:
        self.dest.parent.mkdir(parents=True, exist_ok=True)
        self._buffer = {}
        self._spool = {}
        # Co-locate spool with the output so atomic rename and disk-pressure
        # signals share the same filesystem. Hidden prefix keeps it out of
        # glob-based test assertions.
        self._spool_dir = Path(
            tempfile.mkdtemp(prefix=f".{self.dest.name}.spool.", dir=self.dest.parent)
        )
        return self

    def write_text(self, arcname: str, text: str) -> None:
        self._reserve(arcname)
        self._buffer[arcname] = text.encode("utf-8")

    def write_bytes(self, arcname: str, data: bytes) -> None:
        self._reserve(arcname)
        self._buffer[arcname] = data

    def write_stream(
        self,
        arcname: str,
        opener: Callable[[], IO[bytes]],
        size: int,
        *,
        recover: _Recover = None,
    ) -> None:
        """Spool a streamed blob to disk; flushed into the tar at ``__exit__``.

        ``opener`` returns a freshly-opened file-like reader; this method
        owns the read-and-close. ``size`` must equal the total bytes the
        opener will yield — it's used as the tar header size, so a mismatch
        would produce a corrupt archive. The check after the copy fails
        loudly rather than silently writing the wrong bytes.

        ``recover`` is the flush-time fallback if the spool file is
        unlinked before ``__exit__`` (see module docstring); it must
        re-yield the same bytes. Without it, a vanished spool file fails
        the build.
        """
        self._reserve(arcname)
        assert self._spool_dir is not None, "writer must be entered as a context"
        spool_name = hashlib.sha1(arcname.encode("utf-8")).hexdigest()
        spool_path = self._spool_dir / spool_name
        with opener() as src, open(spool_path, "wb") as dst:
            shutil.copyfileobj(src, dst, length=_CHUNK)
            actual = dst.tell()
        if actual != size:
            raise ValueError(f"spool size mismatch for {arcname}: declared {size}, got {actual}")
        self._spool[arcname] = (spool_path, size, recover)

    def write_stream_with_content_hash(
        self,
        opener: Callable[[], IO[bytes]],
        *,
        recover: _Recover = None,
    ) -> tuple[str, int]:
        """Spool a blob to disk while computing its SHA1; register under
        ``files/<ab>/<sha1>``. Returns ``(contenthash_hex, size)``.

        Used for Moodle's content-addressed file store, where the arcname
        is derived from the content hash and can't be known up front. The
        spool write and SHA1 computation share one read pass over the
        source stream (vs. the two passes the caller would do if it had
        to hash first and then ``write_stream``).

        Idempotent on contenthash: if a blob with this hash was already
        registered, the second spool file is discarded and the existing
        arcname kept. Callers can rely on the returned hash without
        checking ``has(...)`` first.

        ``recover`` is the flush-time fallback if the spool file is
        unlinked before ``__exit__`` (see module docstring); it must
        re-yield the same bytes. Without it, a vanished spool file fails
        the build.
        """
        assert self._spool_dir is not None, "writer must be entered as a context"
        # Spool to a pending name first — we only know the final arcname
        # after the read completes and SHA1 is finalised.
        pending = self._spool_dir / f".pending.{os.urandom(8).hex()}"
        h = hashlib.sha1()
        size = 0
        with opener() as src, open(pending, "wb") as dst:
            while chunk := src.read(_CHUNK):
                h.update(chunk)
                size += len(chunk)
                dst.write(chunk)
        contenthash = h.hexdigest()
        arcname = f"files/{contenthash[:2]}/{contenthash}"
        if arcname in self._buffer or arcname in self._spool:
            pending.unlink(missing_ok=True)
            return contenthash, size
        spool_name = hashlib.sha1(arcname.encode("utf-8")).hexdigest()
        final_path = self._spool_dir / spool_name
        os.rename(pending, final_path)
        self._spool[arcname] = (final_path, size, recover)
        return contenthash, size

    def has(self, arcname: str) -> bool:
        return arcname in self._buffer or arcname in self._spool

    def files(self) -> list[str]:
        return sorted({*self._buffer, *self._spool}, key=self._sort_key)

    def _reserve(self, arcname: str) -> None:
        if arcname in self._buffer or arcname in self._spool:
            raise ValueError(f"duplicate entry: {arcname}")

    def _sort_key(self, name: str) -> tuple[int, str]:
        for i, prefix in enumerate(self._ORDER_PREFIXES):
            if name == prefix or (prefix.endswith("/") and name.startswith(prefix)):
                return (i, name)
        return (len(self._ORDER_PREFIXES), name)

    def __exit__(self, exc_type, exc, tb) -> None:
        try:
            if exc_type is not None:
                with contextlib.suppress(OSError):
                    self.tmp.unlink(missing_ok=True)
                return
            try:
                # Pin gzip header mtime=0 so two runs produce identical bytes;
                # filename="" avoids embedding the source filename in the header.
                with (
                    open(self.tmp, "wb") as raw,
                    igzip.GzipFile(
                        filename="",
                        fileobj=raw,
                        mode="wb",
                        mtime=0,
                        # isal's SIMD igzip, level 1. The .mbz bulk is
                        # already-compressed media embedded from
                        # web_resources/ (PDFs, JPEGs, MP4s), so the gzip
                        # pass barely shrinks it — it's near-pure
                        # throughput cost. igzip runs that pass ~3.4×
                        # faster than stdlib zlib (measured 84 → 286
                        # MB/s) for the same output size, emitting a
                        # byte-valid gzip stream. Output bytes differ
                        # from a zlib build (different DEFLATE encoder);
                        # re-runs of one build stay byte-identical.
                        compresslevel=1,
                    ) as gz,
                    tarfile.open(
                        fileobj=gz,
                        mode="w|",
                        format=tarfile.USTAR_FORMAT,
                    ) as tf,
                ):
                    for name in self.files():
                        info = tarfile.TarInfo(name)
                        info.mtime = 0
                        info.uid = 0
                        info.gid = 0
                        info.uname = ""
                        info.gname = ""
                        info.mode = 0o644
                        info.type = tarfile.REGTYPE
                        if name in self._buffer:
                            payload = self._buffer[name]
                            info.size = len(payload)
                            tf.addfile(info, io.BytesIO(payload))
                        else:
                            spool_path, size, recover = self._spool[name]
                            info.size = size
                            try:
                                src = open(spool_path, "rb")  # noqa: SIM115 — closed below
                            except FileNotFoundError:
                                # Spool dirent unlinked before flush
                                # (XProtect-style); re-stream from source.
                                if recover is None:
                                    raise
                                with recover() as rsrc:
                                    tf.addfile(info, rsrc)
                            else:
                                with src:
                                    tf.addfile(info, src)
                os.replace(self.tmp, self.dest)
            except Exception:
                with contextlib.suppress(OSError):
                    self.tmp.unlink(missing_ok=True)
                raise
        finally:
            if self._spool_dir is not None:
                shutil.rmtree(self._spool_dir, ignore_errors=True)
                self._spool_dir = None
