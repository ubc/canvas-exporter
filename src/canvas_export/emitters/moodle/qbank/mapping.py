"""Per-Canvas-qtype rendering of the Moodle question plugin XML subtree.

Returns the inner ``<plugin_qtype_<qtype>_question>`` element only;
``questions.xml.j2`` wraps it in the surrounding ``<question>`` shell.

``calculated_question`` is downgraded to ``description`` (text-only, worth
no points, no response field) so quiz length and ordering stay intact; the
cloze family (``fill_in_multiple_blanks``, ``multiple_dropdowns``) is
emitted as ``multianswer``; ``file_upload`` becomes an ``essay``
configured for file submission.

When a :class:`QuestionRewriteContext` is supplied, HTML-bearing fields
(question stem, per-question feedback, per-answer text and feedback) are
rewritten so that Canvas file URLs become ``@@PLUGINFILE@@`` tokens and
the underlying ``web_resources/`` blobs are embedded under the course
context. The collected :class:`FileRef` list is returned alongside the
rendered plugin XML so callers can fold it into ``files.xml`` and
``course/inforef.xml``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.moodle import diagnostics
from canvas_export.emitters.moodle._ids import MoodleIdAllocator
from canvas_export.emitters.moodle._plan import LinkTargets
from canvas_export.emitters.moodle._render import render
from canvas_export.emitters.moodle.files import (
    FileRef,
    ImsccFileIndex,
    rewrite_pluginfile_html,
)
from canvas_export.emitters.moodle.qbank.cloze import build_cloze
from canvas_export.model.question_data import (
    Answer,
    MalformedQuestion,
    QuestionData,
    parse_question_data,
)
from canvas_export.package.moodle_writer import MoodleBackupWriter

log = logging.getLogger(__name__)


@dataclass
class QuestionRewriteContext:
    """Shared inputs for rewriting Canvas file URLs in question payloads.

    Bundled into one object so each qtype renderer doesn't have to thread
    six positional arguments through. ``rewrite`` is a noop when ``index``
    is None — callers always invoke it and inspect the returned ``FileRef``
    list, which keeps the rewrite paths uniform whether or not an IMSCC was
    supplied.
    """

    writer: MoodleBackupWriter
    bundle: CourseBundle
    index: ImsccFileIndex | None
    ids: MoodleIdAllocator
    contextid: int
    log_label: str = "questions"
    link_targets: LinkTargets | None = None

    def rewrite(self, html: str | None, *, filearea: str, itemid: int) -> tuple[str, list[FileRef]]:
        if not html or self.index is None:
            return html or "", []
        return rewrite_pluginfile_html(
            self.writer,
            html,
            contextid=self.contextid,
            component="question",
            filearea=filearea,
            itemid=itemid,
            index=self.index,
            bundle=self.bundle,
            ids=self.ids,
            log_label=self.log_label,
            link_targets=self.link_targets,
        )


CANVAS_TO_MOODLE: dict[str, str] = {
    "multiple_choice_question": "multichoice",
    "multiple_answers_question": "multichoice",
    "true_false_question": "truefalse",
    "short_answer_question": "shortanswer",
    "essay_question": "essay",
    # file_upload becomes a Moodle essay with required attachments — there
    # is no native "file submission only" qtype, but essay's attachment
    # fields cover the use case so students can hand in files for grading.
    "file_upload_question": "essay",
    "numerical_question": "numerical",
    "matching_question": "match",
    "text_only_question": "description",
    # Cloze-family upgrades: each blank in the question text becomes a cloze
    # subquestion (SHORTANSWER for fill-in-blanks, MULTICHOICE for dropdowns).
    # If the question text has no [blank_id] tokens we fall back to
    # description so the prompt isn't lost.
    "fill_in_multiple_blanks_question": "multianswer",
    "multiple_dropdowns_question": "multianswer",
    # Calculated questions ship pre-materialised variants in the answers
    # array (each row carries answer_data: {var: val} + the computed
    # answer). Translate to Moodle's qtype_calculated dataset shape.
    "calculated_question": "calculated",
}

DOWNGRADE_TO_DESCRIPTION: set[str] = set()


def render_question(
    canvas_question_id: int | str,
    raw_qd: object,
    *,
    ids: MoodleIdAllocator,
    rewrite_ctx: QuestionRewriteContext | None = None,
) -> tuple[str, str, dict, list[FileRef]] | None:
    """Render one Canvas question into a (qtype, plugin_xml, ctx, refs) tuple.

    Returns None on parse failure (caller logs and skips). When
    ``rewrite_ctx`` is supplied, mutates HTML-bearing fields on the parsed
    :class:`QuestionData` *before* the qtype renderer reads them, so all
    rewrites land in one place and the renderers stay free of file-index
    bookkeeping. The ``refs`` list contains every embedded file produced
    along the way.
    """
    try:
        qd = parse_question_data(raw_qd)
    except MalformedQuestion as exc:
        log.warning("question %s malformed: %s; skipping", canvas_question_id, exc)
        diagnostics.record(
            "quiz_question_malformed",
            str(exc),
            question_canvas_id=str(canvas_question_id),
        )
        return None

    moodle_qtype = CANVAS_TO_MOODLE.get(qd.question_type)
    if moodle_qtype is None:
        if qd.question_type in DOWNGRADE_TO_DESCRIPTION:
            log.info(
                "question %s qtype=%s downgraded to description (no Moodle equivalent)",
                canvas_question_id,
                qd.question_type,
            )
            diagnostics.record(
                "quiz_downgrade_known_unsupported",
                f"qtype={qd.question_type}",
                question_canvas_id=str(canvas_question_id),
            )
        else:
            log.warning(
                "question %s unknown qtype=%s; downgrading to description",
                canvas_question_id,
                qd.question_type,
            )
            diagnostics.record(
                "quiz_downgrade_unknown_qtype",
                f"qtype={qd.question_type}",
                question_canvas_id=str(canvas_question_id),
            )
        moodle_qtype = "description"

    instance_id = ids.question_id(f"qinst:{canvas_question_id}")
    moodle_question_id = ids.question_id(canvas_question_id)

    refs: list[FileRef] = []
    if rewrite_ctx is not None:
        refs.extend(_rewrite_in_place(qd, moodle_question_id, canvas_question_id, ids, rewrite_ctx))

    children: list = []
    questiontext = qd.question_text

    if moodle_qtype == "multichoice":
        single = qd.question_type == "multiple_choice_question"
        plugin_xml = _render_multichoice(
            qd, instance_id, single, ids, canvas_question_id, shuffle_answers=True
        )
    elif moodle_qtype == "truefalse":
        plugin_xml = _render_truefalse(qd, instance_id, ids, canvas_question_id)
    elif moodle_qtype == "shortanswer":
        plugin_xml = _render_shortanswer(qd, instance_id, ids, canvas_question_id)
    elif moodle_qtype == "essay":
        plugin_xml = _render_essay(qd, instance_id)
    elif moodle_qtype == "numerical":
        plugin_xml = _render_numerical(qd, instance_id, ids, canvas_question_id)
    elif moodle_qtype == "match":
        plugin_xml = _render_match(qd, instance_id, ids, canvas_question_id, shuffle_answers=True)
    elif moodle_qtype == "calculated":
        calc_input = _classic_calculated_input(qd)
        if calc_input is None or not calc_input.variants:
            log.info(
                "question %s qtype=calculated_question has no variants/variables; "
                "downgrading to description",
                canvas_question_id,
            )
            diagnostics.record(
                "quiz_downgrade_calculated_no_variants",
                "missing formulas/variables/variants",
                question_canvas_id=str(canvas_question_id),
            )
            moodle_qtype = "description"
            plugin_xml = render("qbank/description.xml.j2")
        else:
            from canvas_export.emitters.moodle.qbank.calculated import (
                canvas_to_moodle_text,
                render_calculated,
            )

            variable_set = set(calc_input.variables)
            questiontext = canvas_to_moodle_text(qd.question_text, variable_set)
            plugin_xml = render_calculated(calc_input, canvas_key=str(canvas_question_id), ids=ids)
    elif moodle_qtype == "multianswer":
        cloze = build_cloze(qd, canvas_question_id, ids)
        if cloze is None:
            # No [blank_id] tokens in the prompt — fall back to description so
            # the question text is preserved instead of silently dropped.
            log.info(
                "question %s qtype=%s has no blank placeholders; falling back to description",
                canvas_question_id,
                qd.question_type,
            )
            diagnostics.record(
                "quiz_downgrade_cloze_no_blanks",
                f"qtype={qd.question_type}",
                question_canvas_id=str(canvas_question_id),
            )
            moodle_qtype = "description"
            plugin_xml = render("qbank/description.xml.j2")
        else:
            plugin_xml = render(
                "qbank/multianswer.xml.j2",
                instance_id=instance_id,
                parent_qid=moodle_question_id,
                child_qids=[c.qid for c in cloze.children],
            )
            questiontext = cloze.placeholder_text
            children = cloze.children
    else:  # description (incl. downgrades)
        plugin_xml = render("qbank/description.xml.j2")

    return (
        moodle_qtype,
        plugin_xml,
        {
            "questiontext": questiontext,
            "default_mark": qd.points_possible or 1.0,
            "extras": qd.extras,
            "children": children,
        },
        refs,
    )


def _rewrite_in_place(
    qd: QuestionData,
    moodle_question_id: int,
    canvas_question_id: int | str,
    ids: MoodleIdAllocator,
    ctx: QuestionRewriteContext,
) -> list[FileRef]:
    """Rewrite every HTML-bearing field on ``qd``, returning collected refs.

    Question-scoped fileareas (``questiontext``, ``correctfeedback`` etc.)
    use the question's Moodle id as the itemid; per-answer fileareas
    (``answer``, ``answerfeedback``) use the answer's Moodle id, which
    matches what each qtype renderer allocates via ``_ans_id``.
    """
    refs: list[FileRef] = []

    qd.question_text, r = ctx.rewrite(
        qd.question_text, filearea="questiontext", itemid=moodle_question_id
    )
    refs.extend(r)

    for field, filearea in (
        ("correct_comments", "correctfeedback"),
        ("neutral_comments", "partiallycorrectfeedback"),
        ("incorrect_comments", "incorrectfeedback"),
    ):
        original = getattr(qd, field)
        rewritten, r = ctx.rewrite(original, filearea=filearea, itemid=moodle_question_id)
        # Preserve the None vs empty-string distinction the qtype renderers rely on.
        setattr(qd, field, rewritten if original else original)
        refs.extend(r)

    for i, ans in enumerate(qd.answers):
        ans_itemid = _ans_id(ids, canvas_question_id, ans, i)
        if ans.html:
            ans.html, r = ctx.rewrite(ans.html, filearea="answer", itemid=ans_itemid)
            refs.extend(r)
        if ans.comments:
            ans.comments, r = ctx.rewrite(
                ans.comments, filearea="answerfeedback", itemid=ans_itemid
            )
            refs.extend(r)

    return refs


def _ans_id(ids: MoodleIdAllocator, qid: int | str, ans: Answer, idx: int) -> int:
    key = f"{qid}:ans:{ans.id or idx}"
    return ids.question_id(key)


def _classic_calculated_input(qd: QuestionData):
    """Translate a Classic ``calculated_question`` into ``CalculatedInput``.

    Returns ``None`` (caller downgrades to description) when the data is
    too sparse to render a usable Moodle calculated question — no
    formula declared, no variables, or no pre-materialised variants.

    Canvas Classic shape (in ``QuestionData``):
      * ``extras['formulas']`` — list of ``{formula: "a+b", text?: …}``;
        we use the first row's ``formula``.
      * ``extras['variables']`` — list of ``{name, scale, min, max}``;
        each is one Moodle wildcard.
      * ``extras['answer_tolerance']`` — default tolerance per variant.
      * ``extras['formula_decimal_places']`` — decimals for the displayed
        correct answer.
      * ``answers`` — pre-computed variants. Each ``Answer`` carries
        ``extra['answer']`` (the result for this variant) and
        ``extra['answer_data']`` (``{var: val}`` for the wildcards).
    """
    from canvas_export.emitters.moodle.qbank.calculated import (
        CalculatedInput,
        Variant,
    )

    extras = qd.extras or {}
    formulas = extras.get("formulas") or []
    variables_raw = extras.get("variables") or []
    if not formulas or not variables_raw:
        return None

    first_formula = formulas[0] if isinstance(formulas, list) else formulas
    if isinstance(first_formula, dict):
        formula_text = str(first_formula.get("formula") or "")
    else:
        formula_text = str(first_formula or "")
    if not formula_text:
        return None

    variable_names: list[str] = []
    variable_options: dict[str, str] = {}
    for v in variables_raw:
        if not isinstance(v, dict):
            continue
        name = str(v.get("name") or "").strip()
        if not name or name in variable_names:
            continue
        variable_names.append(name)
        # Canvas variables carry min/max/scale. Pre-build the Moodle
        # dataset_definitions.options string here so the renderer's
        # fallback (range derived from observed values) doesn't trump
        # the author-declared range.
        try:
            lo = float(v.get("min")) if v.get("min") is not None else None
            hi = float(v.get("max")) if v.get("max") is not None else None
            scale = int(v.get("scale") or 0)
            if lo is not None and hi is not None:
                variable_options[name] = f"uniform:{lo:.{scale}f}:{hi:.{scale}f}:{scale}"
        except TypeError, ValueError:
            pass

    variants: list[Variant] = []
    for a in qd.answers:
        ad = a.extra.get("answer_data") if isinstance(a.extra, dict) else None
        ans_value = a.extra.get("answer") if isinstance(a.extra, dict) else None
        if not isinstance(ad, dict) or ans_value is None:
            continue
        try:
            values = {str(k): float(v) for k, v in ad.items() if k in variable_names}
            answer_val = float(ans_value)
        except TypeError, ValueError:
            continue
        # Per-variant tolerance overrides default when present.
        tol_raw = a.extra.get("answer_tolerance") if isinstance(a.extra, dict) else None
        try:
            tol = float(tol_raw) if tol_raw not in (None, "") else None
        except TypeError, ValueError:
            tol = None
        variants.append(Variant(values=values, answer=answer_val, tolerance=tol))

    if not variants:
        return None

    default_tol_raw = extras.get("answer_tolerance")
    try:
        default_tol = float(default_tol_raw) if default_tol_raw not in (None, "") else 0.01
    except TypeError, ValueError:
        default_tol = 0.01
    try:
        decimals_raw = extras.get("formula_decimal_places")
        decimals = int(decimals_raw) if decimals_raw is not None else 2
    except TypeError, ValueError:
        decimals = 2

    return CalculatedInput(
        formula=formula_text,
        variables=variable_names,
        variants=variants,
        default_tolerance=default_tol,
        # Canvas tolerance is absolute (a number in the same units as the
        # answer), matching Moodle's ``2 = nominal``.
        tolerance_type=2,
        correct_answer_length=decimals,
        correct_answer_format=1,  # decimals
        variable_options=variable_options,
    )


def _render_multichoice(
    qd: QuestionData,
    instance_id: int,
    single: bool,
    ids: MoodleIdAllocator,
    qid,
    *,
    shuffle_answers: bool = True,
    wrong_fraction_override: float | None = None,
) -> str:
    # Single-choice: Canvas can put weights >0 on multiple options for partial
    # credit (e.g. 100/50/0). Preserve that as Moodle fractions normalised so
    # the top-weighted answer is 1.0.
    # Multi-select: Canvas distributes 100 across N correct options and -100/M
    # across M wrong, so "select everything" nets ~0. Mirror that: correct
    # options share 1.0 by Canvas weight; wrong options take a symmetric
    # negative fraction so selecting every wrong choice cancels one full
    # correct credit. Without this, "tick every box" earned full marks in Moodle.
    # ``wrong_fraction_override`` lets NQ AllOrNothing items pin each wrong
    # option to -1.0 so any single wrong selection caps the score at 0 —
    # the closest Moodle multichoice can get to strict all-or-nothing.
    correct = [a for a in qd.answers if a.weight > 0]
    wrong = [a for a in qd.answers if a.weight <= 0]
    correct_total = sum(a.weight for a in correct)
    max_weight = max((a.weight for a in correct), default=0.0)
    if wrong_fraction_override is not None and not single and wrong:
        wrong_fraction = wrong_fraction_override
    else:
        wrong_fraction = -1.0 / len(wrong) if (not single and wrong) else 0.0

    answers = []
    for i, a in enumerate(qd.answers):
        if single:
            fraction = (a.weight / max_weight) if (a.weight > 0 and max_weight) else 0.0
        elif a.weight > 0:
            fraction = (a.weight / correct_total) if correct_total else 0.0
        else:
            fraction = wrong_fraction
        answers.append(
            {
                "id": _ans_id(ids, qid, a, i),
                "text": a.html or a.text,
                "fraction": fraction,
                "feedback": a.comments or "",
            }
        )
    return render(
        "qbank/multichoice.xml.j2",
        instance_id=instance_id,
        single=single,
        shuffle_answers=shuffle_answers,
        answers=answers,
        correct_feedback=qd.correct_comments or "",
        partially_correct_feedback=qd.neutral_comments or "",
        incorrect_feedback=qd.incorrect_comments or "",
    )


def _render_truefalse(qd: QuestionData, instance_id: int, ids: MoodleIdAllocator, qid) -> str:
    true_ans = next((a for a in qd.answers if (a.text or "").lower() == "true"), None)
    false_ans = next((a for a in qd.answers if (a.text or "").lower() == "false"), None)
    # Fallbacks if Canvas didn't label them — assume first is "true", second "false".
    if true_ans is None and qd.answers:
        true_ans = qd.answers[0]
    if false_ans is None and len(qd.answers) > 1:
        false_ans = qd.answers[1]

    def _entry(ans: Answer | None, idx: int) -> dict:
        if ans is None:
            return {"id": ids.question_id(f"{qid}:tf:{idx}"), "fraction": 0.0, "feedback": ""}
        return {
            "id": _ans_id(ids, qid, ans, idx),
            "fraction": 1.0 if ans.weight > 0 else 0.0,
            "feedback": ans.comments or "",
        }

    return render(
        "qbank/truefalse.xml.j2",
        instance_id=instance_id,
        true_answer=_entry(true_ans, 0),
        false_answer=_entry(false_ans, 1),
    )


def _render_essay(qd: QuestionData, instance_id: int) -> str:
    # File-upload questions become an essay configured to accept (and require)
    # a file attachment. The inline editor is suppressed so students don't
    # type a response into a text field that the prompt didn't ask for.
    # Classic Canvas uses "file_upload_question"; New Quizzes uses "file-upload".
    if qd.question_type in {"file_upload_question", "file-upload"}:
        # Canvas allows multiple attachments; Moodle uses -1 to mean "unlimited"
        # on essay's <attachments>.
        return render(
            "qbank/essay.xml.j2",
            instance_id=instance_id,
            response_format="noinline",
            response_required=0,
            attachments=-1,
            attachments_required=1,
        )
    return render("qbank/essay.xml.j2", instance_id=instance_id)


def _render_shortanswer(qd: QuestionData, instance_id: int, ids: MoodleIdAllocator, qid) -> str:
    answers = []
    for i, a in enumerate(qd.answers):
        answers.append(
            {
                "id": _ans_id(ids, qid, a, i),
                "text": a.text,
                "fraction": 1.0 if a.weight > 0 else 0.0,
                "feedback": a.comments or "",
            }
        )
    return render("qbank/shortanswer.xml.j2", instance_id=instance_id, answers=answers)


def _render_numerical(qd: QuestionData, instance_id: int, ids: MoodleIdAllocator, qid) -> str:
    answers = []
    for i, a in enumerate(qd.answers):
        if a.exact is not None:
            text = str(a.exact)
            tol = a.margin or 0.0
        elif a.start is not None and a.end is not None:
            text = str((a.start + a.end) / 2.0)
            tol = abs(a.end - a.start) / 2.0
        else:
            text = a.text or "0"
            tol = 0.0
        answers.append(
            {
                "id": _ans_id(ids, qid, a, i),
                "text": text,
                "fraction": 1.0 if a.weight > 0 else 0.0,
                "feedback": a.comments or "",
                "tolerance": tol,
            }
        )
    return render("qbank/numerical.xml.j2", instance_id=instance_id, answers=answers)


def _render_match(
    qd: QuestionData,
    instance_id: int,
    ids: MoodleIdAllocator,
    qid,
    *,
    shuffle_answers: bool = True,
) -> str:
    subs = []
    for i, a in enumerate(qd.answers):
        answer_text = a.right or ""
        # qtype_match_subquestions.answertext is char(255). The template clips
        # silently; surface a warning so operators can flag pedagogically-meaningful
        # truncation (matching right-side text can be sentence-length, especially
        # in New Quizzes where it ships as rich HTML).
        if len(answer_text) > 255:
            log.warning(
                "match question %s subanswer %d clipped: %d chars > 255-char Moodle limit",
                qid,
                i,
                len(answer_text),
            )
            diagnostics.record(
                "quiz_truncation_match_distractor",
                f"{len(answer_text)}>255 chars",
                question_canvas_id=str(qid),
            )
        subs.append(
            {
                "id": _ans_id(ids, qid, a, i),
                "question_text": a.text,
                "answer_text": answer_text,
            }
        )

    # Canvas matching distractors live in extras["matching_answer_incorrect_matches"]
    # as a newline-separated string of right-hand-only options with no prompt.
    # Moodle's qtype_match represents distractors as match_subquestions rows
    # with empty <questiontext>, so a learner sees the extra dropdown option
    # but it pairs to nothing. Without this the dropdown only contains the
    # N correct values and matching becomes trivial.
    for j, distractor in enumerate(_match_distractors(qd)):
        sub_key = f"{qid}:matchdist:{j}"
        subs.append(
            {
                "id": ids.question_id(sub_key),
                "question_text": "",
                "answer_text": distractor,
            }
        )
    return render(
        "qbank/match.xml.j2",
        instance_id=instance_id,
        shuffle_answers=shuffle_answers,
        subquestions=subs,
        correct_feedback=qd.correct_comments or "",
        partially_correct_feedback=qd.neutral_comments or "",
        incorrect_feedback=qd.incorrect_comments or "",
    )


def _match_distractors(qd: QuestionData) -> list[str]:
    raw = qd.extras.get("matching_answer_incorrect_matches")
    if not raw:
        return []
    items = raw if isinstance(raw, list) else str(raw).splitlines()
    return [s.strip() for s in items if str(s).strip()]
