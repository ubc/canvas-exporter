"""Minimal PHP serialize() emitter for Moodle backup XML.

Moodle stores small associative arrays in a few backup fields as PHP
serialize() output — most commonly the per-activity ``displayoptions``
column, e.g.::

    a:2:{s:12:"printheading";s:1:"0";s:10:"printintro";s:1:"0";}

Only the subset Moodle uses needs to round-trip: dicts/lists of strings,
ints, and bools. Bools serialize as ``b:0`` / ``b:1``. Strings use byte
length, not character count, per the PHP spec.
"""

from __future__ import annotations

from typing import Any


def php_serialize(value: Any) -> str:
    return _ser(value)


def _ser(v: Any) -> str:
    if v is None:
        return "N;"
    if isinstance(v, bool):
        return f"b:{1 if v else 0};"
    if isinstance(v, int):
        return f"i:{v};"
    if isinstance(v, float):
        return f"d:{v};"
    if isinstance(v, str):
        b = v.encode("utf-8")
        return f's:{len(b)}:"{v}";'
    if isinstance(v, dict):
        items = []
        for k, val in v.items():
            items.append(_ser(k))
            items.append(_ser(val))
        return f"a:{len(v)}:{{{''.join(items)}}}"
    if isinstance(v, (list, tuple)):
        items = []
        for i, val in enumerate(v):
            items.append(_ser(i))
            items.append(_ser(val))
        return f"a:{len(v)}:{{{''.join(items)}}}"
    raise TypeError(f"unserializable type for PHP: {type(v).__name__}")
