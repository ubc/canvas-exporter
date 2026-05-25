#!/usr/bin/env python
"""Report which courses are affected by the quiz-emitter fixes in PR #53.

Walks a directory of canvas-exporter artefacts and inspects:
  - ``<cid>.json.gz``               (CD2 bundles, source of Classic-quiz rows)
  - ``<cid>-new-quizzes.json.gz``   (NQ sidecars, source of New-Quiz rows)

For each course it flags the conditions the PR's fixes target:

  H1  New Quiz items that downgrade to Moodle's ``description`` qtype
      (unanswerable). Pre-fix these still added ``points_possible`` to
      ``<sumgrades>``, lifting the quiz's grade ceiling above what students
      could actually earn. Reports per-quiz: graded total, lost-to-downgrade
      total, and which item kinds did the lifting.

  H2  New Quiz settings that were hardcoded before the fix:
        - ``quiz_settings.require_student_access_code`` (password=="")
        - ``one_at_a_time_type == "question"`` with ``allow_backtracking``
          false (cant_go_back was always False)
        - ``one_at_a_time_type == "none"`` (was wrongly paged 1/page because
          ``bool("none")`` is True)

  H3  Classic quizzes with:
        - non-empty ``ip_filter`` (subnet was emitted as "")
        - ``due_at`` set but ``lock_at`` null (timeclose lost its value)

Run::

    uv run python scripts/quiz_fix_audit.py <staging-dir>
    uv run python scripts/quiz_fix_audit.py <staging-dir> --json
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from canvas_export.bundle.io import BundleError, read_bundle
from canvas_export.bundle.new_quizzes_io import (
    SIDECAR_SUFFIX,
    read_new_quizzes_sidecar,
)
from canvas_export.emitters.moodle.qbank.new_quiz_mapping import nq_item_is_graded


def _course_ids_in(dir_path: Path) -> tuple[set[str], set[str]]:
    """Return (cd2_ids, nq_ids) discovered under ``dir_path``."""
    cd2: set[str] = set()
    nq: set[str] = set()
    for p in dir_path.iterdir():
        name = p.name
        if name.endswith(SIDECAR_SUFFIX):
            nq.add(name[: -len(SIDECAR_SUFFIX)])
        elif name.endswith(".json.gz"):
            cd2.add(name[: -len(".json.gz")])
    return cd2, nq


def _downgrade_kind(item: Mapping[str, Any]) -> str:
    """Best-effort label for *why* an NQ item downgrades to description."""
    entry_type = item.get("entry_type") or "Item"
    entry = item.get("entry")
    if entry_type == "BankEntry":
        inner = entry if isinstance(entry, dict) else {}
        inner_entry = inner.get("entry") if isinstance(inner, dict) else None
        if isinstance(inner_entry, dict):
            return f"BankEntry/{_downgrade_kind({'entry_type': inner.get('entry_type') or 'Item', 'entry': inner_entry})}"
        return "BankEntry(random)"
    if entry_type == "Stimulus":
        return "Stimulus"
    if not isinstance(entry, dict):
        return "no-entry"
    interaction = str(entry.get("interaction_type_slug") or "").lower() or "(none)"
    if interaction == "rich-fill-blank":
        return "rich-fill-blank(no-open-entry)"
    return interaction


def _audit_nq(course_id: str, sidecar_dir: Path) -> dict[str, Any] | None:
    payload = read_new_quizzes_sidecar(sidecar_dir, course_id)
    if payload is None:
        return None

    items_by_quiz: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for it in payload.items:
        items_by_quiz[str(it.get("quiz_id"))].append(it)

    h1: list[dict[str, Any]] = []
    h2_password: list[dict[str, Any]] = []
    h2_seq_nav: list[dict[str, Any]] = []
    h2_paging: list[dict[str, Any]] = []

    for quiz in payload.quizzes:
        qid = str(quiz.get("id"))
        title = str(quiz.get("title") or "")
        items = items_by_quiz.get(qid, [])

        # H1
        graded_pts = 0.0
        lost_pts = 0.0
        downgrade_kinds: dict[str, int] = defaultdict(int)
        for it in items:
            pts = float(it.get("points_possible") or 0.0)
            if nq_item_is_graded(it):
                graded_pts += pts
            else:
                lost_pts += pts
                downgrade_kinds[_downgrade_kind(it)] += 1
        if lost_pts > 0:
            h1.append(
                {
                    "quiz_id": qid,
                    "title": title,
                    "graded_points": round(graded_pts, 4),
                    "lost_to_downgrade": round(lost_pts, 4),
                    "downgrade_kinds": dict(downgrade_kinds),
                }
            )

        # H2
        settings = quiz.get("quiz_settings") or {}
        if not isinstance(settings, dict):
            settings = {}
        one_at_a_time = str(quiz.get("one_at_a_time_type") or "").lower()

        if settings.get("require_student_access_code") and settings.get("student_access_code"):
            h2_password.append({"quiz_id": qid, "title": title})

        if one_at_a_time == "question" and settings.get("allow_backtracking") is False:
            h2_seq_nav.append({"quiz_id": qid, "title": title})

        if one_at_a_time and one_at_a_time != "question":
            # Pre-fix: ``bool("none")`` truthy → forced 1/page. Anything
            # other than "question" was being paginated against intent.
            h2_paging.append({"quiz_id": qid, "title": title, "one_at_a_time_type": one_at_a_time})

    if not (h1 or h2_password or h2_seq_nav or h2_paging):
        return None
    return {
        "course_id": course_id,
        "h1_sumgrades_inflation": h1,
        "h2_password_lost": h2_password,
        "h2_sequential_nav_lost": h2_seq_nav,
        "h2_spurious_one_per_page": h2_paging,
    }


def _audit_cd2(course_id: str, bundle_dir: Path) -> dict[str, Any] | None:
    try:
        bundle = read_bundle(bundle_dir, course_id)
    except BundleError as exc:
        print(f"[warn] {course_id}: bundle unreadable: {exc}", file=sys.stderr)
        return None

    h3_subnet: list[dict[str, Any]] = []
    h3_timeclose: list[dict[str, Any]] = []

    for q in bundle.quizzes:
        if str(q.get("workflow_state") or "") == "deleted":
            continue
        qid = str(q.get("id"))
        title = str(q.get("title") or "")
        ip_filter = q.get("ip_filter")
        if ip_filter:
            h3_subnet.append({"quiz_id": qid, "title": title, "ip_filter": str(ip_filter)})
        if not q.get("lock_at") and q.get("due_at"):
            h3_timeclose.append({"quiz_id": qid, "title": title, "due_at": str(q.get("due_at"))})

    if not (h3_subnet or h3_timeclose):
        return None
    return {
        "course_id": course_id,
        "h3_subnet_lost": h3_subnet,
        "h3_timeclose_lost": h3_timeclose,
    }


def _print_text(per_course: dict[str, dict[str, Any]]) -> None:
    if not per_course:
        print("No affected courses found.")
        return

    counts = defaultdict(int)
    for rec in per_course.values():
        for key in (
            "h1_sumgrades_inflation",
            "h2_password_lost",
            "h2_sequential_nav_lost",
            "h2_spurious_one_per_page",
            "h3_subnet_lost",
            "h3_timeclose_lost",
        ):
            if rec.get(key):
                counts[key] += 1

    print(f"Scanned {len(per_course)} courses with at least one finding.")
    print("Courses-affected by category:")
    for key, n in sorted(counts.items()):
        print(f"  {key:<30} {n}")
    print()

    for cid in sorted(per_course):
        rec = per_course[cid]
        print(f"== course {cid} ==")
        for h1 in rec.get("h1_sumgrades_inflation", []):
            print(
                f"  [H1] quiz {h1['quiz_id']} {h1['title']!r}: "
                f"graded={h1['graded_points']} lost={h1['lost_to_downgrade']} "
                f"kinds={h1['downgrade_kinds']}"
            )
        for h in rec.get("h2_password_lost", []):
            print(f"  [H2/password] quiz {h['quiz_id']} {h['title']!r}")
        for h in rec.get("h2_sequential_nav_lost", []):
            print(f"  [H2/cant_go_back] quiz {h['quiz_id']} {h['title']!r}")
        for h in rec.get("h2_spurious_one_per_page", []):
            print(
                f"  [H2/paging] quiz {h['quiz_id']} {h['title']!r} "
                f"(one_at_a_time_type={h['one_at_a_time_type']!r})"
            )
        for h in rec.get("h3_subnet_lost", []):
            print(f"  [H3/subnet] quiz {h['quiz_id']} {h['title']!r} ip_filter={h['ip_filter']!r}")
        for h in rec.get("h3_timeclose_lost", []):
            print(
                f"  [H3/timeclose] quiz {h['quiz_id']} {h['title']!r} "
                f"due_at={h['due_at']!r} (lock_at null)"
            )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "directory",
        type=Path,
        help="Directory containing <cid>.json.gz CD2 bundles and/or "
        "<cid>-new-quizzes.json.gz NQ sidecars.",
    )
    parser.add_argument(
        "--sidecar-dir",
        type=Path,
        default=None,
        help="Override directory for NQ sidecars (defaults to <directory>).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON instead of the text report.",
    )
    args = parser.parse_args()

    bundle_dir: Path = args.directory
    sidecar_dir: Path = args.sidecar_dir or args.directory
    if not bundle_dir.is_dir():
        print(f"error: {bundle_dir} is not a directory", file=sys.stderr)
        return 2

    cd2_ids, _ = _course_ids_in(bundle_dir)
    _, nq_ids = _course_ids_in(sidecar_dir)

    per_course: dict[str, dict[str, Any]] = {}
    for cid in sorted(cd2_ids | nq_ids):
        merged: dict[str, Any] = {"course_id": cid}
        if cid in nq_ids:
            nq_rec = _audit_nq(cid, sidecar_dir)
            if nq_rec:
                merged.update(nq_rec)
        if cid in cd2_ids:
            cd2_rec = _audit_cd2(cid, bundle_dir)
            if cd2_rec:
                merged.update(cd2_rec)
        if len(merged) > 1:
            per_course[cid] = merged

    if args.json:
        json.dump(per_course, sys.stdout, indent=2, sort_keys=True)
        sys.stdout.write("\n")
    else:
        _print_text(per_course)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
