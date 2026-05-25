from __future__ import annotations

import contextlib
import os
import zipfile
from pathlib import Path
from typing import Self


class ZipWriter:
    """Generic buffered ZIP writer with deterministic timestamps and atomic write.

    Buffers entries in memory and writes them to the zip on ``__exit__`` in the
    order defined by :meth:`_sort_key`. Writes to ``<dest>.tmp`` and renames on
    clean exit; unlinks the tmp on exception.

    Subclass and override :meth:`_sort_key` to impose a custom ordering.
    """

    _DETERMINISTIC_TIME = (1980, 1, 1, 0, 0, 0)

    def __init__(self, dest_path: Path):
        self.dest = Path(dest_path)
        self.tmp = self.dest.with_suffix(self.dest.suffix + ".tmp")
        self._buffer: dict[str, str] = {}

    def __enter__(self) -> Self:
        self.dest.parent.mkdir(parents=True, exist_ok=True)
        self._buffer = {}
        return self

    def write_text(self, arcname: str, text: str) -> None:
        if arcname in self._buffer:
            raise ValueError(f"duplicate entry: {arcname}")
        self._buffer[arcname] = text

    def has(self, arcname: str) -> bool:
        return arcname in self._buffer

    def files(self) -> list[str]:
        return sorted(self._buffer.keys(), key=self._sort_key)

    def _sort_key(self, name: str) -> tuple:
        return (name,)

    def __exit__(self, exc_type, exc, tb) -> None:
        if exc_type is not None:
            return
        try:
            with zipfile.ZipFile(
                self.tmp,
                mode="w",
                compression=zipfile.ZIP_DEFLATED,
                compresslevel=6,
            ) as zf:
                for name in self.files():
                    info = zipfile.ZipInfo(name, date_time=self._DETERMINISTIC_TIME)
                    info.compress_type = zipfile.ZIP_DEFLATED
                    info.external_attr = 0o644 << 16
                    zf.writestr(info, self._buffer[name].encode("utf-8"))
            os.replace(self.tmp, self.dest)
        except Exception:
            with contextlib.suppress(OSError):
                self.tmp.unlink(missing_ok=True)
            raise
