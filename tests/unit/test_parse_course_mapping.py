"""Tests for parse_course_mapping — the --course-mapping CSV reader used by
``canvas-exporter submissions``."""

from __future__ import annotations

from pathlib import Path

import click
import pytest

from canvas_export.cli._common import parse_course_mapping


def _write(tmp_path: Path, body: str) -> Path:
    p = tmp_path / "mapping.csv"
    p.write_text(body, encoding="utf-8")
    return p


def test_parses_basic_mapping(tmp_path):
    p = _write(tmp_path, "id,course_identifier\n101,CPSC-110-101\n202,LFS-303-002\n")
    assert parse_course_mapping(p) == [(101, "CPSC-110-101"), (202, "LFS-303-002")]


def test_strips_utf8_bom(tmp_path):
    p = _write(tmp_path, "﻿id,course_identifier\n101,A\n")
    assert parse_course_mapping(p) == [(101, "A")]


def test_blank_identifier_is_kept_with_warning(tmp_path, caplog):
    p = _write(tmp_path, "id,course_identifier\n101,\n202,B\n")
    with caplog.at_level("WARNING"):
        out = parse_course_mapping(p)
    assert out == [(101, ""), (202, "B")]
    assert any("blank course_identifier" in r.message for r in caplog.records)


def test_skips_non_integer_id(tmp_path, caplog):
    p = _write(tmp_path, "id,course_identifier\nabc,A\n202,B\n")
    with caplog.at_level("WARNING"):
        out = parse_course_mapping(p)
    assert out == [(202, "B")]
    assert any("non-integer id" in r.message for r in caplog.records)


def test_skips_blank_id(tmp_path):
    p = _write(tmp_path, "id,course_identifier\n,A\n202,B\n")
    assert parse_course_mapping(p) == [(202, "B")]


def test_missing_required_column_raises(tmp_path):
    p = _write(tmp_path, "course_id,name\n101,Math\n")
    with pytest.raises(click.BadParameter, match="must have 'id' and 'course_identifier'"):
        parse_course_mapping(p)


def test_missing_file_raises(tmp_path):
    p = tmp_path / "does-not-exist.csv"
    with pytest.raises(click.BadParameter, match="not found"):
        parse_course_mapping(p)


def test_preserves_file_order(tmp_path):
    p = _write(tmp_path, "id,course_identifier\n303,C\n101,A\n202,B\n")
    assert parse_course_mapping(p) == [(303, "C"), (101, "A"), (202, "B")]
