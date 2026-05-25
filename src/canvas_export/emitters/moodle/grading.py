"""Advanced grading emission inside ``activities/<mod>_<cmid>/grading.xml``.

Canvas's Rubric maps to one of two Moodle advanced-grading methods:

- ``gradingform_rubric`` (default) — fixed per-criterion levels with
  scores. Used when Canvas's rubric has discrete ratings and the author
  isn't using free-form comments or range scoring.
- ``gradingform_guide`` — per-criterion max-score with free-form grader
  comments. Used when Canvas's rubric is
  ``free_form_criterion_comments=True`` OR any criterion has
  ``criterion_use_range=True`` (since ``gradingform_rubric`` only supports
  fixed-point levels, not sliders).

``rubric_associations.use_for_grading=False`` keeps the rubric definition
in the backup but marks it draft (``status=10``) so it doesn't drive the
grading method. ``hide_points``/``hide_score_total`` flow into the
per-association ``<options>`` JSON.

Quiz-attached rubrics: in CD2, Canvas exposes them as
``association_type="Assignment"`` with ``association_id`` = the quiz's
shadow assignment id. The planner suppresses the shadow assignment so we
re-key the rubric to the surviving quiz id so ``emit_quiz_grading`` can
pick it up.
"""

from __future__ import annotations

from typing import Any

from canvas_export.emitters.moodle._ids import MoodleIdAllocator
from canvas_export.emitters.moodle._plan import ActivityRef
from canvas_export.emitters.moodle._render import render
from canvas_export.emitters.shadow import build_shadow_assignment_map
from canvas_export.package.moodle_writer import MoodleBackupWriter

# Default options Moodle ships for every gradingform_rubric definition.
# Source: grade/grading/form/rubric/lib.php::get_default_options() (v4.5.11).
# Some Moodle versions reject a definition with missing options keys, so we
# render the full set even when no rubric is associated.
_DEFAULT_RUBRIC_OPTIONS = {
    "alwaysshowdefinition": 1,
    "showdescriptionteacher": 1,
    "showdescriptionstudent": 1,
    "showscoreteacher": 1,
    "showscorestudent": 1,
    "enableremarks": 1,
    "showremarksstudent": 1,
    "sortlevelsasc": 1,
    "lockzeropoints": 1,
}

# Default options for gradingform_guide. These are DIFFERENT keys from rubric
# — emitting rubric keys into a guide definition makes Moodle's guide plugin
# call get_string() on identifiers that only exist in the rubric plugin,
# producing eight "Invalid get_string()" notices on every preview/edit page.
# Source: grade/grading/form/guide/lib.php::get_default_options() (v4.5.11):
#   array('alwaysshowdefinition' => 1, 'showmarkspercriterionstudents' => 1)
_DEFAULT_GUIDE_OPTIONS = {
    "alwaysshowdefinition": 1,
    "showmarkspercriterionstudents": 1,
}

# Status flags from Moodle's grade/grading/form/lib.php.
_STATUS_DRAFT = 10
_STATUS_READY = 20


def emit_assign_grading(
    writer: MoodleBackupWriter,
    act: ActivityRef,
    rubric_data: dict | None,
    ids: MoodleIdAllocator,
) -> None:
    """Emit grading.xml for one assign or quiz activity.

    ``rubric_data`` is the entry produced by :func:`build_rubric_index`
    (None when the activity has no rubric association).
    """
    area_id = ids.grading_area_id(act.canvas_id or str(act.cmid))

    if not rubric_data:
        writer.write_text(
            f"{act.directory}/grading.xml",
            render(
                "activities/grading.xml.j2",
                area_id=area_id,
                method=None,
                rubric=None,
                guide=None,
                rubric_options=_DEFAULT_RUBRIC_OPTIONS,
                guide_options=_DEFAULT_GUIDE_OPTIONS,
            ),
        )
        return

    use_for_grading = bool(rubric_data.get("use_for_grading", True))
    free_form = bool(rubric_data.get("free_form_criterion_comments"))
    has_range = any(
        bool(c.get("criterion_use_range")) for c in (rubric_data.get("criteria") or [])
    )
    method = "guide" if (free_form or has_range) else "rubric"
    status = _STATUS_READY if use_for_grading else _STATUS_DRAFT

    rubric_ctx: dict | None = None
    guide_ctx: dict | None = None
    common = {
        "definition_id": ids.grading_definition_id(rubric_data["id"]),
        "name": rubric_data.get("title") or f"Rubric {rubric_data['id']}",
        "description": "",
        "status": status,
        "timecreated": rubric_data.get("created_at"),
        "timemodified": rubric_data.get("updated_at"),
    }

    if method == "rubric":
        rubric_ctx = {**common, "criteria": _criteria(rubric_data, ids)}
    else:
        guide_ctx = {**common, "criteria": _guide_criteria(rubric_data, ids)}

    writer.write_text(
        f"{act.directory}/grading.xml",
        render(
            "activities/grading.xml.j2",
            area_id=area_id,
            method=method if use_for_grading else None,
            rubric=rubric_ctx,
            guide=guide_ctx,
            rubric_options=_build_rubric_options(rubric_data),
            guide_options=_build_guide_options(rubric_data),
        ),
    )


# emit_quiz_grading is an alias used by the quiz emitter when a rubric is
# attached. Same machinery; just clearer at call sites.
emit_quiz_grading = emit_assign_grading


