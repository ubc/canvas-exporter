"""Tests for the bundle/io module: encode/decode round-trips, atomic writes,
schema-version handling, and emitter equivalence after a round trip.
"""

from __future__ import annotations

import gzip
import json
from copy import deepcopy
from datetime import UTC, date, datetime, time
from decimal import Decimal
from pathlib import Path
from uuid import UUID

import pytest

from canvas_export.bundle.io import (
    BUNDLE_VERSION,
    BundleCorrupt,
    BundleStale,
    BundleVersionMismatch,
    _decode,
    _encode,
    bundle_path,
    bundle_version_of,
    fetch_course_bundle,
    read_bundle,
    write_bundle,
)
from canvas_export.course_bundle import CourseBundle, CourseNotFound
from canvas_export.emitters.wxr import build_wxr

# ---------------------------------------------------------------------------
# Encoder primitives
# ---------------------------------------------------------------------------


def test_encode_passthrough_for_native_types():
    assert _encode(None) is None
    assert _encode(True) is True
    assert _encode(42) == 42
    assert _encode(3.14) == 3.14
    assert _encode("hello") == "hello"


def test_encode_decode_roundtrip_aware_datetime():
    dt = datetime(2026, 1, 15, 8, 30, tzinfo=UTC)
    encoded = _encode(dt)
    assert encoded == {"__t__": "dt", "v": "2026-01-15T08:30:00+00:00"}
    decoded = _decode(encoded)
    assert decoded == dt
    assert decoded.tzinfo is not None


def test_encode_decode_roundtrip_naive_datetime():
    dt = datetime(2026, 1, 15, 8, 30)
    decoded = _decode(_encode(dt))
    assert decoded == dt
    assert decoded.tzinfo is None


def test_encode_decode_roundtrip_date_and_time():
    d = date(2026, 1, 15)
    t = time(23, 59, 0)
    assert _decode(_encode(d)) == d
    assert _decode(_encode(t)) == t


def test_encode_decode_roundtrip_decimal():
    val = Decimal("10.50")
    encoded = _encode(val)
    assert encoded == {"__t__": "dec", "v": "10.50"}
    decoded = _decode(encoded)
    assert decoded == val
    assert isinstance(decoded, Decimal)


def test_encode_decode_roundtrip_bytes():
    val = b"\x00\x01\x02 hello"
    decoded = _decode(_encode(val))
    assert decoded == val


def test_encode_decode_roundtrip_uuid():
    val = UUID("12345678-1234-5678-1234-567812345678")
    decoded = _decode(_encode(val))
    assert decoded == val


def test_encode_walks_nested_containers():
    payload = {
        "id": 1,
        "history": [
            {"at": datetime(2026, 1, 1, tzinfo=UTC), "score": Decimal("1.5")},
            {"at": datetime(2026, 1, 2, tzinfo=UTC), "score": Decimal("2.5")},
        ],
        "tags": ("alpha", "beta"),
    }
    encoded = _encode(payload)
    decoded = _decode(encoded)
    # Tuple was coerced to list (no round-trip preservation of tuple), which
    # matches the documented behavior.
    assert decoded["id"] == 1
    assert decoded["history"][0]["at"] == datetime(2026, 1, 1, tzinfo=UTC)
    assert decoded["history"][1]["score"] == Decimal("2.5")
    assert decoded["tags"] == ["alpha", "beta"]


def test_encode_rejects_unsupported_type():
    class Custom:
        pass

    with pytest.raises(TypeError):
        _encode({"x": Custom()})


def test_decode_unknown_tag_passthrough():
    payload = {"__t__": "future_thing", "v": "abc"}
    assert _decode(payload) == payload


def test_decode_ignores_lookalike_dict_with_extra_keys():
    payload = {"__t__": "dt", "v": "2026-01-01T00:00:00+00:00", "extra": "x"}
    decoded = _decode(payload)
    assert decoded == payload  # extra key disqualifies it from being a tag dict


