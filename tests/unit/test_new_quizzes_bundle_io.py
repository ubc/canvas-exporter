"""Tests for the New Quizzes sidecar IO (bundle/new_quizzes_io.py).

The sidecar is a separate gzipped JSON file from the CourseBundle, but it
reuses the same encode/decode sentinel pipeline so non-JSON-native
scalars (datetime, Decimal) round-trip losslessly. Determinism — repeat
fetches producing byte-identical files — is a project invariant the
emitters depend on.
"""

from __future__ import annotations

import gzip
import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from canvas_export.bundle.io import BUNDLE_VERSION, BundleCorrupt, BundleVersionMismatch
from canvas_export.bundle.new_quizzes_io import (
    SOURCE_TAG,
    read_new_quizzes_sidecar,
    sidecar_path,
    write_new_quizzes_sidecar,
)
from canvas_export.model.new_quiz import NewQuizPayload


def _sample_payload() -> NewQuizPayload:
    return NewQuizPayload(
        quizzes=[
            {
                "id": 200,
                "assignment_id": 7000,
                "title": "Midterm",
                "instructions": "<p>Show work.</p>",
                "points_possible": 25.0,
                "due_at": datetime(2026, 3, 1, 12, 0, tzinfo=UTC),
            },
        ],
        items=[
            {
                "id": 9001,
                "quiz_id": 7000,
                "position": 1,
                "points_possible": Decimal("1.5"),
                "entry_type": "Item",
                "entry": {
                    "interaction_type": "choice",
                    "interaction_data": {
                        "choices": [
                            {"id": "a", "item_body": "<p>One</p>"},
                            {"id": "b", "item_body": "<p>Two</p>"},
                        ]
                    },
                    "scoring_data": {"value": "a"},
                    "properties": {"shuffle_rules": {"choices": {"shuffled": True}}},
                    "stem": "<p>Pick one</p>",
                },
            },
            {
                "id": 9002,
                "quiz_id": 7000,
                "position": 2,
                "points_possible": 1.0,
                "entry_type": "Item",
                "entry": {
                    "interaction_type": "true-false",
                    "scoring_data": {"value": True},
                    "stem": "<p>True or false</p>",
                },
            },
        ],
        item_banks=[
            {
                "id": 50,
                "title": "Q4 Bank",
                "context_type": "Account",
                "context_id": 1,
            }
        ],
        item_bank_items=[
            {
                "id": 60,
                "item_bank_id": 50,
                "position": 1,
                "points_possible": 2.0,
                "entry_type": "Item",
                "entry": {"interaction_type": "essay", "stem": "<p>Explain.</p>"},
            }
        ],
    )


# ---------------------------------------------------------------------------
# Round-trip
# ---------------------------------------------------------------------------


def test_write_then_read_returns_equal_payload(tmp_path: Path) -> None:
    payload = _sample_payload()
    write_new_quizzes_sidecar(tmp_path, "1234", payload)
    out = read_new_quizzes_sidecar(tmp_path, "1234")
    assert out is not None
    # The sample contains a Decimal and a tz-aware datetime; both must
    # survive the encode/decode pipeline.
    assert out.quizzes[0]["due_at"] == datetime(2026, 3, 1, 12, 0, tzinfo=UTC)
    assert out.items[0]["points_possible"] == Decimal("1.5")
    assert out == payload


def test_read_missing_sidecar_returns_none(tmp_path: Path) -> None:
    assert read_new_quizzes_sidecar(tmp_path, "no-such") is None


def test_payload_is_sorted_on_disk(tmp_path: Path) -> None:
    # Provide rows in shuffled order; the writer is expected to sort them
    # deterministically before serialising.
    payload = NewQuizPayload(
        quizzes=[
            {"id": 2, "assignment_id": 200},
            {"id": 1, "assignment_id": 100},
        ],
        items=[
            {"id": 11, "quiz_id": 200, "position": 2},
            {"id": 10, "quiz_id": 200, "position": 1},
            {"id": 9, "quiz_id": 100, "position": 1},
        ],
        item_banks=[
            {"id": 7},
            {"id": 5},
        ],
        item_bank_items=[
            {"id": 22, "item_bank_id": 7, "position": 2},
            {"id": 21, "item_bank_id": 7, "position": 1},
            {"id": 20, "item_bank_id": 5, "position": 1},
        ],
    )
    target = write_new_quizzes_sidecar(tmp_path, "42", payload)

    with gzip.open(target, "rt", encoding="utf-8") as fh:
        wrapper = json.load(fh)
    nq = wrapper["new_quizzes_v1"]

    assert [q["assignment_id"] for q in nq["quizzes"]] == [100, 200]
    assert [(i["quiz_id"], i["position"]) for i in nq["items"]] == [
        (100, 1),
        (200, 1),
        (200, 2),
    ]
    assert [b["id"] for b in nq["item_banks"]] == [5, 7]
    assert [(i["item_bank_id"], i["position"]) for i in nq["item_bank_items"]] == [
        (5, 1),
        (7, 1),
        (7, 2),
    ]


