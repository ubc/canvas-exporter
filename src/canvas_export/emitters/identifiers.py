from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable

from slugify import slugify as _slugify

_NAMESPACE = "canvas-export"


def cc_identifier(kind: str, canvas_id: int | str) -> str:
    """Stable 32-char hex identifier derived from kind + Canvas id.

    Stable IDs let two exports of the same course be byte-diffable.
    """
    digest = hashlib.md5(f"{_NAMESPACE}:{kind}:{canvas_id}".encode()).hexdigest()
    return digest


_INVALID_FS = re.compile(r"[^A-Za-z0-9._-]+")


def safe_slug(text: str | None, fallback: str = "untitled", max_length: int = 80) -> str:
    """File-system-safe slug for use inside output archives."""
    if not text:
        text = fallback
    s = _slugify(text, max_length=max_length, lowercase=True) or fallback
    s = _INVALID_FS.sub("-", s).strip("-_.") or fallback
    return s


def unique_slugs(titles: Iterable[str]) -> list[str]:
    """Generate slugs that are unique within the given list."""
    out: list[str] = []
    seen: dict[str, int] = {}
    used: set[str] = set()
    for t in titles:
        base = safe_slug(t)
        candidate = base
        # A previous title may have already produced this slug either as its
        # own base or via suffixing (e.g. "Foo" + "Foo" -> "foo", "foo-1";
        # then a third title "Foo 1" would also slugify to "foo-1"). Walk the
        # counter forward until we land on something unused.
        while candidate in used:
            seen[base] = seen.get(base, 0) + 1
            candidate = f"{base}-{seen[base]}"
        seen.setdefault(base, 0)
        used.add(candidate)
        out.append(candidate)
    return out
