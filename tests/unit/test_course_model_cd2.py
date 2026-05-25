"""Canvas Data 2-shape inputs for model.course parsers.

CD2 differs from the v1 Canvas API in two places that bite us silently:

* ``discussion_topics`` has no ``is_announcement`` column — it uses
  ``type='Announcement'`` instead.
* ``assignments.submission_types`` is a Postgres enum array; psycopg can't
  decode the user-defined type and falls back to the literal string repr
  ``'{online_quiz}'``.

These tests pin the model layer's handling of both shapes so we don't
silently regress the announcement routing or the shadow-assignment filter.
"""

from __future__ import annotations

from canvas_export.model.course import Discussion, _parse_submission_types


def test_discussion_is_announcement_via_cd2_type_field():
    d = Discussion({"id": 1, "title": "Welcome", "type": "Announcement"})
    assert d.is_announcement is True


def test_discussion_is_announcement_via_v1_boolean_field():
    d = Discussion({"id": 1, "title": "Welcome", "is_announcement": True})
    assert d.is_announcement is True


def test_discussion_not_announcement_when_type_is_normal():
    d = Discussion({"id": 1, "title": "Q3 Discussion", "type": None})
    assert d.is_announcement is False


def test_discussion_announcement_type_case_insensitive():
    # Postgres enum stores "Announcement"; defensive on casing.
    for variant in ("Announcement", "ANNOUNCEMENT", "announcement"):
        d = Discussion({"id": 1, "title": "x", "type": variant})
        assert d.is_announcement is True, variant


def test_submission_types_postgres_array_literal_single():
    # CD2 returns submission_types as a string like '{online_quiz}'.
    assert _parse_submission_types("{online_quiz}") == ["online_quiz"]


def test_submission_types_postgres_array_literal_multi():
    assert _parse_submission_types("{online_text_entry,online_upload}") == [
        "online_text_entry",
        "online_upload",
    ]


def test_submission_types_postgres_array_literal_quoted_elements():
    # Postgres array syntax double-quotes elements that contain special chars.
    assert _parse_submission_types('{"online_text_entry","online_upload"}') == [
        "online_text_entry",
        "online_upload",
    ]


def test_submission_types_legacy_comma_string_still_works():
    assert _parse_submission_types("online_text_entry,online_upload") == [
        "online_text_entry",
        "online_upload",
    ]


def test_submission_types_json_array_still_works():
    assert _parse_submission_types('["online_quiz"]') == ["online_quiz"]


def test_submission_types_python_list_passthrough():
    assert _parse_submission_types(["online_quiz"]) == ["online_quiz"]


def test_submission_types_empty_inputs():
    assert _parse_submission_types(None) == []
    assert _parse_submission_types("") == []
    assert _parse_submission_types("{}") == []