def test_repeat_write_is_byte_identical(tmp_path: Path) -> None:
    """Determinism is load-bearing for the project — two writes of the
    same payload at the same wall-clock time must produce byte-identical
    files. We pin ``fetched_at`` to factor out the timestamp."""
    payload = _sample_payload()
    pinned = datetime(2026, 5, 10, 12, 0, tzinfo=UTC)
    target_a = write_new_quizzes_sidecar(tmp_path / "a", "1", payload, fetched_at=pinned)
    target_b = write_new_quizzes_sidecar(tmp_path / "b", "1", payload, fetched_at=pinned)
    assert target_a.read_bytes() == target_b.read_bytes()


def test_wrapper_shape_matches_spec(tmp_path: Path) -> None:
    pinned = datetime(2026, 5, 10, 12, 0, tzinfo=UTC)
    target = write_new_quizzes_sidecar(
        tmp_path, "1", NewQuizPayload(), fetched_at=pinned
    )
    with gzip.open(target, "rt", encoding="utf-8") as fh:
        wrapper = json.load(fh)
    assert wrapper["bundle_version"] == BUNDLE_VERSION
    assert wrapper["course_id"] == "1"
    assert wrapper["source"] == SOURCE_TAG
    assert wrapper["fetched_at"] == "2026-05-10T12:00:00+00:00"
    assert wrapper["new_quizzes_v1"] == {
        "quizzes": [],
        "items": [],
        "item_banks": [],
        "item_bank_items": [],
    }


# ---------------------------------------------------------------------------
# Error handling
# ---------------------------------------------------------------------------


def test_read_future_bundle_version_raises(tmp_path: Path) -> None:
    target = sidecar_path(tmp_path, "1")
    with gzip.open(target, "wt", encoding="utf-8") as fh:
        json.dump(
            {
                "bundle_version": BUNDLE_VERSION + 1,
                "course_id": "1",
                "source": SOURCE_TAG,
                "new_quizzes_v1": {
                    "quizzes": [],
                    "items": [],
                    "item_banks": [],
                    "item_bank_items": [],
                },
            },
            fh,
        )
    with pytest.raises(BundleVersionMismatch):
        read_new_quizzes_sidecar(tmp_path, "1")


def test_read_course_id_mismatch_raises(tmp_path: Path) -> None:
    target = sidecar_path(tmp_path, "1")
    with gzip.open(target, "wt", encoding="utf-8") as fh:
        json.dump(
            {
                "bundle_version": BUNDLE_VERSION,
                "course_id": "999",
                "source": SOURCE_TAG,
                "new_quizzes_v1": {
                    "quizzes": [],
                    "items": [],
                    "item_banks": [],
                    "item_bank_items": [],
                },
            },
            fh,
        )
    with pytest.raises(BundleCorrupt, match="course_id mismatch"):
        read_new_quizzes_sidecar(tmp_path, "1")


def test_read_missing_new_quizzes_v1_key_raises(tmp_path: Path) -> None:
    target = sidecar_path(tmp_path, "1")
    with gzip.open(target, "wt", encoding="utf-8") as fh:
        json.dump(
            {"bundle_version": BUNDLE_VERSION, "course_id": "1", "source": SOURCE_TAG},
            fh,
        )
    with pytest.raises(BundleCorrupt):
        read_new_quizzes_sidecar(tmp_path, "1")


def test_read_corrupt_gzip_raises(tmp_path: Path) -> None:
    target = sidecar_path(tmp_path, "1")
    target.write_bytes(b"not gzip")
    with pytest.raises(BundleCorrupt):
        read_new_quizzes_sidecar(tmp_path, "1")


def test_write_is_atomic_on_failure(tmp_path: Path, monkeypatch) -> None:
    """If encoding fails mid-write, no final file is left at the target."""
    target = sidecar_path(tmp_path, "1")

    class Bad:
        pass

    bad_payload = NewQuizPayload(
        quizzes=[{"id": 1, "bogus": Bad()}],  # type: ignore[typeddict-item]
    )
    with pytest.raises(TypeError):
        write_new_quizzes_sidecar(tmp_path, "1", bad_payload)

    assert not target.exists()
    assert not target.with_name(target.name + ".tmp").exists()
