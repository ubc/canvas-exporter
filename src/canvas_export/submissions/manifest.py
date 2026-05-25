from __future__ import annotations

import json
import threading
from collections.abc import Iterable
from pathlib import Path


class Manifest:
    """Append-only JSONL record of completed downloads, keyed by (kind, key)."""

    def __init__(self, path: Path, enabled: bool = True):
        self.path = path
        self.enabled = enabled
        self._done: set[tuple[str, str]] = set()
        self._lock = threading.Lock()
        self._fh = None
        if self.enabled and self.path.exists():
            self._load()

    def _load(self) -> None:
        try:
            with self.path.open("r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rec = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    kind = rec.get("kind")
                    key = rec.get("key")
                    if kind and key:
                        self._done.add((kind, str(key)))
        except OSError:
            pass

    def is_done(self, kind: str, key: str) -> bool:
        if not self.enabled:
            return False
        return (kind, str(key)) in self._done

    def mark(self, kind: str, key: str, **extra) -> None:
        if not self.enabled:
            return
        rec = {"kind": kind, "key": str(key), **extra}
        with self._lock:
            self._done.add((kind, str(key)))
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec) + "\n")

    def known_keys(self, kind: str) -> Iterable[str]:
        return (k for (kk, k) in self._done if kk == kind)
