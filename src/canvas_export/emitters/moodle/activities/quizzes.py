"""mod_quiz emitter — Canvas Quiz → Moodle quiz activity.

Each Canvas quiz creates one course-level question category in
``questions.xml`` (handled by :mod:`canvas_export.emitters.moodle.questions`)
and a ``quiz.xml`` here that references those questions through
``<question_reference><questionbankentryid>``, the Moodle 4.x version
shape.

Two source kinds dispatch through the same emitter:

- ``canvas_kind="quiz"`` — classic Canvas quizzes from CD2's
  ``quizzes`` + ``quiz_questions`` tables.
- ``canvas_kind="new_quiz"`` — Canvas New Quizzes from the
  ``/api/quiz/v1/`` sidecar. The NQ-shadow assignment that Canvas
  auto-creates for gradebook integration is filtered out upstream in
  :mod:`canvas_export.emitters.moodle._plan` so the quiz replaces — not
  duplicates — the empty mod_assign placeholder it would otherwise produce.

When an :class:`ImsccFileIndex` is supplied, inline Canvas file URLs in
the quiz description are rewritten to ``@@PLUGINFILE@@`` and the matching
``web_resources/`` blobs are embedded under the activity's context, the
same way page bodies and assignment intros are handled.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from typing import Any

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.moodle._ids import MoodleIdAllocator
from canvas_export.emitters.moodle._plan import ActivityRef, LinkTargets
from canvas_export.emitters.moodle._refs import CourseRefs
from canvas_export.emitters.moodle._render import render
from canvas_export.emitters.moodle.activities._common import write_activity_sidecars
from canvas_export.emitters.moodle.files import (
    FileRef,
    ImsccFileIndex,
    rewrite_pluginfile_html,
)
from canvas_export.emitters.moodle.gradebook import AssignGradeMeta
from canvas_export.emitters.moodle.qbank.new_quiz_mapping import nq_item_is_graded
from canvas_export.model.question_data import MalformedQuestion, parse_question_data
from canvas_export.model.rows import QuizRow
from canvas_export.moodle_version import MoodleProfile
from canvas_export.package.moodle_writer import MoodleBackupWriter

log = logging.getLogger(__name__)

# Canvas scoring policy → Moodle grademethod (1=highest, 2=avg, 3=first, 4=last)
_GRADE_METHOD = {
    "keep_highest": 1,
    "keep_average": 2,
    "keep_first": 3,
    "keep_latest": 4,
}

# Moodle review-options bitmask windows. Each <reviewX> field is an OR of these,
# specifying when that piece of info is visible to students.
_REVIEW_DURING = 0x10000  # 65536 — during the attempt
_REVIEW_IMMEDIATE = 0x01000  # 4096  — within 2 minutes of finishing
_REVIEW_LATER_OPEN = 0x00100  # 256   — later, while the quiz is still open
_REVIEW_AFTER_CLOSE = 0x00010  # 16    — after the quiz closes

# "Show feedback after attempt" — closest match to Canvas's default behaviour.
_DEFAULT_REVIEW_ATTEMPT = _REVIEW_DURING | _REVIEW_IMMEDIATE | _REVIEW_LATER_OPEN  # 69888
_DEFAULT_REVIEW_OTHER = _REVIEW_IMMEDIATE | _REVIEW_LATER_OPEN  # 4352

# Canvas quiz_type values that should not count toward the gradebook.
_UNGRADED_QUIZ_TYPES = {"practice_quiz", "survey"}


def _quiz_review_options(raw: QuizRow) -> dict[str, int]:
    """Translate Canvas review settings to Moodle's seven review bitmasks.

    Honours:
    - ``hide_results``: ``"always"`` masks everything, ``"until_after_last_attempt"``
      restricts review to after-close (Moodle has no per-attempt-count gate).
    - ``show_correct_answers``: when ``False``, zero out ``right_answer`` only.
    - ``show_correct_answers_at``: when set, restrict ``right_answer`` to
      after-close (Moodle has no exact timed-reveal equivalent).
    """
    opts = {
        "attempt": _DEFAULT_REVIEW_ATTEMPT,
        "correctness": _DEFAULT_REVIEW_OTHER,
        "marks": _DEFAULT_REVIEW_OTHER,
        "specific_feedback": _DEFAULT_REVIEW_OTHER,
        "general_feedback": _DEFAULT_REVIEW_OTHER,
        "right_answer": _DEFAULT_REVIEW_OTHER,
        "overall_feedback": _DEFAULT_REVIEW_OTHER,
    }

    hide = (raw.get("hide_results") or "").lower()
    if hide == "always":
        return dict.fromkeys(opts, 0)
    if hide == "until_after_last_attempt":
        return dict.fromkeys(opts, _REVIEW_AFTER_CLOSE)

    if not raw.get("show_correct_answers", True):
        opts["right_answer"] = 0
    elif raw.get("show_correct_answers_at"):
        opts["right_answer"] = _REVIEW_AFTER_CLOSE

    return opts


def emit_quiz(
    writer: MoodleBackupWriter,
    bundle: CourseBundle,
    act: ActivityRef,
    profile: MoodleProfile,
    *,
    ids: MoodleIdAllocator,
    index: ImsccFileIndex | None = None,
    grade_item: AssignGradeMeta | None = None,
    rubric_data: dict | None = None,
    link_targets: LinkTargets | None = None,
) -> list[FileRef]:
    if act.canvas_kind == "new_quiz":
        refs = _emit_new_quiz(
            writer,
            bundle,
            act,
            profile,
            ids=ids,
            index=index,
            grade_item=grade_item,
            link_targets=link_targets,
        )
    else:
        refs = _emit_classic_quiz(
            writer,
            bundle,
            act,
            profile,
            ids=ids,
            index=index,
            grade_item=grade_item,
            link_targets=link_targets,
        )
    # Quizzes don't conventionally carry an advanced-grading definition in
    # Moodle, but Canvas can attach a rubric to a quiz (typically to score
    # essay questions). Surface the definition so the rubric isn't dropped
    # entirely. If no rubric, write the empty stub so Moodle's restore
    # always finds the file it expects.
    from canvas_export.emitters.moodle.grading import emit_quiz_grading

    emit_quiz_grading(writer, act, rubric_data, ids)
    return refs


def _emit_classic_quiz(
    writer: MoodleBackupWriter,
    bundle: CourseBundle,
    act: ActivityRef,
    profile: MoodleProfile,
    *,
    ids: MoodleIdAllocator,
    index: ImsccFileIndex | None = None,
    grade_item: AssignGradeMeta | None = None,
    link_targets: LinkTargets | None = None,
) -> list[FileRef]:
    found = next((q for q in bundle.quizzes if str(q["id"]) == act.canvas_id), None)
    raw: QuizRow = found if found is not None else {}
    all_questions = sorted(
        [q for q in bundle.quiz_questions if str(q.get("quiz_id")) == act.canvas_id],
        key=lambda q: (int(q.get("position") or 0), str(q.get("id"))),
    )

    # Quiz slots that point at an assessment_question id missing from the bank
    # used to dangle (questions.xml emitted no matching <question_bank_entry>).
    # Canvas's quiz_question row carries its own copy of question_data, so when
    # the AQ is absent we rescue the slot by emitting it as an inline question
    # under the quiz's own category. Mirror the same predicate in
    # ``emitters/moodle/questions.py`` so both sites agree on which slots get
    # the inline treatment vs. dropped entirely.
    aq_ids_in_bundle = {str(aq["id"]) for aq in bundle.assessment_questions if aq.get("id")}
    questions = []
    for q in all_questions:
        aq_id = q.get("assessment_question_id")
        if aq_id and str(aq_id) not in aq_ids_in_bundle:
            if q.get("question_data"):
                log.info(
                    "quiz %s slot for quiz_question %s references missing "
                    "assessment_question %s; falling back to embedded question_data",
                    act.canvas_id,
                    q.get("id"),
                    aq_id,
                )
                # Shadow-copy with aq_id cleared so ``_question_key`` keys off
                # the quiz_question id — matches the inline emit in questions.py.
                q = dict(q)
                q["assessment_question_id"] = None
            else:
                log.warning(
                    "quiz %s slot for quiz_question %s references missing "
                    "assessment_question %s and has no embedded question_data; "
                    "skipping slot",
                    act.canvas_id,
                    q.get("id"),
                    aq_id,
                )
                continue
        questions.append(q)

    # When a quiz_question pulls from a Canvas question bank (via
    # assessment_question_id), the actual <question> record lives in the
    # bank's category — emit references keyed on `aq:{aq_id}` so the qbe
    # the quiz points at matches the qbe the bank emits.
    def _question_key(q: dict):
        aq_id = q.get("assessment_question_id")
        return f"aq:{aq_id}" if aq_id else q["id"]

    # Moodle pagination is driven by each slot's <page>, not the quiz-level
    # <questionsperpage>. When Canvas had one-question-at-a-time, give each
    # slot its own page so navmethod=sequential actually has pages to lock.
    one_question_at_a_time = bool(raw.get("one_question_at_a_time"))
    question_instances = []
    sum_grades = 0.0
    for slot_index, q in enumerate(questions, start=1):
        key = _question_key(q)
        qid = ids.question_id(key)
        max_mark = _question_points(q)
        sum_grades += max_mark
        question_instances.append(
            {
                "id": ids.question_id(f"qinst:{q['id']}"),
                "page": slot_index if one_question_at_a_time else 1,
                "max_mark": max_mark,
                "qbe_id": ids.question_bank_entry_id(key),
                "question_id": qid,
            }
        )

    time_limit_min = raw.get("time_limit") or 0
    time_limit_seconds = int(time_limit_min) * 60 if time_limit_min else 0

    # Practice/survey quizzes don't count toward the gradebook in Canvas.
    # Zero out the Moodle <grade> cap so they import as ungraded.
    quiz_type = (raw.get("quiz_type") or "assignment").lower()
    if quiz_type in _UNGRADED_QUIZ_TYPES:
        graded_points = 0.0
    else:
        graded_points = float(raw.get("points_possible") or sum_grades)

    description = raw.get("description") or ""
    file_refs: list[FileRef] = []
    if index is not None and description:
        description, file_refs = rewrite_pluginfile_html(
            writer,
            description,
            contextid=act.contextid,
            component="mod_quiz",
            filearea="intro",
            itemid=0,
            index=index,
            bundle=bundle,
            ids=ids,
            log_label=act.directory,
            link_targets=link_targets,
        )

    # Canvas's ``due_at`` is the submission deadline; ``lock_at`` is the hard
    # cutoff after which attempts are rejected. Moodle's ``timeclose`` is
    # closer to ``lock_at``, but when Canvas only sets ``due_at`` (common for
    # quizzes that are due but never locked) fall back to it so the quiz
    # doesn't restore with no close time at all.
    close_at = raw.get("lock_at") or raw.get("due_at")

    _write_quiz_xml(
        writer,
        act,
        profile,
        description=description,
        unlock_at=raw.get("unlock_at"),
        lock_at=close_at,
        time_limit_seconds=time_limit_seconds,
        allowed_attempts=int(raw.get("allowed_attempts") or 1),
        grade_method=_GRADE_METHOD.get(raw.get("scoring_policy") or "keep_highest", 1),
        one_question_at_a_time=bool(raw.get("one_question_at_a_time")),
        cant_go_back=bool(raw.get("cant_go_back")),
        shuffle_answers=bool(raw.get("shuffle_answers")),
        password=raw.get("access_code") or "",
        subnet=_normalize_subnet(raw.get("ip_filter")),
        review=_quiz_review_options(raw),
        question_instances=question_instances,
        sum_grades=sum_grades,
        points_possible=graded_points,
        timemodified=raw.get("updated_at"),
        file_refs=file_refs,
        ids=ids,
        grade_item=grade_item,
    )
    return file_refs


def _random_bank_id_if_any(item: Mapping[str, Any]) -> str:
    """Return the NQ item-bank id when ``item`` is a random BankEntry pull.

    Random pulls have ``entry_type='BankEntry'`` and no inline
    ``entry.entry`` (the inline shape resolves to a specific question
    and is treated as a fixed slot in the wrapping renderer). A non-
    empty ``entry.bank_id`` identifies the bank to draw from at attempt
    time. Returns ``""`` for non-random items (fixed BankEntry, regular
    Item, Stimulus, …) so the caller's branch is a single ``if`` check.
    """
    if str(item.get("entry_type") or "") != "BankEntry":
        return ""
    entry = item.get("entry")
    if not isinstance(entry, dict):
        return ""
    if isinstance(entry.get("entry"), dict):
        return ""  # inline-resolved bank entry — fixed slot, not random
    return str(entry.get("bank_id") or "")


def _build_random_filtercondition(category_id: int) -> str:
    """Serialise the JSON filter Moodle stores in question_set_references.

    Mirrors ``mod_quiz\\local\\structure\\slot_random::set_filter_condition``:
    a single ``filters`` object whose ``category`` filter targets the
    bank's category (no subcategory expansion — banks are flat) and a
    matching ``qtagids`` filter with an empty value list. The jointypes
    are the framework defaults (``JOINTYPE_ANY = 1``) so the restore
    code path that reconstructs slot_random reads it without surprises.
    """
    payload = {
        "filters": {
            "category": {
                "jointype": 1,
                "values": [category_id],
                "filteroptions": {"includesubcategories": False},
            },
            "qtagids": {
                "jointype": 1,
                "values": [],
            },
        }
    }
    return json.dumps(payload, separators=(",", ":"), sort_keys=True)


def _normalize_subnet(raw_filter: Any) -> str:
    """Normalize Canvas's ``quizzes.ip_filter`` to Moodle's ``quiz.subnet``.

    Canvas stores one or more CIDR / IP entries separated by whitespace,
    commas, or newlines. Moodle's ``address_in_subnet`` parser expects
    comma-separated entries. Collapse whitespace and rejoin so a value
    like ``"10.0.0.0/8\\n192.168.1.0/24"`` becomes
    ``"10.0.0.0/8,192.168.1.0/24"``.
    """
    if not raw_filter:
        return ""
    parts = [p.strip() for p in str(raw_filter).replace("\n", ",").split(",")]
    return ",".join(p for p in parts if p)


def _emit_new_quiz(
    writer: MoodleBackupWriter,
    bundle: CourseBundle,
    act: ActivityRef,
    profile: MoodleProfile,
    *,
    ids: MoodleIdAllocator,
    index: ImsccFileIndex | None = None,
    grade_item: AssignGradeMeta | None = None,
    link_targets: LinkTargets | None = None,
) -> list[FileRef]:
    """Emit a New Quiz as a Moodle mod_quiz activity.

    The activity-level template is shared with the classic-quiz path; the
    questions themselves are rendered by ``emit_questions`` via the
    parallel ``new_quiz_mapping`` adapter and looked up here only to
    build the deterministic per-instance ID list the quiz references.
    """
    raw_nq: Any = next((q for q in bundle.new_quizzes if str(q.get("id")) == act.canvas_id), {})
    items = sorted(
        [i for i in bundle.new_quiz_items if str(i.get("quiz_id")) == act.canvas_id],
        key=lambda i: (int(i.get("position") or 0), str(i.get("id"))),
    )

    course_refs = CourseRefs.from_canvas(str(bundle.course.get("id")), ids)

    question_instances: list[dict[str, object]] = []
    sum_grades = 0.0
    for it in items:
        key = f"nq_item:{it.get('id')}"
        qid = ids.question_id(key)
        # Items that the question-bank mapping renders as a ``description``
        # qtype (Stimulus, unsupported interactions, rich-fill-blank without
        # scoring data, BankEntry random-pulls with no bank_id) are
        # informational only — zero out the slot max_mark and skip the
        # sum_grades accumulation so the quiz's <grade> ceiling stays
        # reachable for students.
        if not nq_item_is_graded(it):
            max_mark = 0.0
        else:
            max_mark = float(it.get("points_possible") or 1.0)
            sum_grades += max_mark

        inst: dict[str, object] = {
            "id": ids.question_id(f"qinst:{key}"),
            "page": 1,
            "max_mark": max_mark,
            "qbe_id": ids.question_bank_entry_id(key),
            "question_id": qid,
        }

        # BankEntry random pulls render as qtype=random; the slot's
        # question_instance carries a question_set_reference pointing at
        # the bank's category instead of a question_reference at a single
        # qbe. ``random_bank_category_id`` and ``random_questions_contextid``
        # tell the template to switch.
        random_bank_id = _random_bank_id_if_any(it)
        if random_bank_id:
            inst["is_random"] = True
            inst["random_bank_category_id"] = ids.question_category_id(f"nq_bank:{random_bank_id}")
            inst["random_questions_contextid"] = course_refs.course_ctxid
            inst["random_filtercondition"] = _build_random_filtercondition(
                inst["random_bank_category_id"]
            )

        question_instances.append(inst)

    description = str(raw_nq.get("instructions") or "")
    file_refs: list[FileRef] = []
    if index is not None and description:
        description, file_refs = rewrite_pluginfile_html(
            writer,
            description,
            contextid=act.contextid,
            component="mod_quiz",
            filearea="intro",
            itemid=0,
            index=index,
            bundle=bundle,
            ids=ids,
            log_label=act.directory,
            link_targets=link_targets,
        )

    time_limit_min = int(raw_nq.get("time_limit") or 0)
    time_limit_seconds = time_limit_min * 60 if time_limit_min else 0
    allowed_attempts_raw = raw_nq.get("allowed_attempts")
    allowed_attempts = int(allowed_attempts_raw) if allowed_attempts_raw is not None else 1
    scoring_policy = str(raw_nq.get("scoring_policy") or "keep_highest")
    points_possible = float(raw_nq.get("points_possible") or sum_grades)
    shuffle_answers = bool(raw_nq.get("shuffle_answers"))
    # ``one_at_a_time_type`` is a string enum (`"none"` | `"question"`),
    # not a boolean — ``bool("none")`` is truthy, which is the wrong default.
    one_at_a_time = str(raw_nq.get("one_at_a_time_type") or "none").lower() == "question"

    settings = raw_nq.get("quiz_settings") or {}
    if not isinstance(settings, dict):
        settings = {}
    # ``allow_backtracking`` only applies when one-at-a-time is on; absent /
    # null defaults to Canvas's "backtracking allowed". Translate to Moodle's
    # ``navmethod=sequential`` only when both conditions hold so we don't
    # accidentally lock down quizzes that were never paginated in Canvas.
    cant_go_back = one_at_a_time and settings.get("allow_backtracking") is False
    if settings.get("require_student_access_code"):
        password = str(settings.get("student_access_code") or "")
    else:
        password = ""

    # NQ-shadow assignments map to the same gradebook entry, so the points
    # field is the source of truth for the Moodle grade cap.
    _write_quiz_xml(
        writer,
        act,
        profile,
        description=description,
        unlock_at=raw_nq.get("unlock_at"),
        lock_at=raw_nq.get("lock_at"),
        time_limit_seconds=time_limit_seconds,
        allowed_attempts=allowed_attempts,
        grade_method=_GRADE_METHOD.get(scoring_policy, 1),
        one_question_at_a_time=one_at_a_time,
        cant_go_back=cant_go_back,
        shuffle_answers=shuffle_answers,
        password=password,
        review=_default_review_options(),
        question_instances=question_instances,
        sum_grades=sum_grades,
        points_possible=points_possible,
        timemodified=None,
        file_refs=file_refs,
        ids=ids,
        feedbacks=_nq_feedback_bands(raw_nq, points_possible, ids),
        grade_item=grade_item,
    )
    return file_refs


def _nq_feedback_bands(
    raw_nq: Any, points_possible: float, ids: MoodleIdAllocator
) -> list[dict[str, object]]:
    """Translate any NQ score-band feedback into Moodle quiz_feedback rows.

    The NQ REST shape isn't documented for top-level feedback, so this is
    defensive: walk anything truthy at ``raw_nq["feedback"]``. Supported
    shapes:

    - ``list[dict]`` — one dict per band, optional ``min`` / ``max``
      keys (as fractions 0..1 or percent 0..100) and ``text`` / ``feedback``.
    - ``dict`` — keys treated as band names, values as feedback text;
      ranges default to the full grade.
    - ``str`` — single feedback covering the whole grade range.

    Empty / missing → no bands.
    """
    raw = raw_nq.get("feedback") if isinstance(raw_nq, dict) else None
    if not raw:
        return []

    def _norm_bound(value: Any, default: float) -> float:
        if value is None:
            return default
        try:
            f = float(value)
        except TypeError, ValueError:
            return default
        # Accept either fractional (0..1) or percentage (1..100).
        if f <= 1.0:
            f = f * points_possible
        elif f <= 100.0:
            f = (f / 100.0) * points_possible
        return f

    def _row(idx: int, text: str, mingrade: float, maxgrade: float) -> dict[str, object]:
        key = f"quiz_feedback:{idx}"
        return {
            "id": ids.question_id(key),
            "feedbacktext": text,
            "feedbacktextformat": 1,
            "mingrade": mingrade,
            "maxgrade": maxgrade,
        }

    rows: list[dict[str, object]] = []
    if isinstance(raw, str):
        rows.append(_row(0, raw, 0.0, points_possible))
        return rows
    if isinstance(raw, dict):
        for i, (_label, text) in enumerate(raw.items()):
            if not text:
                continue
            rows.append(_row(i, str(text), 0.0, points_possible))
        return rows
    if isinstance(raw, list):
        for i, raw_band in enumerate(raw):
            if not isinstance(raw_band, dict):
                continue
            band: Any = raw_band
            text = band.get("text") or band.get("feedback") or band.get("comment")
            if not text:
                continue
            mn = _norm_bound(band.get("min") or band.get("min_grade"), 0.0)
            mx = _norm_bound(band.get("max") or band.get("max_grade"), points_possible)
            rows.append(_row(i, str(text), mn, mx))
        return rows
    return []


def _write_quiz_xml(
    writer: MoodleBackupWriter,
    act: ActivityRef,
    profile: MoodleProfile,
    *,
    description: str,
    unlock_at: Any,
    lock_at: Any,
    time_limit_seconds: int,
    allowed_attempts: int,
    grade_method: int,
    one_question_at_a_time: bool,
    cant_go_back: bool,
    shuffle_answers: bool,
    password: str,
    subnet: str = "",
    review: dict[str, int],
    question_instances: list[dict[str, object]],
    sum_grades: float,
    points_possible: float,
    timemodified: Any,
    file_refs: list[FileRef],
    ids: MoodleIdAllocator,
    feedbacks: list[dict[str, object]] | None = None,
    grade_item: AssignGradeMeta | None = None,
) -> None:
    writer.write_text(
        f"{act.directory}/quiz.xml",
        render(
            "activities/quiz.xml.j2",
            act=act,
            description=description,
            unlock_at=unlock_at,
            lock_at=lock_at,
            time_limit_seconds=time_limit_seconds,
            allowed_attempts=allowed_attempts,
            grade_method=grade_method,
            one_question_at_a_time=one_question_at_a_time,
            cant_go_back=cant_go_back,
            shuffle_answers=shuffle_answers,
            password=password,
            subnet=subnet,
            review=review,
            question_instances=question_instances,
            sum_grades=sum_grades,
            points_possible=points_possible,
            timemodified=timemodified,
            quiz_section_id=ids.quiz_section_id(act.canvas_id or str(act.cmid)),
            feedbacks=feedbacks or [],
        ),
    )
    write_activity_sidecars(
        writer,
        act,
        profile,
        grade_item=grade_item,
        file_ids=[ref.file_id for ref in file_refs] or None,
    )


def _default_review_options() -> dict[str, int]:
    return {
        "attempt": _DEFAULT_REVIEW_ATTEMPT,
        "correctness": _DEFAULT_REVIEW_OTHER,
        "marks": _DEFAULT_REVIEW_OTHER,
        "specific_feedback": _DEFAULT_REVIEW_OTHER,
        "general_feedback": _DEFAULT_REVIEW_OTHER,
        "right_answer": _DEFAULT_REVIEW_OTHER,
        "overall_feedback": _DEFAULT_REVIEW_OTHER,
    }


def _question_points(q: dict) -> float:
    """Best-effort point extraction from question_data.points_possible.

    Routes through :func:`parse_question_data` so double-encoded CD2 rows
    unwrap correctly — same parser the question-bank emitter uses.
    """
    raw_qd = q.get("question_data")
    if raw_qd is None:
        return 1.0
    try:
        qd = parse_question_data(raw_qd)
    except MalformedQuestion:
        return 1.0
    # text_only_question is Canvas's divider/header — legitimately 0 points,
    # maps to Moodle's `description` qtype which is non-gradable by design.
    # Falling back to 1.0 here inflates <sumgrades> past <grade>.
    if qd.question_type == "text_only_question":
        return 0.0
    # parse_question_data returns 0.0 when points_possible is missing/empty;
    # treat that as the "unknown" case and fall back to 1.0 to avoid dropping
    # otherwise-valid questions out of the quiz total.
    return qd.points_possible or 1.0
