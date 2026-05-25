"""Jinja2 environment scoped to this emitter's ``templates/`` plus Moodle-specific filters."""

from __future__ import annotations

from datetime import UTC, datetime
from functools import lru_cache
from typing import Any

from jinja2 import Environment, PackageLoader, select_autoescape

from canvas_export.emitters.moodle._phpserialize import php_serialize

# XML 1.0 forbids C0 control chars except \t (0x09), \n (0x0A), \r (0x0D).
# Canvas WYSIWYG content occasionally carries strays (paste-from-Word, OCR'd
# PDFs). Postgres TEXT rejects \x00 outright ("invalid byte sequence for
# encoding UTF8"); MySQL accepts. Strip at the render boundary so every
# generated XML string is XML-1.0 valid and Postgres-restorable regardless of
# which template or field the bytes came in through.
_XML_FORBIDDEN = str.maketrans(
    {chr(i): None for i in range(0x20) if i not in (0x09, 0x0A, 0x0D)}
)


@lru_cache(maxsize=1)
def env() -> Environment:
    e = Environment(
        loader=PackageLoader("canvas_export.emitters.moodle", "templates"),
        autoescape=select_autoescape(default=True, default_for_string=True),
        trim_blocks=False,
        lstrip_blocks=False,
        keep_trailing_newline=True,
    )
    e.filters["xnone"] = _xnone
    e.filters["phpser"] = _phpser
    e.filters["unixts"] = _unixts
    e.filters["max_chars"] = _max_chars
    e.filters["max_number"] = _max_number
    e.filters["max_int"] = _max_int
    return e


def render(template_name: str, **context: Any) -> str:
    return env().get_template(template_name).render(**context).translate(_XML_FORBIDDEN)


def _xnone(value: Any) -> str:
    """Render Python None as Moodle's ``$@NULL@$`` sentinel.

    Only safe for columns with ``NOTNULL="false"`` in the Moodle schema —
    Moodle's restore parser converts the sentinel to a DB NULL, which a
    NOT-NULL column will reject (hard on Postgres, soft on MySQL with
    relaxed sql_mode). Check ``docs/moodle_schema/`` before adding new
    callers.
    """
    if value is None or value == "":
        return "$@NULL@$"
    return str(value)


def _phpser(value: Any) -> str:
    return php_serialize(value)


def _max_chars(value: Any, n: int = 255) -> str:
    """Hard-cut to ``n`` characters for Moodle XML fields backed by CHAR(<=n).

    Postgres-backed Moodle rejects oversized values; MySQL silently truncates.
    Run at the render boundary so plan-time values keep the full original text
    for use in TEXT-typed fields (e.g. ``mod_label``'s ``<intro>``).
    """
    if value is None:
        return ""
    s = str(value)
    return s if len(s) <= n else s[:n]


def _max_number(value: Any, precision: int, scale: int) -> str:
    """Clamp and format for Moodle XMLDB ``TYPE="number" LENGTH=P DECIMALS=S``.

    That maps to Postgres ``NUMERIC(P, S)``, which permits at most ``P - S``
    digits before the decimal. Values exceeding ``10**(P-S) - 10**-S`` cause
    "numeric field overflow" on restore. Canvas allows arbitrary float values
    for ``points_possible`` and similar fields, so we clamp at the boundary.
    """
    max_v = 10 ** (precision - scale) - 10 ** -scale
    v = 0.0 if value is None else float(value)
    if v > max_v:
        v = max_v
    elif v < -max_v:
        v = -max_v
    return f"{v:.{scale}f}"


def _max_int(value: Any, length: int) -> int:
    """Coerce to an integer for Moodle XMLDB ``TYPE="int" LENGTH=N`` columns.

    Postgres maps Moodle int columns to ``bigint``; rendering a decimal
    string like ``"1.00000"`` into one trips
    ``invalid input syntax for type bigint``. This filter rounds floats /
    Decimals to the nearest int and clamps to Moodle's ``LENGTH=N`` digit
    convention (``10**N - 1``), preserving sign for fields like
    ``mod_assign.grade`` that allow negatives to flag a scale.
    """
    if value is None or value == "":
        return 0
    v = int(round(float(value)))
    bound = 10**length - 1
    if v > bound:
        return bound
    if v < -bound:
        return -bound
    return v


def _unixts(value: Any) -> int:
    """Coerce ISO-8601 / datetime / numeric to an integer Unix timestamp.

    None, empty, or unparseable input → 0 (Moodle's "unset" convention).
    """
    if value is None or value == "":
        return 0
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, datetime):
        dt = value if value.tzinfo else value.replace(tzinfo=UTC)
        return int(dt.timestamp())
    try:
        s = str(value).replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return int(dt.timestamp())
    except ValueError, TypeError:
        return 0
