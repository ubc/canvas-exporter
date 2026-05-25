"""Gradebook + scales mapping for the Moodle backup.

The gradebook is the only place three independently-emitted artifacts
have to agree:

* ``activities/<mod>_<cmid>/<mod>.xml`` — for assigns, ``<grade>`` encodes
  the grading shape (``+max_points``, ``-scaleid``, or ``0``).
* ``activities/<mod>_<cmid>/grades.xml`` — one ``<grade_item>`` per
  activity (mod-type grade_items are rejected from the top-level
  gradebook.xml, so they live in the activity sidecar).
* ``gradebook.xml`` — Canvas's ``assignment_groups`` translate to one
  Moodle ``grade_category`` per group (nested under a root course
  category). Per-assignment ``grade_item`` rows are nested under the
  matching category.
* ``scales.xml`` — the Pass/Fail scale definition (only when at least
  one ``pass_fail`` assignment exists in the course).

To keep them in sync this module is the single source of truth: the
builder calls :func:`build_gradebook_context` once; the per-activity
emitters and the top-level stubs both consume the same
``GradebookContext``.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.moodle._ids import MoodleIdAllocator
from canvas_export.emitters.moodle._plan import ActivityRef, BackupPlan
from canvas_export.emitters.moodle._refs import CourseRefs
from canvas_export.emitters.shadow import build_shadow_assignment_map

log = logging.getLogger(__name__)


# Canvas grading_type values that we coerce to numeric ("value") gradetype.
# pass_fail and not_graded are handled distinctly; everything else
# (points, percent, letter_grade, gpa_scale) becomes a numeric grade item
# with grademax=points_possible. letter_grade additionally gets
# gradedisplaytype=3 (LETTER) on its grade_item so Moodle's letter grade
# display uses the matching grade_letters mapping.
GRADING_NUMERIC = {"points", "percent", "letter_grade", "gpa_scale"}

# Moodle aggregation constants (lib/grade/constants.php).
_AGG_WEIGHTED_MEAN = 10
_AGG_NATURAL = 13

# Moodle gradedisplaytype constants. 0 = default (course setting),
# 2 = PERCENTAGE (shown as ``XX%`` of the (grademin, grademax) range),
# 3 = LETTER (mapped via grade_letters). Used to preserve the display
# semantic of Canvas's grading_type when it can be encoded without a
# scale change.
_DISPLAY_DEFAULT = 0
_DISPLAY_PERCENT = 2
_DISPLAY_LETTER = 3


@dataclass(frozen=True)
class PassFailScale:
    id: int
    name: str = "Incomplete, Complete"
    # m_scale.scale stores the options as a comma-separated list.
    scale: str = "Incomplete,Complete"
    description: str = "Pass/Fail (Canvas import)"


@dataclass(frozen=True)
class GradeCategoryMeta:
    """One Moodle grade_category row. Root category has parent_id=None."""

    id: int
    parent_id: int | None
    name: str
    aggregation: int
    aggregationcoef: float
    sortorder: int
    depth: int
    path: str
    # course-level grade_item that backs this category (every grade_category
    # has a matching itemtype=category grade_item pointing back at it).
    item_id: int


@dataclass(frozen=True)
class GradeItemMeta:
    """One mod-type grade_item (emitted in the activity's grades.xml sidecar)."""

    canvas_id: str
    title: str
    modname: str  # "assign" | "quiz" | "forum"
    instanceid: int  # mod_<modname>.id (== iteminstance)
    grade_item_id: int  # m_grade_items.id
    category_id: int  # m_grade_categories.id (the per-group category)
    sortorder: int  # 1-based, monotonic across the course
    gradetype: int  # 1=value, 2=scale, 3=text
    grademax: float
    scaleid: int | None  # only set when gradetype==2; None renders as $@NULL@$
    assign_grade: int  # what goes into <assign><grade>: +max / -scaleid / 0
    display: int  # 0=default, 2=percentage, 3=letter


# Back-compat alias: external code still imports the old name.
AssignGradeMeta = GradeItemMeta


@dataclass(frozen=True)
class GradeLetterMeta:
    id: int
    letter: str
    lowerboundary: float  # 0..100 percent


@dataclass(frozen=True)
class GradebookContext:
    """Single source-of-truth for every grade row the backup needs."""

    categories: tuple[GradeCategoryMeta, ...]
    # Root grade_item (itemtype=course). One per backup.
    course_item_id: int
    course_item_sortorder: int
    items: tuple[GradeItemMeta, ...]
    pass_fail_scale: PassFailScale | None
    grade_letters: tuple[GradeLetterMeta, ...]
    # The default category id (root) — used by sidecars whose activity isn't
    # mapped to a per-group category (e.g. dropped from assignment_groups).
    root_category_id: int

    # Compatibility shims used by older callers.
    @property
    def category_id(self) -> int:
        return self.root_category_id


def compute_assign_grade_field(
    *,
    grading_type: str,
    points_possible: object,
    pass_fail_scale_id: int | None,
) -> int:
    """The integer that goes into ``<assign><grade>`` for one assignment.

    Moodle interprets the value as: positive=max points, negative=-scaleid,
    zero=ungraded/text-only.
    """
    gt = (grading_type or "points").strip() or "points"
    if gt == "pass_fail":
        if pass_fail_scale_id is None:
            raise ValueError(
                "pass_fail assignment encountered but no pass_fail_scale_id "
                "was allocated; build_gradebook_context must run first"
            )
        return -pass_fail_scale_id
    if gt == "not_graded":
        return 0
    return _round_points(points_possible)


def build_gradebook_context(
    bundle: CourseBundle,
    plan: BackupPlan,
    refs: CourseRefs,
    ids: MoodleIdAllocator,
) -> GradebookContext:
    """Build the GradebookContext consumed by every gradebook emitter."""
    course_item_id = ids.grade_item_id(f"course:{refs.canvas_course_id}")

    assigns_by_id = {str(a["id"]): a for a in bundle.assignments}
    quizzes_by_id = {str(q["id"]): q for q in bundle.quizzes}
    new_quizzes_by_id = {
        str(q["id"]): q for q in bundle.new_quizzes if q.get("id") is not None
    }
    discussions_by_id = {str(d["id"]): d for d in bundle.discussions}
    shadow_map = build_shadow_assignment_map(bundle)

    # plan.activities already filters out shadow assignments backing
    # quizzes/forums (see _plan._standalone_activities and the per-module
    # dispatch in _activity_for_item). Activities we care about for the
    # gradebook: assigns (always), quizzes (always), and graded forums.
    assign_activities = [a for a in plan.activities if a.modname == "assign"]
    quiz_activities = [a for a in plan.activities if a.modname == "quiz"]
    forum_activities = [a for a in plan.activities if a.modname == "forum"]

    # First pass: do we need the Pass/Fail scale?
    needs_pass_fail = any(
        (assigns_by_id.get(str(a.canvas_id), {}).get("grading_type") or "").strip() == "pass_fail"
        for a in assign_activities
    )
    pass_fail_scale: PassFailScale | None = None
    if needs_pass_fail:
        pass_fail_scale = PassFailScale(
            id=ids.scale_id(f"course:{refs.canvas_course_id}:passfail"),
        )

    # Build categories: one root, plus one per Canvas assignment_group.
    root_cat_id = ids.grade_category_id(f"course:{refs.canvas_course_id}")
    course_meta = bundle.course or {}
    weighted_groups = (course_meta.get("group_weighting_scheme") or "").lower() == "percent"
    root_aggregation = _AGG_WEIGHTED_MEAN if weighted_groups else _AGG_NATURAL

    groups_sorted = sorted(
        bundle.assignment_groups,
        key=lambda g: (int(g.get("position") or 0), str(g.get("id") or "")),
    )
    categories: list[GradeCategoryMeta] = [
        GradeCategoryMeta(
            id=root_cat_id,
            parent_id=None,
            name=str(course_meta.get("name") or "Course"),
            aggregation=root_aggregation,
            aggregationcoef=0.0,
            sortorder=1,
            depth=1,
            path=f"/{root_cat_id}/",
            item_id=course_item_id,
        )
    ]
    group_category_by_canvas_id: dict[str, int] = {}
    next_cat_sortorder = 2
    for group in groups_sorted:
        gid = str(group.get("id") or "")
        if not gid:
            continue
        cat_id = ids.grade_category_id(f"group:{gid}")
        item_id = ids.grade_item_id(f"category:{cat_id}")
        coef = _f(group.get("group_weight"), 0.0) if weighted_groups else 0.0
        categories.append(
            GradeCategoryMeta(
                id=cat_id,
                parent_id=root_cat_id,
                name=str(group.get("name") or f"Group {gid}"),
                aggregation=_AGG_NATURAL,
                aggregationcoef=coef,
                sortorder=next_cat_sortorder,
                depth=2,
                path=f"/{root_cat_id}/{cat_id}/",
                item_id=item_id,
            )
        )
        group_category_by_canvas_id[gid] = cat_id
        next_cat_sortorder += 1

    def _category_for_assignment_row(raw_assign: Mapping[str, Any] | None) -> int:
        if raw_assign:
            agid = raw_assign.get("assignment_group_id")
            if agid is not None and str(agid) in group_category_by_canvas_id:
                return group_category_by_canvas_id[str(agid)]
        return root_cat_id

    items: list[GradeItemMeta] = []
    next_sortorder = 2  # course-level grade_item is sortorder=1.

    for act in assign_activities:
        raw = assigns_by_id.get(str(act.canvas_id), {})
        gt = (raw.get("grading_type") or "points").strip() or "points"
        points_possible = raw.get("points_possible")

        gradetype, grademax, scaleid = _grade_item_shape(gt, points_possible, pass_fail_scale)
        assign_grade = compute_assign_grade_field(
            grading_type=gt,
            points_possible=points_possible,
            pass_fail_scale_id=pass_fail_scale.id if pass_fail_scale else None,
        )
        items.append(
            GradeItemMeta(
                canvas_id=str(act.canvas_id),
                title=act.title,
                modname="assign",
                instanceid=act.instanceid,
                grade_item_id=ids.grade_item_id(f"assign:{act.canvas_id}"),
                category_id=_category_for_assignment_row(raw),
                sortorder=next_sortorder,
                gradetype=gradetype,
                grademax=grademax,
                scaleid=scaleid,
                assign_grade=assign_grade,
                display=_display_for(gt),
            )
        )
        next_sortorder += 1

    # Quizzes. Canvas's classic-quiz shadow assignment (or NQ shadow) carries
    # assignment_group_id, so route the quiz into the matching category.
    for act in quiz_activities:
        if act.canvas_kind == "new_quiz":
            raw_nq = new_quizzes_by_id.get(str(act.canvas_id), {})
            points = _f(raw_nq.get("points_possible"), 0.0)
            shadow_id = _nq_shadow_id_for(raw_nq, shadow_map, str(act.canvas_id))
            shadow_row = assigns_by_id.get(shadow_id) if shadow_id else None
            category_id = _category_for_assignment_row(shadow_row)
        else:
            raw_q = quizzes_by_id.get(str(act.canvas_id), {})
            points = _f(raw_q.get("points_possible"), 0.0)
            shadow_id = raw_q.get("assignment_id")
            shadow_row = assigns_by_id.get(str(shadow_id)) if shadow_id else None
            category_id = _category_for_assignment_row(shadow_row)
            # Practice quizzes/surveys don't count toward grades.
            quiz_type = (raw_q.get("quiz_type") or "assignment").lower()
            if quiz_type in {"practice_quiz", "survey"}:
                continue
        items.append(
            GradeItemMeta(
                canvas_id=str(act.canvas_id),
                title=act.title,
                modname="quiz",
                instanceid=act.instanceid,
                grade_item_id=ids.grade_item_id(f"quiz:{act.canvas_id}"),
                category_id=category_id,
                sortorder=next_sortorder,
                gradetype=1,
                grademax=points,
                scaleid=None,
                assign_grade=0,  # ignored for quizzes
                display=_DISPLAY_DEFAULT,
            )
        )
        next_sortorder += 1

    # Graded forums (Canvas graded discussions). The shadow assignment carries
    # points_possible and assignment_group_id; mod_forum's grade_forum entry
    # picks them up via this gradebook context.
    for act in forum_activities:
        raw_d = discussions_by_id.get(str(act.canvas_id), {})
        shadow_id = raw_d.get("assignment_id")
        if not shadow_id:
            continue
        shadow_row = assigns_by_id.get(str(shadow_id))
        if not shadow_row:
            continue
        points = _f(shadow_row.get("points_possible"), 0.0)
        items.append(
            GradeItemMeta(
                canvas_id=str(act.canvas_id),
                title=act.title,
                modname="forum",
                instanceid=act.instanceid,
                grade_item_id=ids.grade_item_id(f"forum:{act.canvas_id}"),
                category_id=_category_for_assignment_row(shadow_row),
                sortorder=next_sortorder,
                gradetype=1,
                grademax=points,
                scaleid=None,
                assign_grade=0,
                display=_DISPLAY_DEFAULT,
            )
        )
        next_sortorder += 1

    grade_letters = tuple(_build_grade_letters(bundle, refs, ids))

    return GradebookContext(
        categories=tuple(categories),
        course_item_id=course_item_id,
        course_item_sortorder=1,
        items=tuple(items),
        pass_fail_scale=pass_fail_scale,
        grade_letters=grade_letters,
        root_category_id=root_cat_id,
    )


def _nq_shadow_id_for(
    raw_nq: Mapping[str, Any], shadow_map: dict[str, tuple[str, str]], nq_id: str
) -> str | None:
    """Find the shadow assignment id that backs this NQ.

    shadow_map maps assignment_id → (kind, target_id). Reverse the lookup
    to find the assignment whose NQ target equals ``nq_id``.
    """
    for aid, (kind, target) in shadow_map.items():
        if kind == "new_quiz" and target == nq_id:
            return aid
    # Fall back to the NQ's own id, which is the assignment id per Canvas docs.
    nq_canvas_id = raw_nq.get("id")
    if nq_canvas_id is not None:
        return str(nq_canvas_id)
    return None


def _grade_item_shape(
    grading_type: str,
    points_possible: object,
    pass_fail_scale: PassFailScale | None,
) -> tuple[int, float, int | None]:
    """Return ``(gradetype, grademax, scaleid)`` for one grade_item row."""
    if grading_type == "pass_fail":
        # 2-option scale → grademax = n_options - 1 = 1.
        assert pass_fail_scale is not None
        return 2, 1.0, pass_fail_scale.id
    if grading_type == "not_graded":
        # Text/feedback-only: Moodle ignores the numeric value entirely.
        return 3, 0.0, None
    return 1, _coerce_float(points_possible), None


def _display_for(grading_type: str) -> int:
    """Pick the Moodle gradedisplaytype that best preserves Canvas's intent.

    ``letter_grade`` → LETTER (3): renders via grade_letters mapping.
    ``percent``      → PERCENTAGE (2): Moodle computes ``(grade - grademin)
                       / (grademax - grademin) * 100`` for display, which
                       matches Canvas's "score out of points_possible shown
                       as percent" semantics regardless of points_possible.
    Anything else    → default (0): uses the course's gradedisplaytype.
    """
    if grading_type == "letter_grade":
        return _DISPLAY_LETTER
    if grading_type == "percent":
        return _DISPLAY_PERCENT
    return _DISPLAY_DEFAULT


def _build_grade_letters(
    bundle: CourseBundle,
    refs: CourseRefs,
    ids: MoodleIdAllocator,
) -> list[GradeLetterMeta]:
    """Translate Canvas grading_standards.data into Moodle grade_letters.

    Canvas stores data as a list of ``[letter, bound]`` pairs. ``version=1``
    has ``bound`` as the MAX (descending); ``version=2`` has MIN. Moodle
    grade_letters always store ``lowerboundary`` as a percent 0..100.

    We pick the course's grading_standard_id if set; otherwise the first
    grading_standard in the bundle. Empty when no grading_standards.
    """
    import json as _json

    course = bundle.course or {}
    if not bundle.grading_standards:
        return []
    course_std_id = course.get("grading_standard_id")
    standard: dict | None = None
    for gs in bundle.grading_standards:
        if course_std_id is not None and str(gs.get("id")) == str(course_std_id):
            standard = gs
            break
    if standard is None:
        standard = bundle.grading_standards[0]

    raw_data = standard.get("data")
    if isinstance(raw_data, str):
        try:
            data = _json.loads(raw_data)
        except (ValueError, TypeError):
            return []
    else:
        data = raw_data
    if not isinstance(data, list):
        return []

    # Normalise: convert version=1 (MAX descending) to per-letter MIN (the
    # next-row's MAX, or 0 for the last). For version=2, the second element
    # is already the MIN.
    version = standard.get("version") or 1
    pairs: list[tuple[str, float]] = []
    for row in data:
        if not isinstance(row, (list, tuple)) or len(row) < 2:
            continue
        letter = str(row[0]).strip()
        try:
            bound = float(row[1])
        except (TypeError, ValueError):
            continue
        if bound <= 1.0:
            bound = bound * 100.0
        pairs.append((letter, bound))
    if not pairs:
        return []

    if version == 1:
        # Re-express as (letter, MIN_percent). Pairs are MAX descending;
        # each letter's MIN is the next row's MAX, or 0 for the lowest.
        normalised: list[tuple[str, float]] = []
        for i, (letter, _max_pct) in enumerate(pairs):
            min_pct = pairs[i + 1][1] if (i + 1) < len(pairs) else 0.0
            normalised.append((letter, min_pct))
        pairs = normalised

    out: list[GradeLetterMeta] = []
    standard_id = standard.get("id") or "default"
    # Sort by lowerboundary descending so the highest grade is sortorder 1
    # (Moodle convention).
    for i, (letter, lower) in enumerate(
        sorted(pairs, key=lambda p: -p[1])
    ):
        key = f"gradeletter:{standard_id}:{i}"
        out.append(
            GradeLetterMeta(
                id=ids.grade_letter_id(key),
                letter=letter,
                lowerboundary=lower,
            )
        )
    return out


def _round_points(value: object) -> int:
    if value is None or value == "":
        return 0
    try:
        return int(round(float(value)))  # ty: ignore[invalid-argument-type]
    except (TypeError, ValueError):
        return 0


def _coerce_float(value: object) -> float:
    if value is None or value == "":
        return 0.0
    try:
        return float(value)  # ty: ignore[invalid-argument-type]
    except (TypeError, ValueError):
        return 0.0


def _f(value: object, default: float = 0.0) -> float:
    if value is None or value == "":
        return default
    try:
        return float(value)  # ty: ignore[invalid-argument-type]
    except (TypeError, ValueError):
        return default


# ``ActivityRef`` is exported for type users.
__all__ = [
    "ActivityRef",
    "AssignGradeMeta",
    "GRADING_NUMERIC",
    "GradeCategoryMeta",
    "GradeItemMeta",
    "GradeLetterMeta",
    "GradebookContext",
    "PassFailScale",
    "build_gradebook_context",
    "compute_assign_grade_field",
]
