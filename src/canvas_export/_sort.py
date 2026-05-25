"""Sort key for course ids — numeric before lex, used by the CLI summary code."""

from __future__ import annotations


def course_id_sort_key(cid: str) -> tuple[int, str]:
    """Sort numeric course ids ahead of (and as integers, not lex) any
    non-numeric ids. Stable across runs.

    >>> sorted(["10", "2", "abc", "1"], key=course_id_sort_key)
    ['1', '2', '10', 'abc']
    """
    return (0, f"{int(cid):020d}") if cid.isdigit() else (1, cid)