# ---------------------------------------------------------------------------
# write_bundle / read_bundle
# ---------------------------------------------------------------------------


def test_write_then_read_returns_equal_bundle(tmp_path: Path):
    bundle = CourseBundle(
        course={
            "id": 12345,
            "name": "Hello",
            "created_at": datetime(2026, 1, 15, 8, 30, tzinfo=UTC),
            "pts": Decimal("10.50"),
            "json_blob": '{"foo": "bar"}',
        }
    )
    write_bundle(tmp_path, "12345", bundle, source="postgres", schema="canvas")
    out = read_bundle(tmp_path, "12345")
    assert out == bundle
    # JSON-string blob field stays a string (no re-parsing).
    assert out.course["json_blob"] == '{"foo": "bar"}'
    assert isinstance(out.course["json_blob"], str)


def test_fixture_bundle_roundtrip(tmp_path: Path, fixture_bundle: CourseBundle):
    # The fixture has datetime-flavored ISO strings (already strings), JSON-blob
    # fields, ints, floats, bools, None — but it doesn't actually contain any
    # raw datetime/Decimal objects. We add some so we exercise the type path.
    bundle = deepcopy(fixture_bundle)
    bundle.course["fetched_at"] = datetime(2026, 5, 9, tzinfo=UTC)
    bundle.assignments[0]["points_possible"] = Decimal("10.50")

    write_bundle(tmp_path, "101", bundle, source="postgres", schema="canvas")
    out = read_bundle(tmp_path, "101")
    assert out == bundle


def test_emitter_byte_equivalence_after_roundtrip(tmp_path: Path, fixture_bundle: CourseBundle):
    """Running an emitter against a round-tripped bundle must produce
    byte-identical output. This is the load-bearing assertion that emitters
    cannot tell the difference between a freshly fetched bundle and one
    loaded from disk."""
    before = build_wxr(fixture_bundle)
    write_bundle(tmp_path, "101", fixture_bundle, source="postgres", schema="canvas")
    rehydrated = read_bundle(tmp_path, "101")
    after = build_wxr(rehydrated)
    assert before == after


def test_write_creates_output_directory(tmp_path: Path):
    nested = tmp_path / "nested" / "deeper"
    bundle = CourseBundle(course={"id": 1})
    write_bundle(nested, "1", bundle, source="postgres", schema="canvas")
    assert (nested / "1.json.gz").exists()


def test_write_is_atomic(tmp_path: Path, monkeypatch):
    """If serialisation fails mid-write, no final file is left at the target."""
    target = bundle_path(tmp_path, "1")
    bundle = CourseBundle(course={"id": 1})

    # Corrupt the encoder at write time by injecting a non-serialisable value.
    class Bad:
        pass

    bundle.course["bad"] = Bad()

    with pytest.raises(TypeError):
        write_bundle(tmp_path, "1", bundle, source="postgres", schema="canvas")

    assert not target.exists()
    # The .tmp file should also be cleaned up.
    assert not target.with_name(target.name + ".tmp").exists()


def test_read_missing_file_raises_course_not_found(tmp_path: Path):
    with pytest.raises(CourseNotFound):
        read_bundle(tmp_path, "no-such")


def test_read_corrupt_gzip_raises(tmp_path: Path):
    target = bundle_path(tmp_path, "1")
    target.write_bytes(b"not actually gzip")
    with pytest.raises(BundleCorrupt):
        read_bundle(tmp_path, "1")


