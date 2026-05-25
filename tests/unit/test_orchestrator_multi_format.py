"""Tests for multi-format dispatch in `emit_from_bundle`.

The bundle is passed in pre-fetched, and each requested format is emitted
independently. Per-format failures must not abort other formats; partial
success surfaces as status=PARTIAL.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from canvas_export import orchestrator
from canvas_export.cli import _normalize_formats
from canvas_export.orchestrator import emit_from_bundle


def test_normalize_formats_single():
    assert _normalize_formats(("html",)) == ["html"]


def test_normalize_formats_repeated_flag():
    assert _normalize_formats(("html", "mbz")) == ["html", "mbz"]


def test_normalize_formats_comma_separated():
    assert _normalize_formats(("html,mbz",)) == ["html", "mbz"]


def test_normalize_formats_mixed():
    assert _normalize_formats(("html,mbz", "wxr")) == ["html", "mbz", "wxr"]


def test_normalize_formats_dedupes():
    assert _normalize_formats(("html", "html", "html,mbz")) == ["html", "mbz"]


def test_normalize_formats_case_insensitive():
    assert _normalize_formats(("HTML", "MBZ")) == ["html", "mbz"]


def test_normalize_formats_rejects_unknown():
    import click

    with pytest.raises(click.BadParameter):
        _normalize_formats(("html,nope",))


def test_normalize_formats_accepts_fileszip():
    assert _normalize_formats(("html,fileszip",)) == ["html", "fileszip"]


def test_emit_from_bundle_drops_fileszip_silently(tmp_path: Path, fixture_bundle):
    """fileszip without an imscc available is silently dropped — there's
    nothing to pack — and emit proceeds with the other formats."""
    result = emit_from_bundle(
        fixture_bundle,
        "101",
        tmp_path,
        export_formats=["html", "fileszip"],
    )

    assert result.status == "OK"
    # html emitted; fileszip absent from results because no imscc was available.
    assert result.format_results == {"html": "OK"}
    assert (tmp_path / "101-html.zip").exists()


def test_emit_from_bundle_skip_when_only_fileszip_requested(tmp_path: Path, fixture_bundle):
    """Asking only for fileszip with no imscc available is a no-op SKIP_EXISTS."""
    result = emit_from_bundle(
        fixture_bundle,
        "101",
        tmp_path,
        export_formats=["fileszip"],
    )

    assert result.status == "SKIP_EXISTS"


def test_emit_from_bundle_emits_html_and_mbz(tmp_path: Path, fixture_bundle, monkeypatch):
    result = emit_from_bundle(
        fixture_bundle,
        "101",
        tmp_path,
        export_formats=["html", "mbz"],
    )

    assert result.status == "OK"
    assert result.format_results == {"html": "OK", "mbz": "OK"}
    assert (tmp_path / "101-html.zip").exists()
    assert (tmp_path / "101.mbz").exists()


def test_emit_from_bundle_partial_when_one_format_fails(
    tmp_path: Path, fixture_bundle, monkeypatch
):
    def _explode(*_args, **_kwargs):
        raise RuntimeError("mbz boom")

    monkeypatch.setattr(orchestrator, "build_moodle_backup", _explode)

    result = emit_from_bundle(
        fixture_bundle,
        "101",
        tmp_path,
        export_formats=["html", "mbz"],
    )

    assert result.status == "PARTIAL"
    assert result.format_results == {"html": "OK", "mbz": "FAILED"}
    assert "mbz" in (result.error or "")
    assert "boom" in (result.error or "")
    assert (tmp_path / "101-html.zip").exists()
    assert not (tmp_path / "101.mbz").exists() or (tmp_path / "101.mbz").stat().st_size == 0


def test_emit_from_bundle_failed_when_all_formats_fail(tmp_path: Path, fixture_bundle, monkeypatch):
    def _explode(*_args, **_kwargs):
        raise RuntimeError("nope")

    monkeypatch.setattr(orchestrator, "build_html_site", _explode)
    monkeypatch.setattr(orchestrator, "build_moodle_backup", _explode)

    result = emit_from_bundle(
        fixture_bundle,
        "101",
        tmp_path,
        export_formats=["html", "mbz"],
    )

    assert result.status == "FAILED"
    assert result.format_results == {"html": "FAILED", "mbz": "FAILED"}


def test_emit_from_bundle_partial_folder_triggers_full_rebuild(
    tmp_path: Path, fixture_bundle, monkeypatch
):
    """A folder missing any expected artefact must re-emit every format.

    With per-course tmp-dir + atomic-rename publishing, incremental
    per-format skip is gone — the only granularity is "folder complete
    vs. not". A leftover ``-html.zip`` from a partial prior run is
    overwritten on the next attempt.
    """
    (tmp_path / "101-html.zip").write_bytes(b"existing")

    result = emit_from_bundle(
        fixture_bundle,
        "101",
        tmp_path,
        export_formats=["html", "mbz"],
    )

    assert result.status == "OK"
    assert result.format_results == {"html": "OK", "mbz": "OK"}
    # html.zip was rebuilt (different bytes than the stale prior version).
    assert (tmp_path / "101-html.zip").read_bytes() != b"existing"
    assert (tmp_path / "101.mbz").exists()


def test_emit_from_bundle_skip_exists_when_all_targets_present(
    tmp_path: Path, fixture_bundle, monkeypatch
):
    """If every requested target already exists, skip the emit entirely."""
    (tmp_path / "101-html.zip").write_bytes(b"a")
    (tmp_path / "101.mbz").write_bytes(b"b")

    result = emit_from_bundle(
        fixture_bundle,
        "101",
        tmp_path,
        export_formats=["html", "mbz"],
    )

    assert result.status == "SKIP_EXISTS"
    assert result.format_results == {"html": "SKIP_EXISTS", "mbz": "SKIP_EXISTS"}


def test_emit_from_bundle_regen_output_overrides_skip(tmp_path: Path, fixture_bundle, monkeypatch):
    (tmp_path / "101-html.zip").write_bytes(b"old")

    result = emit_from_bundle(
        fixture_bundle,
        "101",
        tmp_path,
        export_formats=["html"],
        regen_output=True,
    )

    assert result.status == "OK"
    assert result.format_results == {"html": "OK"}
    assert (tmp_path / "101-html.zip").read_bytes() != b"old"


def test_emit_from_bundle_requires_export_formats(tmp_path: Path, fixture_bundle, monkeypatch):
    with pytest.raises(ValueError):
        emit_from_bundle(
            fixture_bundle,
            "101",
            tmp_path,
            export_formats=[],
        )


def test_emit_from_bundle_surfaces_quiz_downgrades_in_counts(
    tmp_path: Path, fixture_bundle, monkeypatch
):
    """Silent question downgrades during .mbz emit should land in counts.

    Operators reading the audit-log shouldn't have to grep stderr to see that
    a course had unsupported question types — the count appears alongside the
    usual pages/assignments/quizzes tallies.
    """
    import dataclasses
    import json

    # Inject a calculated_question (downgrades to description in the Moodle
    # emitter) into the fixture quiz so the diagnostic fires.
    extra_q = {
        "id": 9999,
        "quiz_id": fixture_bundle.quizzes[0]["id"],
        "quiz_group_id": None,
        "position": 99,
        "question_data": json.dumps(
            {
                "question_type": "calculated_question",
                "question_text": "<p>compute x</p>",
                "points_possible": 1.0,
                "answers": [],
            }
        ),
    }
    bundle = dataclasses.replace(
        fixture_bundle,
        quiz_questions=[*fixture_bundle.quiz_questions, extra_q],
    )

    result = emit_from_bundle(
        bundle,
        "101",
        tmp_path,
        export_formats=["mbz"],
    )

    assert result.status == "OK"
    # Bare calculated_question (no formulas/variables/variants) downgrades
    # to description and surfaces ``quiz_downgrade_calculated_no_variants``.
    assert result.counts.get("quiz_downgrade_calculated_no_variants", 0) >= 1


def test_emit_from_bundle_wxr_emits_zip_with_xml_inside(
    tmp_path: Path, fixture_bundle, monkeypatch
):
    """WXR ships zipped: target is `<id>.xml.zip`, single entry is `<id>.xml`."""
    import zipfile

    result = emit_from_bundle(
        fixture_bundle,
        "101",
        tmp_path,
        export_formats=["wxr"],
    )

    target = tmp_path / "101.xml.zip"
    assert result.status == "OK"
    assert result.format_results == {"wxr": "OK"}
    assert target.exists()
    with zipfile.ZipFile(target) as zf:
        assert zf.namelist() == ["101.xml"]
        xml = zf.read("101.xml").decode("utf-8")
        assert xml.startswith("<?xml")
        assert "<channel>" in xml


def test_emit_from_bundle_wxr_skips_when_target_exists(tmp_path: Path, fixture_bundle, monkeypatch):
    (tmp_path / "101.xml.zip").write_bytes(b"existing-bytes")

    result = emit_from_bundle(
        fixture_bundle,
        "101",
        tmp_path,
        export_formats=["wxr"],
    )

    assert result.status == "SKIP_EXISTS"
    assert result.format_results == {"wxr": "SKIP_EXISTS"}
    assert (tmp_path / "101.xml.zip").read_bytes() == b"existing-bytes"


def test_emit_from_bundle_wxr_regen_output_overrides_skip(
    tmp_path: Path, fixture_bundle, monkeypatch
):
    (tmp_path / "101.xml.zip").write_bytes(b"stale")

    result = emit_from_bundle(
        fixture_bundle,
        "101",
        tmp_path,
        export_formats=["wxr"],
        regen_output=True,
    )

    assert result.status == "OK"
    assert result.format_results == {"wxr": "OK"}
    assert (tmp_path / "101.xml.zip").read_bytes() != b"stale"


def test_emit_from_bundle_html_and_wxr_partial_folder_rebuilds(
    tmp_path: Path, fixture_bundle, monkeypatch
):
    """Partial folder (html present, wxr missing) re-emits both formats."""
    (tmp_path / "101-html.zip").write_bytes(b"existing-html")

    result = emit_from_bundle(
        fixture_bundle,
        "101",
        tmp_path,
        export_formats=["html", "wxr"],
    )

    assert result.status == "OK"
    assert result.format_results == {"html": "OK", "wxr": "OK"}
    assert (tmp_path / "101-html.zip").read_bytes() != b"existing-html"
    assert (tmp_path / "101.xml.zip").exists()
