"""Instructor-facing grading scheme page.

Renders ``grading_standards`` rows — custom letter-grade scales attached to
the course. Canvas stores ``data`` as a JSON array of ``[letter, bound]``
pairs; ``version=1`` puts MAX descending, ``version=2`` puts MIN ascending
(same shape the Moodle emitter handles in ``gradebook._build_grade_letters``).
"""

from __future__ import annotations

import json
import logging
from html import escape
from typing import Any

log = logging.getLogger(__name__)


def _parse_data(value: Any) -> list[tuple[str, float]]:
    """Return list of ``(letter, percent)`` pairs.

    Percents are normalised to 0..100 (Canvas stores them as 0..1 decimals).
    Invalid rows are dropped. Order of the returned list matches the input.
    """
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (ValueError, TypeError):
            return []
    if not isinstance(value, list):
        return []
    pairs: list[tuple[str, float]] = []
    for row in value:
        if not isinstance(row, (list, tuple)) or len(row) < 2:
            continue
        try:
            pct = float(row[1])
        except (TypeError, ValueError):
            continue
        if pct <= 1.0:
            pct *= 100.0
        pairs.append((str(row[0]).strip(), pct))
    return pairs


def _scheme_table(standard: dict[str, Any]) -> str:
    """Render one grading_standards row as a table with descending min-percent."""
    pairs = _parse_data(standard.get("data"))
    if not pairs:
        return ""

    # Normalise to (letter, MIN_percent). Version 1 stores MAX values
    # descending — each letter's MIN is the next row's MAX, or 0 for the
    # last. Version 2 already stores MINs (and is usually ascending).
    version = standard.get("version") or 1
    if version == 1:
        norm: list[tuple[str, float]] = []
        for i, (letter, _) in enumerate(pairs):
            min_pct = pairs[i + 1][1] if (i + 1) < len(pairs) else 0.0
            norm.append((letter, min_pct))
        pairs = norm

    # Display: descending so the highest grade is at the top.
    pairs = sorted(pairs, key=lambda p: -p[1])
    rows = "\n".join(
        f"<tr><td>{escape(letter)}</td><td>{pct:.1f}%</td></tr>" for letter, pct in pairs
    )
    title = escape(str(standard.get("title") or f"Scheme {standard.get('id')}"))
    return (
        f"<h2>{title}</h2>\n"
        '<table class="grading-scheme-table">\n'
        "<thead><tr><th>Letter</th><th>Min %</th></tr></thead>\n"
        f"<tbody>\n{rows}\n</tbody>\n</table>"
    )


def grading_scheme_body(grading_standards: list[dict[str, Any]]) -> str:
    """Render every grading_standards row attached to the course.

    Returns empty string when the list is empty — the caller skips writing
    the page in that case.
    """
    tables = [t for t in (_scheme_table(s) for s in grading_standards) if t]
    if not tables:
        return ""
    banner = (
        '<div class="admin-banner"><strong>Grading scheme</strong> &mdash; '
        "letter-grade cutoffs used to translate raw percentages into final "
        "letter grades.</div>\n"
    )
    return banner + "\n".join(tables)
