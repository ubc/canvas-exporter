"""Shared sort keys used by every emitter.

Centralising these keeps the three emitter packages (html_site, wxr, moodle)
in lockstep — if a tiebreaker changes, it changes everywhere at once instead
of drifting per-format.
"""

from __future__ import annotations

from typing import Any

# `Any` rather than `Mapping[str, Any]` because callers pass TypedDict rows
# (PageRow, ModuleRow, …), and ty doesn't treat TypedDicts as structurally
# assignable to Mapping. Keeping the parameter loose lets `sorted()` infer
# the precise element type from the iterable.


def module_sort_key(row: Any) -> tuple[int, str]:
    """Sort key for a Canvas module row: ``position`` then ``id``.

    The id is a stable tiebreaker — Canvas usually assigns distinct positions,
    but when it doesn't the id keeps the order deterministic across runs.
    """
    return (int(row.get("position") or 0), str(row.get("id")))


def module_item_sort_key(row: Any) -> tuple[int, str]:
    """Sort key for a Canvas module_item row: ``position`` then ``id``."""
    return (int(row.get("position") or 0), str(row.get("id")))