def _combine_short_and_long(short: Any, long: Any) -> str:
    """Canvas rubric criteria and ratings carry both ``description`` (a short
    label like ``"Good"``) and ``long_description`` (the actual prose, e.g.
    ``"There are no errors when the program is run"``). Moodle's rubric XML
    has only a single text field per criterion / level, so combine both into
    one string (short first, long below) to preserve all the rubric text."""
    s = (short or "").strip() if isinstance(short, str) else ""
    long_value = long if isinstance(long, str) else ""
    long_stripped = long_value.strip()
    if s and long_stripped:
        return f"{s}\n{long_value}"
    return s or long_value


def _criteria(rubric_data: dict, ids: MoodleIdAllocator) -> list[dict]:
    out: list[dict] = []
    raw_criteria = rubric_data.get("criteria") or []
    for crit in raw_criteria:
        crit_id_key = f"{rubric_data['id']}:{crit.get('id') or crit.get('description')}"
        levels: list[dict] = []
        for rating in crit.get("ratings") or []:
            level_key = f"{crit_id_key}:{rating.get('id') or rating.get('description')}"
            levels.append(
                {
                    "id": ids.rubric_level_id(level_key),
                    "score": float(rating.get("points") or 0),
                    "definition": _combine_short_and_long(
                        rating.get("description"), rating.get("long_description")
                    ),
                }
            )
        out.append(
            {
                "id": ids.rubric_criterion_id(crit_id_key),
                "description": _combine_short_and_long(
                    crit.get("description"), crit.get("long_description")
                ),
                "levels": levels,
            }
        )
    return out


def _guide_criteria(rubric_data: dict, ids: MoodleIdAllocator) -> list[dict]:
    """For gradingform_guide: per-criterion description + maxscore."""
    out: list[dict] = []
    raw_criteria = rubric_data.get("criteria") or []
    for crit in raw_criteria:
        crit_id_key = f"{rubric_data['id']}:{crit.get('id') or crit.get('description')}"
        # max-score: prefer crit.points if set, else max of ratings.
        max_score = crit.get("points")
        if max_score is None:
            ratings = crit.get("ratings") or []
            max_score = max((float(r.get("points") or 0) for r in ratings), default=0.0)
        out.append(
            {
                "id": ids.rubric_criterion_id(crit_id_key),
                "shortname": (crit.get("description") or "")[:255],
                "description": crit.get("long_description") or crit.get("description") or "",
                "descriptionmarkers": "",
                "maxscore": float(max_score or 0),
            }
        )
    return out


def _build_rubric_options(rubric_data: dict) -> dict[str, int]:
    """Merge defaults with per-association hide_points / hide_score_total."""
    options = dict(_DEFAULT_RUBRIC_OPTIONS)
    if rubric_data.get("hide_points"):
        options["showscorestudent"] = 0
    if rubric_data.get("hide_score_total"):
        # No exact Moodle equivalent; suppressing the student's score display
        # is the closest semantic match.
        options["showscorestudent"] = 0
    return options


def _build_guide_options(rubric_data: dict) -> dict[str, int]:
    """Merge gradingform_guide defaults with per-association hide flags.

    Guide has fewer knobs than rubric. ``hide_points`` flips
    ``showmarkspercriterionstudents`` to 0 (the closest equivalent — students
    no longer see per-criterion max marks). ``hide_score_total`` has no
    Moodle guide equivalent: the per-criterion marks are still the only
    student-visible scoring, and Moodle's gradebook score is independent of
    the guide definition's options.
    """
    options = dict(_DEFAULT_GUIDE_OPTIONS)
    if rubric_data.get("hide_points"):
        options["showmarkspercriterionstudents"] = 0
    return options


def build_rubric_index(
    rubrics: list[dict],
    rubric_associations: list[dict],
    *,
    bundle: Any = None,
) -> dict[str, dict]:
    """Index parsed rubric data by destination activity canvas id.

    Returns ``{activity_canvas_id_str: {...}}``. For most rubrics the key is
    the Canvas assignment id. For quiz rubrics (Canvas attaches them to the
    quiz's shadow assignment), we follow the shadow_map and re-key to the
    underlying quiz/new_quiz id so :func:`emit_quiz_grading` can pick them up.
    """
    from canvas_export.model.course import Rubric

    by_id = {str(r["id"]): Rubric(r) for r in rubrics}
    shadow_map = build_shadow_assignment_map(bundle) if bundle is not None else {}

    out: dict[str, dict] = {}
    for assoc in rubric_associations:
        if (assoc.get("association_type") or "").lower() != "assignment":
            continue
        rid = str(assoc.get("rubric_id"))
        aid = str(assoc.get("association_id"))
        rubric = by_id.get(rid)
        if rubric is None:
            continue
        # If the association points at a shadow assignment, route to the
        # surviving activity (quiz, new_quiz, or graded discussion).
        target_kind = "assignment"
        target_id = aid
        shadow = shadow_map.get(aid)
        if shadow is not None:
            target_kind, target_id = shadow
        out[target_id] = {
            "id": rubric.id,
            "title": rubric.title,
            "criteria": rubric.criteria,
            "use_for_grading": assoc.get("use_for_grading", True),
            "hide_points": assoc.get("hide_points", False),
            "hide_score_total": rubric.raw.get("hide_score_total")
            or assoc.get("hide_score_total"),
            "free_form_criterion_comments": rubric.raw.get(
                "free_form_criterion_comments", False
            ),
            "target_kind": target_kind,
            "created_at": assoc.get("created_at") or rubric.raw.get("created_at"),
            "updated_at": assoc.get("updated_at") or rubric.raw.get("updated_at"),
        }
    return out
