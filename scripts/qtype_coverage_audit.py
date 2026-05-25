#!/usr/bin/env python
"""Identify which courses are affected by the qtype-coverage fixes in PR #59.

Walks a directory of canvas-exporter artefacts and inspects:
  - ``<cid>.json.gz``               (CD2 bundles, Classic-quiz rows)
  - ``<cid>-new-quizzes.json.gz``   (NQ sidecars, New-Quiz rows)

For each course it flags items that the PR's coverage upgrades touch.
Pre-fix these all downgraded to ``description`` (or were misrendered);
post-fix they render as real Moodle question types. Use this to pick
courses to re-export now that the fixes shipped.

Findings reported per course
----------------------------

Classic-quiz (CD2):

  C1  ``calculated_question``
      Was: downgraded to ``description``.
      Now: renders as ``qtype_calculated`` when ``formulas`` /
      ``variables`` / per-answer ``answer_data`` are present.

New Quizzes (sidecar):

  N1  ``file-upload``
      Was: downgraded to ``description``.
      Now: renders as ``essay`` with file attachments enabled.

  N2  ``categorization``
      Was: downgraded.
      Now: renders as ``match`` (one subquestion per distractor;
      decoy distractors get a synthetic ``(none of these)`` target).

  N3  ``ordering``
      Was: downgraded.
      Now: renders as ``qtype_ordering`` (core in Moodle 4.5+) — one
      ``<answer>`` per item with ``fraction`` = correct position;
      ``gradingtype=-1`` (GRADING_ALL_OR_NOTHING) matches NQ's
      ``DeepEquals`` scoring.

  N4  ``formula``
      Was: downgraded.
      Now: renders as ``qtype_calculated`` with pre-materialised
      ``generated_solutions`` as dataset_items.

  N5  ``rich-fill-blank`` with ``dropdown`` or ``wordbank`` blanks
      Was: downgraded (only open-entry blanks were handled).
      Now: renders as multianswer cloze with MULTICHOICE children.

  N6  ``BankEntry`` random pulls with a known ``bank_id``
      Was: downgraded to a ``[Randomized question from bank: …]``
      description placeholder.
      Now: renders as ``qtype=random`` with a
      ``<question_set_reference>`` targeting the bank category.

  N7  ``choice`` with ``scoring_algorithm=VaryPointsByAnswer``
      Was: misclassified as multi-select; per-option weights ignored.
      Now: single-select with proportional fractions from
      ``scoring_data.values``.

  N8  ``multi-answer`` or multi-select ``choice`` with
      ``scoring_algorithm=AllOrNothing``
      Was: rendered with PartialScore-style ``-1/M`` wrong fractions.
      Now: pins each wrong option to ``-1.0`` so any wrong selection
      caps the score at 0 (closest Moodle multichoice can do).

  N9  ``hot-spot``
      No change — still downgrades to description. Reported for
      visibility so operators know which courses still carry an
      irreducible degradation.

Run::

    uv run python scripts/qtype_coverage_audit.py exports/_staging
    uv run python scripts/qtype_coverage_audit.py exports/_staging --json
    uv run python scripts/qtype_coverage_audit.py exports/_staging --features-only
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

# Map findings to a stable short code for the summary table + JSON output.
FEATURE_LABELS: dict[str, str] = {
    "c1_calculated": "C1 Classic calculated_question",
    "n1_file_upload": "N1 NQ file-upload",
    "n2_categorization": "N2 NQ categorization",
    "n3_ordering": "N3 NQ ordering",
    "n4_formula": "N4 NQ formula",
    "n5_rich_fill_dropdown_or_wordbank": "N5 NQ rich-fill-blank (dropdown/wordbank)",
    "n6_bank_entry_random": "N6 NQ BankEntry random (with bank_id)",
    "n7_vary_points_by_answer": "N7 NQ choice VaryPointsByAnswer",
    "n8_all_or_nothing_multi": "N8 NQ multi-select AllOrNothing",
    "n9_hot_spot_still_description": "N9 NQ hot-spot (still description)",
}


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


def _classic_calculated_has_data(qd: Mapping[str, Any]) -> bool:
    """True if a CD2 calculated_question carries enough to render as Moodle calculated.

    Mirrors the gate in ``_classic_calculated_input``: needs at least one
    formula, at least one variable, and at least one answer row with an
    ``answer`` + ``answer_data`` pair. Without those it would still
    downgrade to description even post-fix.
    """
    formulas = qd.get("formulas") or []
    variables = qd.get("variables") or []
    if not formulas or not variables:
        return False
    for a in qd.get("answers") or []:
        if isinstance(a, dict) and a.get("answer") is not None and isinstance(a.get("answer_data"), dict):
            return True
    return False


def _audit_cd2(course_id: str, bundle_dir: Path) -> dict[str, list[dict[str, Any]]]:
    """Inspect CD2 bundle for Classic-quiz qtypes the PR upgraded."""
    findings: dict[str, list[dict[str, Any]]] = defaultdict(list)
    try:
        bundle = read_bundle(bundle_dir, course_id)
    except BundleError as exc:
        print(f"[warn] {course_id}: bundle unreadable: {exc}", file=sys.stderr)
        return findings

    quiz_titles: dict[str, str] = {
        str(q.get("id")): str(q.get("title") or "")
        for q in bundle.quizzes
        if q.get("id") is not None
    }

    for qq in bundle.quiz_questions:
        raw_qd = qq.get("question_data")
        if isinstance(raw_qd, str):
            try:
                qd = json.loads(raw_qd)
            except (TypeError, ValueError):
                continue
        elif isinstance(raw_qd, dict):
            qd = raw_qd
        else:
            continue

        qtype = str(qd.get("question_type") or "")
        if qtype != "calculated_question":
            continue
        quiz_id = str(qq.get("quiz_id") or "")
        findings["c1_calculated"].append(
            {
                "quiz_id": quiz_id,
                "quiz_title": quiz_titles.get(quiz_id, ""),
                "question_id": str(qq.get("id") or ""),
                "renderable": _classic_calculated_has_data(qd),
            }
        )

    return findings


def _nq_formula_has_solutions(entry: Mapping[str, Any]) -> bool:
    sv = (entry.get("scoring_data") or {}).get("value")
    if not isinstance(sv, dict):
        return False
    solutions = sv.get("generated_solutions") or []
    variables = sv.get("variables") or []
    return bool(sv.get("formula")) and bool(variables) and bool(solutions)


def _rich_fill_blank_blank_types(entry: Mapping[str, Any]) -> set[str]:
    """Return the set of blank ``answer_type`` strings declared on an item."""
    interaction = entry.get("interaction_data") or {}
    blanks = interaction.get("blanks") if isinstance(interaction, Mapping) else []
    types: set[str] = set()
    if isinstance(blanks, list):
        for b in blanks:
            if isinstance(b, Mapping):
                t = str(b.get("answer_type") or "").strip().lower()
                if t:
                    types.add(t)
    return types


def _categorization_decoy_count(entry: Mapping[str, Any]) -> int:
    """Number of distractors not pointed at by any category's scoring.

    These are intentional "wrong answer" decoys per the Canvas NQ doc.
    Pre-fix we skipped them; post-fix they get a synthetic
    ``(none of these)`` target. Reporting >0 means the course exercises
    the new synthesised-target path.
    """
    interaction = entry.get("interaction_data") or {}
    distractors = interaction.get("distractors") or {}
    scoring_value = (entry.get("scoring_data") or {}).get("value") or []
    if not isinstance(distractors, Mapping) or not isinstance(scoring_value, list):
        return 0
    scored: set[str] = set()
    for cat_row in scoring_value:
        if not isinstance(cat_row, Mapping):
            continue
        inner = cat_row.get("scoring_data") or {}
        if not isinstance(inner, Mapping):
            continue
        dlist = inner.get("value")
        if isinstance(dlist, list):
            for did in dlist:
                scored.add(str(did))
    return sum(1 for did in distractors if str(did) not in scored)


def _bank_entry_random_bank_id(item: Mapping[str, Any]) -> str:
    """Return the bank_id when ``item`` is a random pull, else ``""``."""
    if str(item.get("entry_type") or "") != "BankEntry":
        return ""
    entry = item.get("entry")
    if not isinstance(entry, Mapping):
        return ""
    if isinstance(entry.get("entry"), dict):
        return ""  # inline-resolved → fixed slot, not random
    return str(entry.get("bank_id") or "")


def _audit_nq(course_id: str, sidecar_dir: Path) -> dict[str, list[dict[str, Any]]]:
    """Inspect NQ sidecar for items the PR upgraded."""
    findings: dict[str, list[dict[str, Any]]] = defaultdict(list)

    payload = read_new_quizzes_sidecar(sidecar_dir, course_id)
    if payload is None:
        return findings

    quiz_titles: dict[str, str] = {
        str(q.get("id")): str(q.get("title") or "")
        for q in payload.quizzes
        if q.get("id") is not None
    }

    for it in payload.items:
        quiz_id = str(it.get("quiz_id") or "")
        item_id = str(it.get("id") or "")
        title = quiz_titles.get(quiz_id, "")
        ref = {"quiz_id": quiz_id, "quiz_title": title, "item_id": item_id}

        # BankEntry random pulls — handled before drilling into entry type.
        bank_id = _bank_entry_random_bank_id(it)
        if bank_id:
            findings["n6_bank_entry_random"].append({**ref, "bank_id": bank_id})
            continue

        entry = it.get("entry")
        if not isinstance(entry, Mapping):
            continue

        interaction = str(entry.get("interaction_type_slug") or "").strip().lower()
        algo = str(entry.get("scoring_algorithm") or "").strip().lower()

        if interaction == "file-upload":
            findings["n1_file_upload"].append(ref)
        elif interaction == "categorization":
            decoys = _categorization_decoy_count(entry)
            findings["n2_categorization"].append({**ref, "decoy_count": decoys})
        elif interaction == "ordering":
            findings["n3_ordering"].append(ref)
        elif interaction == "formula":
            findings["n4_formula"].append(
                {**ref, "renderable": _nq_formula_has_solutions(entry)}
            )
        elif interaction == "rich-fill-blank":
            blank_types = _rich_fill_blank_blank_types(entry)
            if blank_types & {"dropdown", "wordbank"}:
                findings["n5_rich_fill_dropdown_or_wordbank"].append(
                    {**ref, "blank_types": sorted(blank_types)}
                )
        elif interaction == "hot-spot":
            findings["n9_hot_spot_still_description"].append(ref)

        if algo == "varypointsbyanswer":
            findings["n7_vary_points_by_answer"].append(ref)
        elif algo == "allornothing" and interaction in {"multi-answer", "choice"}:
            # Only flag the multi-select variant (single-select with
            # AllOrNothing is functionally Equivalence; the rendering
            # path doesn't change). multi-answer is always multi;
            # choice with AllOrNothing means multi-select choice.
            findings["n8_all_or_nothing_multi"].append(ref)

    return findings


def _flatten(per_course: dict[str, dict[str, list[dict[str, Any]]]]) -> dict[str, int]:
    """Per-feature courses-affected counts (each course counted once)."""
    counts: dict[str, int] = defaultdict(int)
    for findings in per_course.values():
        for feature, rows in findings.items():
            if rows:
                counts[feature] += 1
    return counts


def _flatten_items(per_course: dict[str, dict[str, list[dict[str, Any]]]]) -> dict[str, int]:
    """Per-feature total-items counts (sum across courses)."""
    counts: dict[str, int] = defaultdict(int)
    for findings in per_course.values():
        for feature, rows in findings.items():
            counts[feature] += len(rows)
    return counts


def _print_text(
    per_course: dict[str, dict[str, list[dict[str, Any]]]],
    *,
    features_only: bool = False,
) -> None:
    if not per_course:
        print("No affected courses found.")
        return

    courses_count = _flatten(per_course)
    items_count = _flatten_items(per_course)

    print(f"Scanned {len(per_course)} courses with at least one finding.")
    print()
    print("Summary (courses × items):")
    for feature_key, label in FEATURE_LABELS.items():
        c = courses_count.get(feature_key, 0)
        i = items_count.get(feature_key, 0)
        if c == 0:
            continue
        print(f"  {label:<55} courses={c:<4} items={i}")
    print()

    if features_only:
        # Compact: just list course ids per feature.
        print("Course ids by feature:")
        for feature_key, label in FEATURE_LABELS.items():
            affected = sorted(
                cid for cid, f in per_course.items() if f.get(feature_key)
            )
            if affected:
                print(f"  {label}")
                print(f"    {', '.join(affected)}")
        return

    for cid in sorted(per_course):
        findings = per_course[cid]
        if not any(findings.values()):
            continue
        print(f"== course {cid} ==")
        for feature_key, label in FEATURE_LABELS.items():
            rows = findings.get(feature_key) or []
            if not rows:
                continue
            print(f"  [{label}] ({len(rows)})")
            for r in rows:
                tail = ""
                if "blank_types" in r:
                    tail = f" blanks={r['blank_types']}"
                elif "bank_id" in r:
                    tail = f" bank_id={r['bank_id']}"
                elif "decoy_count" in r and r["decoy_count"]:
                    tail = f" decoys={r['decoy_count']}"
                elif "renderable" in r and not r["renderable"]:
                    tail = " (NOT renderable — would still downgrade)"
                qhint = f" quiz {r['quiz_id']} {r.get('quiz_title', '')!r}".rstrip()
                item_hint = (
                    f" question={r['question_id']}"
                    if "question_id" in r
                    else f" item={r.get('item_id', '?')}"
                )
                print(f"    -{qhint}{item_hint}{tail}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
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
    parser.add_argument(
        "--features-only",
        action="store_true",
        help="Text mode: print course ids grouped by feature, skip per-course details.",
    )
    args = parser.parse_args()

    bundle_dir: Path = args.directory
    sidecar_dir: Path = args.sidecar_dir or args.directory
    if not bundle_dir.is_dir():
        print(f"error: {bundle_dir} is not a directory", file=sys.stderr)
        return 2

    cd2_ids, _ = _course_ids_in(bundle_dir)
    _, nq_ids = _course_ids_in(sidecar_dir)

    per_course: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for cid in sorted(cd2_ids | nq_ids):
        merged: dict[str, list[dict[str, Any]]] = defaultdict(list)
        if cid in cd2_ids:
            for k, v in _audit_cd2(cid, bundle_dir).items():
                merged[k].extend(v)
        if cid in nq_ids:
            for k, v in _audit_nq(cid, sidecar_dir).items():
                merged[k].extend(v)
        if any(merged.values()):
            per_course[cid] = dict(merged)

    if args.json:
        out = {cid: per_course[cid] for cid in sorted(per_course)}
        json.dump(
            {
                "feature_labels": FEATURE_LABELS,
                "summary_courses": _flatten(per_course),
                "summary_items": _flatten_items(per_course),
                "per_course": out,
            },
            sys.stdout,
            indent=2,
            sort_keys=True,
        )
        sys.stdout.write("\n")
    else:
        _print_text(per_course, features_only=args.features_only)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
