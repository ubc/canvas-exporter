"""Tests for ``canvas_export.course_identifier``.

Covers the lifted sanitiser, the identifier-folder resolver, the mapping CSV
writer, and the Postgres fetch helper (against a stub cursor so no DB is
touched).
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

import pytest

from canvas_export.course_identifier import (
    _IDENTIFIER_SQL,
    _IDENTIFIER_SQL_CPE,
    fetch_identifiers,
    identifier_folder_name,
    identifier_from_course_row,
    safe_folder_name,
    write_mapping_csv,
)

# --------------------------------------------------------------------------- #
# safe_folder_name                                                            #
# --------------------------------------------------------------------------- #


def test_safe_folder_name_preserves_spaces_and_alphanumerics() -> None:
    # Spaces are part of the SQL output (regexp_replace only strips
    # non-[a-zA-Z0-9 ]); the sanitiser must keep them.
    assert safe_folder_name("12345 - DEPTV 200 001 2026SS") == "12345 - DEPTV 200 001 2026SS"


def test_safe_folder_name_replaces_unsafe_runs_with_single_dash() -> None:
    # Slashes, colons, control bytes — anything outside [A-Za-z0-9 ._-] —
    # collapses to a single '-'. Surrounding spaces are preserved because
    # the SQL emits them.
    assert safe_folder_name("12345 / DEPTV: hello") == "12345 - DEPTV- hello"
    assert safe_folder_name("a///b") == "a-b"


def test_safe_folder_name_strips_outer_punctuation() -> None:
    assert safe_folder_name("...12345 - X...") == "12345 - X"


def test_safe_folder_name_empty_input_falls_back() -> None:
    assert safe_folder_name("") == "unknown"
    assert safe_folder_name("///") == "unknown"


# --------------------------------------------------------------------------- #
# identifier_folder_name                                                      #
# --------------------------------------------------------------------------- #


def test_identifier_folder_name_uses_mapped_identifier() -> None:
    id_map = {"12345": "12345 - DEPTV 200 001 2026SS"}
    assert identifier_folder_name("12345", id_map) == "12345 - DEPTV 200 001 2026SS"


def test_identifier_folder_name_falls_back_to_course_id_when_missing() -> None:
    assert identifier_folder_name("12345", {}) == "12345"


def test_identifier_folder_name_falls_back_when_value_is_empty() -> None:
    # A row may exist in the map but have an empty value (e.g. blank
    # course_code). Don't produce an empty folder name.
    assert identifier_folder_name("12345", {"12345": ""}) == "12345"


# --------------------------------------------------------------------------- #
# write_mapping_csv                                                           #
# --------------------------------------------------------------------------- #


def test_write_mapping_csv_preserves_input_order_and_blanks(tmp_path: Path) -> None:
    out = tmp_path / "sub" / "mapping.csv"
    write_mapping_csv(
        out,
        ["12345", "99999", "12346"],
        {"12345": "12345 - A", "12346": "12346 - C"},
    )
    rows = list(csv.reader(out.read_text(encoding="utf-8").splitlines()))
    assert rows == [
        ["course_id", "course_identifier"],
        ["12345", "12345 - A"],
        ["99999", ""],
        ["12346", "12346 - C"],
    ]


# --------------------------------------------------------------------------- #
# identifier_from_course_row — Python parity with the SQL                     #
# --------------------------------------------------------------------------- #


def _sql_oracle(course_id: int | str, course_code: str | None) -> str:
    """Pure-Python re-implementation of the SQL, used as parity oracle.

    Kept inline (rather than calling :func:`identifier_from_course_row`) so
    a regression that diverges the helper from the SQL is still caught.
    """
    import re

    cleaned = re.sub(r"[^a-zA-Z0-9 ]", "", course_code or "", flags=0)
    joined = f"{course_id} - {cleaned}"[:128]
    cleaned_fs = re.sub(r"[^A-Za-z0-9 ._-]+", "-", joined).strip(" -_.")
    return cleaned_fs or "unknown"


@pytest.mark.parametrize(
    "course_id,course_code",
    [
        (12345, "DEPTV 200 001 2026SS"),
        (12345, "DEPT/V 200: 001"),  # punctuation in the code
        (12345, ""),  # empty code
        (12345, None),  # missing code (TypedDict total=False)
        (12345, "A" * 200),  # overflow → SUBSTR caps at 128
        ("00099", "PHYS 101"),  # string id
        (1, "!"),  # all-punctuation code reduces to empty
    ],
)
def test_identifier_from_course_row_matches_sql_oracle(
    course_id: int | str, course_code: str | None
) -> None:
    row = (
        {"id": course_id, "course_code": course_code}
        if course_code is not None
        else {"id": course_id}
    )
    assert identifier_from_course_row(row) == _sql_oracle(course_id, course_code)  # type: ignore[arg-type]


def _sql_oracle_cpe(course_id: int | str, course_code: str | None, name: str | None) -> str:
    """Pure-Python re-implementation of the CPE-naming SQL, used as parity oracle."""
    import re

    cleaned_code = re.sub(r"[^a-zA-Z0-9 ]", "", course_code or "", flags=0)
    cleaned_name = re.sub(r"[^a-zA-Z0-9 ]", "", name or "", flags=0)
    joined = f"{course_id} - {cleaned_code} - {cleaned_name}"[:128]
    cleaned_fs = re.sub(r"[^A-Za-z0-9 ._-]+", "-", joined).strip(" -_.")
    return cleaned_fs or "unknown"


@pytest.mark.parametrize(
    "course_id,course_code,name",
    [
        (6399, "REPCRS0034202503", "Legal Update 2025 – Residential (BCFSA2025-LU65)"),
        (12345, "DEPTV 200", None),  # missing name → trailing segment empty
        (12345, None, "Some Name"),  # missing code
        (12345, "X", "Y" * 200),  # name overflows the 128 cap
        (12345, "X", "All / punct: ?"),  # punctuation strips out of name
    ],
)
def test_identifier_from_course_row_cpe_matches_sql_oracle(
    course_id: int | str, course_code: str | None, name: str | None
) -> None:
    row: dict[str, object] = {"id": course_id}
    if course_code is not None:
        row["course_code"] = course_code
    if name is not None:
        row["name"] = name
    assert identifier_from_course_row(row, use_cpe_naming=True) == _sql_oracle_cpe(  # type: ignore[arg-type]
        course_id, course_code, name
    )


def test_identifier_from_course_row_cpe_appends_name() -> None:
    # Concrete shape so a regression that swaps segment order is obvious.
    row = {"id": 6399, "course_code": "REPCRS0034202503", "name": "Legal Update 2025"}
    assert (
        identifier_from_course_row(row, use_cpe_naming=True)  # type: ignore[arg-type]
        == "6399 - REPCRS0034202503 - Legal Update 2025"
    )


# --------------------------------------------------------------------------- #
# fetch_identifiers                                                           #
# --------------------------------------------------------------------------- #


class _StubCursor:
    """Minimal cursor-like that records its execute() args and returns canned rows."""

    def __init__(self, rows: list[tuple[Any, Any]]) -> None:
        self._rows = rows
        self.executed: list[tuple[str, dict[str, Any]]] = []

    def __enter__(self) -> _StubCursor:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def execute(self, sql: str, params: dict[str, Any]) -> None:
        self.executed.append((sql, params))

    def fetchall(self) -> list[tuple[Any, Any]]:
        return list(self._rows)


class _StubConn:
    def __init__(self, rows: list[tuple[Any, Any]]) -> None:
        self.cursor_obj = _StubCursor(rows)

    def cursor(self) -> _StubCursor:
        return self.cursor_obj


def test_fetch_identifiers_returns_str_keyed_mapping() -> None:
    conn = _StubConn([(12345, "12345 - DEPTV 200"), (12346, "12346 - PHYS 101")])
    result = fetch_identifiers(conn, "canvas", ["12345", "12346"])  # type: ignore[arg-type]
    assert result == {"12345": "12345 - DEPTV 200", "12346": "12346 - PHYS 101"}
    # And we issued a single query with the int ids and the schema baked in.
    assert len(conn.cursor_obj.executed) == 1
    sql, params = conn.cursor_obj.executed[0]
    assert "FROM canvas.courses" in sql
    assert params == {"ids": [12345, 12346]}


def test_fetch_identifiers_empty_input_short_circuits() -> None:
    conn = _StubConn([])
    result = fetch_identifiers(conn, "canvas", [])  # type: ignore[arg-type]
    assert result == {}
    # No SQL should have been issued when the input list is empty.
    assert conn.cursor_obj.executed == []


def test_fetch_identifiers_rejects_invalid_schema() -> None:
    conn = _StubConn([])
    with pytest.raises(ValueError, match="invalid postgres schema name"):
        fetch_identifiers(conn, "canvas; DROP TABLE courses", ["12345"])  # type: ignore[arg-type]


def test_fetch_identifiers_uses_cpe_sql_when_flag_set() -> None:
    conn = _StubConn([(6399, "6399 - REPCRS0034202503 - Legal Update 2025")])
    result = fetch_identifiers(conn, "canvas", ["6399"], use_cpe_naming=True)  # type: ignore[arg-type]
    assert result == {"6399": "6399 - REPCRS0034202503 - Legal Update 2025"}
    sql, _ = conn.cursor_obj.executed[0]
    # The CPE SQL appends the name column; the default SQL doesn't.
    assert "regexp_replace(name" in sql
    assert sql == _IDENTIFIER_SQL_CPE.format(schema="canvas")


def test_fetch_identifiers_default_sql_omits_name() -> None:
    conn = _StubConn([(12345, "12345 - DEPTV 200")])
    fetch_identifiers(conn, "canvas", ["12345"])  # type: ignore[arg-type]
    sql, _ = conn.cursor_obj.executed[0]
    assert "regexp_replace(name" not in sql
    assert sql == _IDENTIFIER_SQL.format(schema="canvas")
