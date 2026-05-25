"""Tests for parse_course_ids — covers format detection and duplicate handling."""

from __future__ import annotations

import logging
from pathlib import Path

from canvas_export.cli import parse_course_ids


def _write(tmp_path: Path, body: str) -> Path:
    p = tmp_path / "ids.csv"
    p.write_text(body, encoding="utf-8")
    return p


# ---------------------------------------------------------------------------
# Format detection (one-per-line, CSV with header, CSV without header)
# ---------------------------------------------------------------------------


def test_parse_one_id_per_line(tmp_path):
    p = _write(tmp_path, "101\n202\n303\n")
    assert parse_course_ids(p) == ["101", "202", "303"]


def test_parse_skips_blank_and_comment_lines(tmp_path):
    p = _write(tmp_path, "# header comment\n101\n\n# another\n202\n")
    assert parse_course_ids(p) == ["101", "202"]


def test_parse_csv_with_course_id_header(tmp_path):
    p = _write(tmp_path, "course_id,name\n101,Math\n202,Bio\n")
    assert parse_course_ids(p) == ["101", "202"]


def test_parse_csv_without_header_first_column(tmp_path):
    p = _write(tmp_path, "101,extra\n202,more\n")
    assert parse_course_ids(p) == ["101", "202"]


def test_parse_empty_file_returns_empty(tmp_path):
    p = _write(tmp_path, "")
    assert parse_course_ids(p) == []


# ---------------------------------------------------------------------------
# Duplicate detection
# ---------------------------------------------------------------------------


def test_dedupes_one_per_line_and_warns(tmp_path, caplog):
    p = _write(tmp_path, "101\n202\n101\n303\n202\n101\n")
    with caplog.at_level(logging.WARNING):
        ids = parse_course_ids(p)
    assert ids == ["101", "202", "303"]
    assert any("duplicate course id" in rec.message for rec in caplog.records)
    msg = next(rec.message for rec in caplog.records if "duplicate course id" in rec.message)
    assert "101" in msg and "x3" in msg
    assert "202" in msg and "x2" in msg
    assert "3 unique" in msg


def test_dedupes_csv_with_header(tmp_path, caplog):
    p = _write(tmp_path, "course_id,name\n101,A\n202,B\n101,A-again\n")
    with caplog.at_level(logging.WARNING):
        ids = parse_course_ids(p)
    assert ids == ["101", "202"]
    assert any("duplicate course id" in rec.message for rec in caplog.records)


def test_dedupes_csv_without_header(tmp_path, caplog):
    p = _write(tmp_path, "101,x\n202,y\n101,z\n")
    with caplog.at_level(logging.WARNING):
        ids = parse_course_ids(p)
    assert ids == ["101", "202"]
    assert any("duplicate course id" in rec.message for rec in caplog.records)


def test_no_warning_when_no_duplicates(tmp_path, caplog):
    p = _write(tmp_path, "101\n202\n303\n")
    with caplog.at_level(logging.WARNING):
        parse_course_ids(p)
    assert not any("duplicate course id" in rec.message for rec in caplog.records)


def test_dedupe_preserves_first_occurrence_order(tmp_path):
    p = _write(tmp_path, "303\n101\n202\n101\n303\n")
    assert parse_course_ids(p) == ["303", "101", "202"]


def test_warning_truncates_after_five_duplicates(tmp_path, caplog):
    body = "\n".join(["101", "202", "303", "404", "505", "606", "707"] * 2) + "\n"
    p = _write(tmp_path, body)
    with caplog.at_level(logging.WARNING):
        parse_course_ids(p)
    msg = next(rec.message for rec in caplog.records if "duplicate course id" in rec.message)
    assert "and 2 more" in msg