def test_read_truncated_gzip_raises(tmp_path: Path):
    # Write a real gzip then truncate it
    write_bundle(tmp_path, "1", CourseBundle(course={"id": 1}), source="postgres", schema="canvas")
    target = bundle_path(tmp_path, "1")
    data = target.read_bytes()
    target.write_bytes(data[: len(data) // 2])
    with pytest.raises(BundleCorrupt):
        read_bundle(tmp_path, "1")


def test_read_invalid_json_raises(tmp_path: Path):
    target = bundle_path(tmp_path, "1")
    with gzip.open(target, "wt", encoding="utf-8") as fh:
        fh.write("not json")
    with pytest.raises(BundleCorrupt):
        read_bundle(tmp_path, "1")


def test_read_missing_bundle_version_raises(tmp_path: Path):
    target = bundle_path(tmp_path, "1")
    with gzip.open(target, "wt", encoding="utf-8") as fh:
        json.dump({"course_id": "1", "bundle": {"course": {}}}, fh)
    with pytest.raises(BundleCorrupt):
        read_bundle(tmp_path, "1")


def test_read_future_bundle_version_raises(tmp_path: Path):
    target = bundle_path(tmp_path, "1")
    with gzip.open(target, "wt", encoding="utf-8") as fh:
        json.dump(
            {
                "bundle_version": BUNDLE_VERSION + 1,
                "course_id": "1",
                "bundle": {"course": {}},
            },
            fh,
        )
    with pytest.raises(BundleVersionMismatch):
        read_bundle(tmp_path, "1")


def test_read_older_bundle_version_raises_stale(tmp_path: Path):
    """A bundle file from before the current BUNDLE_VERSION must not be
    silently loaded — callers need to know to refresh."""
    target = bundle_path(tmp_path, "1")
    with gzip.open(target, "wt", encoding="utf-8") as fh:
        json.dump(
            {
                "bundle_version": BUNDLE_VERSION - 1 if BUNDLE_VERSION > 0 else 0,
                "course_id": "1",
                "bundle": {"course": {}},
            },
            fh,
        )
    # Only meaningful when there is an older version to mark stale.
    if BUNDLE_VERSION > 0:
        with pytest.raises(BundleStale, match="predates current"):
            read_bundle(tmp_path, "1")


def test_bundle_version_of_returns_version(tmp_path: Path):
    target = bundle_path(tmp_path, "1")
    with gzip.open(target, "wt", encoding="utf-8") as fh:
        json.dump(
            {
                "bundle_version": BUNDLE_VERSION,
                "course_id": "1",
                "bundle": {"course": {}},
            },
            fh,
        )
    assert bundle_version_of(tmp_path, "1") == BUNDLE_VERSION


def test_bundle_version_of_returns_none_for_missing(tmp_path: Path):
    assert bundle_version_of(tmp_path, "nope") is None


def test_bundle_version_of_returns_none_for_corrupt(tmp_path: Path):
    target = bundle_path(tmp_path, "1")
    target.write_bytes(b"not a gzip file")
    assert bundle_version_of(tmp_path, "1") is None


def test_bundle_version_of_returns_none_for_missing_version_key(tmp_path: Path):
    target = bundle_path(tmp_path, "1")
    with gzip.open(target, "wt", encoding="utf-8") as fh:
        json.dump({"course_id": "1"}, fh)
    assert bundle_version_of(tmp_path, "1") is None


def test_read_course_id_mismatch_raises(tmp_path: Path):
    target = bundle_path(tmp_path, "1")
    with gzip.open(target, "wt", encoding="utf-8") as fh:
        json.dump(
            {
                "bundle_version": BUNDLE_VERSION,
                "course_id": "999",
                "bundle": {"course": {}},
            },
            fh,
        )
    with pytest.raises(BundleCorrupt, match="course_id mismatch"):
        read_bundle(tmp_path, "1")


def test_read_missing_bundle_key_raises(tmp_path: Path):
    target = bundle_path(tmp_path, "1")
    with gzip.open(target, "wt", encoding="utf-8") as fh:
        json.dump({"bundle_version": BUNDLE_VERSION, "course_id": "1"}, fh)
    with pytest.raises(BundleCorrupt):
        read_bundle(tmp_path, "1")


def test_read_older_bundle_with_missing_new_fields_uses_defaults(tmp_path: Path):
    """A v1 bundle written before the new fields existed should still load,
    with the new fields populated from CourseBundle defaults."""
    target = bundle_path(tmp_path, "1")
    minimal_payload = {
        "bundle_version": BUNDLE_VERSION,
        "course_id": "1",
        "bundle": {
            "course": {"id": 1},
            "pages": [],
            "assignments": [],
        },
    }
    with gzip.open(target, "wt", encoding="utf-8") as fh:
        json.dump(minimal_payload, fh)
    out = read_bundle(tmp_path, "1")
    assert out.course == {"id": 1}
    assert out.pages == []
    # New fields should default
    assert out.assignment_overrides == []
    assert out.external_tools == []
    assert out.enrollment_term is None


def test_read_unknown_bundle_field_is_ignored(tmp_path: Path):
    """A future bundle with an extra CourseBundle key we don't know about
    must not crash this loader."""
    target = bundle_path(tmp_path, "1")
    with gzip.open(target, "wt", encoding="utf-8") as fh:
        json.dump(
            {
                "bundle_version": BUNDLE_VERSION,
                "course_id": "1",
                "bundle": {"course": {"id": 1}, "future_thing": [1, 2, 3]},
            },
            fh,
        )
    out = read_bundle(tmp_path, "1")
    assert out.course == {"id": 1}


# ---------------------------------------------------------------------------
# fetch_course_bundle adapter
# ---------------------------------------------------------------------------


def test_fetch_course_bundle_adapter_loads_from_disk(tmp_path: Path):
    bundle = CourseBundle(course={"id": 1, "name": "x"})
    write_bundle(tmp_path, "1", bundle, source="postgres", schema="canvas")
    # Adapter signature: (conn, db, course_id) where conn is ignored and db
    # is the bundle directory path.
    out = fetch_course_bundle(None, str(tmp_path), "1")
    assert out == bundle


def test_fetch_course_bundle_adapter_raises_course_not_found(tmp_path: Path):
    with pytest.raises(CourseNotFound):
        fetch_course_bundle(None, str(tmp_path), "no-such-course")


def test_roundtrip_with_new_kitchen_sink_fields(tmp_path: Path):
    """A bundle populated with the tier-1 kitchen-sink entities round-trips
    with type fidelity (datetime, Decimal, JSON-blob string) preserved."""
    bundle = CourseBundle(
        course={"id": 101, "name": "Test"},
        assignment_overrides=[
            {
                "id": 1,
                "assignment_id": 10,
                "set_type": "CourseSection",
                "set_id": 99,
                "due_at": datetime(2026, 3, 1, tzinfo=UTC),
            }
        ],
        external_tools=[{"id": 7, "name": "Library Tool", "url": "https://lti.example/launch"}],
        course_sections=[{"id": 99, "name": "Section A"}],
        enrollment_term={
            "id": 50,
            "name": "Fall 2026",
            "start_at": datetime(2026, 9, 1, tzinfo=UTC),
        },
        grading_standards=[{"id": 1, "title": "Custom", "data": '[["A", 0.9], ["B", 0.8]]'}],
        outcome_links=[{"id": 1, "content_id": 100, "content_type": "LearningOutcome"}],
        learning_outcomes=[
            {"id": 100, "title": "Critical Thinking", "mastery_points": Decimal("3.0")}
        ],
        learning_outcome_groups=[{"id": 200, "title": "Top"}],
    )
    write_bundle(tmp_path, "101", bundle, source="postgres", schema="canvas")
    out = read_bundle(tmp_path, "101")
    assert out == bundle
    assert isinstance(out.assignment_overrides[0]["due_at"], datetime)
    assert isinstance(out.learning_outcomes[0]["mastery_points"], Decimal)
    assert out.enrollment_term is not None
    assert out.enrollment_term["name"] == "Fall 2026"
