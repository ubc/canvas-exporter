"""Per-NQ-interaction rendering of the Moodle question plugin XML subtree.

Parallel to :mod:`canvas_export.emitters.moodle.qbank.mapping`, but adapted
to the New Quizzes (Quiz LTI / Quizzes.Next) data shape returned by
Canvas's ``/api/quiz/v1/`` API. Instead of CD2's flat ``question_data``
blob, each NQ item carries an ``entry`` object whose
``interaction_type_slug`` selects a per-type ``interaction_data`` /
``scoring_data`` shape.

Strategy: translate each NQ entry into a :class:`QuestionData` plus
:class:`Answer` list (the same intermediate the classic-quiz renderers
read off), then call the existing per-qtype renderers in
``qbank.mapping`` so the Jinja templates, ID allocation, and
``@@PLUGINFILE@@`` rewrites stay shared. The translation is best-effort:
unknown or under-specified interactions downgrade to ``description`` —
the prompt is preserved but it's worth no points and accepts no response,
matching the classic-quiz convention for unsupported types.

Interaction types covered natively in v1:

- ``choice`` (single-answer)         → ``multichoice`` (single=True)
- ``choice`` (multi-answer)          → ``multichoice`` (single=False)
- ``multi-answer``                   → ``multichoice`` (single=False)
- ``true-false``                     → ``truefalse``
- ``essay``                          → ``essay``
- ``matching``                       → ``match``
- ``numeric``                        → ``numerical``
- ``rich-fill-blank``                → ``shortanswer`` (single open-entry blank)
                                       or ``multianswer`` cloze with SHORTANSWER
                                       and MULTICHOICE children (mixed
                                       open-entry / dropdown / wordbank blanks)
- ``file-upload``                    → ``essay`` (attachments enabled, inline editor suppressed)
- ``categorization``                 → ``match`` (each distractor → subquestion, each
                                       category → answer; loses the drag UX and the
                                       all-or-nothing score semantic but preserves the
                                       per-item knowledge test)
- ``ordering``                       → ``qtype_ordering`` (one ``<answer>`` per
                                       item, ``fraction`` = correct position;
                                       ``gradingtype=-1`` GRADING_ALL_OR_NOTHING
                                       matches NQ's ``DeepEquals`` scoring.
                                       Available in Moodle 4.5+ core; older
                                       targets would need a match-based fallback.)
- ``formula``                        → ``calculated`` (formula + variables +
                                       pre-materialised ``generated_solutions`` →
                                       Moodle answer + dataset_definitions +
                                       dataset_items + question_calculated)

Everything else (``hot-spot``, ``stimulus``) downgrades to ``description``.
``BankEntry`` randomized references render as ``qtype=random`` with a
``<question_set_reference>`` targeting the bank's category (handled
above in the dispatch).
"""

from __future__ import annotations

import html
import logging
import math
import re
from typing import Any, cast

from canvas_export.emitters.moodle import diagnostics
from canvas_export.emitters.moodle._ids import MoodleIdAllocator
from canvas_export.emitters.moodle._render import render
from canvas_export.emitters.moodle.files import FileRef
from canvas_export.emitters.moodle.qbank.calculated import (
    CalculatedInput,
    Variant,
    canvas_to_moodle_text,
    render_calculated,
)
from canvas_export.emitters.moodle.qbank.cloze import (
    ClozeBuild,
    ClozeChild,
    _child_multichoice_plugin,
    _child_shortanswer_plugin,
    _multichoice_fragment,
    _shortanswer_fragment,
)
from canvas_export.emitters.moodle.qbank.mapping import (
    QuestionRewriteContext,
    _render_essay,
    _render_match,
    _render_multichoice,
    _render_numerical,
    _render_shortanswer,
    _render_truefalse,
)
from canvas_export.model.new_quiz import (
    NewQuizItemBankItemRow,
    NewQuizItemBankRow,
    NewQuizItemRow,
)
from canvas_export.model.question_data import Answer, QuestionData

log = logging.getLogger(__name__)


# Each native handler receives the parsed NQ entry, the synthesised
# QuestionData, and the renderer-shaped params; it must return a Moodle
# qtype string. Plugin XML is rendered via the existing per-qtype helpers
# in qbank.mapping so the templates and ID conventions stay shared.


def render_new_quiz_item(
    item: NewQuizItemRow | NewQuizItemBankItemRow,
    *,
    canvas_key: str,
    ids: MoodleIdAllocator,
    rewrite_ctx: QuestionRewriteContext | None = None,
    item_bank_titles: dict[str, str] | None = None,
) -> tuple[str, str, dict, list[FileRef]] | None:
    """Render one NQ item to a ``(qtype, plugin_xml, ctx, refs)`` tuple.

    ``canvas_key`` is the deterministic id-allocator key (e.g.
    ``"nq_item:<id>"`` for in-quiz items or
    ``"nq_bank_item:<bank>:<id>"`` for bank items). Used by sub-allocators
    like per-answer ids so two renders of the same item produce the same
    Moodle ids across runs.

    Returns ``None`` when the item entry can't be parsed (caller logs and
    skips).
    """
    entry_type = item.get("entry_type") or "Item"
    entry = item.get("entry")
    points = _f(item.get("points_possible"), 1.0) or 1.0

    if entry_type == "BankEntry":
        # Canvas resolves BankEntry inline: ``item.entry`` is a
        # BankEntryItem whose ``entry`` field holds the actual
        # QuestionItem / StimulusItem. Unwrap one level and re-enter
        # this function with a synthetic top-level item so the existing
        # Item / Stimulus branches do the work. Keep the OUTER item's
        # points_possible — it's the quiz slot's weight, which can
        # differ from the inner item's own points.
        #
        # The ``properties.sample_num`` (random-pick-N-from-bank) shape
        # documented in Canvas's REST API has no embedded ``entry.entry``
        # and lands in the fallback below; not handled in v1 — the right
        # Moodle target is qtype="random" referencing the per-bank
        # category already emitted by emit_questions, but that's a
        # separate feature.
        inner = item.get("entry") if isinstance(item.get("entry"), dict) else {}
        inner_entry = inner.get("entry") if isinstance(inner, dict) else None
        if isinstance(inner_entry, dict):
            synthetic: dict[str, Any] = {
                "id": item.get("id"),
                "points_possible": item.get("points_possible"),
                "entry_type": (inner.get("entry_type") if isinstance(inner, dict) else None)
                or "Item",
                "entry": inner_entry,
            }
            return render_new_quiz_item(
                cast(NewQuizItemRow, synthetic),
                canvas_key=canvas_key,
                ids=ids,
                rewrite_ctx=rewrite_ctx,
                item_bank_titles=item_bank_titles,
            )
        bank_id = str((inner.get("bank_id") if isinstance(inner, dict) else "") or "")
        bank_title = (
            (item_bank_titles or {}).get(bank_id)
            or (str(inner.get("title")) if isinstance(inner, dict) and inner.get("title") else None)
            or (f"Bank {bank_id}" if bank_id else "unknown bank")
        )
        # Without a known bank id we have nowhere to point a set_reference,
        # so fall back to the legacy description placeholder.
        if not bank_id:
            diagnostics.record(
                "quiz_downgrade_nq_bank_entry_random_no_bank",
                "no bank_id on BankEntry",
                question_canvas_id=str(item.get("id") or ""),
            )
            ctx = {
                "questiontext": f"<p>[Randomized question from bank: {bank_title}]</p>",
                "default_mark": points,
                "extras": {},
                "children": [],
            }
            return "description", render("qbank/description.xml.j2"), ctx, []

        # Real random pull: emit a ``qtype=random`` question record. The
        # slot's question_instance carries the question_set_reference that
        # actually points at the bank's question_category at attempt time
        # — wired up in activities/quizzes.py via ``random_bank_id`` in
        # the question_instance dict.
        ctx = {
            "questiontext": "",
            "default_mark": points,
            "extras": {"random_bank_id": bank_id, "random_bank_title": bank_title},
            "children": [],
            "name": f"Random ({bank_title})",
        }
        return "random", render("qbank/random.xml.j2"), ctx, []

    if not isinstance(entry, dict):
        log.warning("nq item %s has no entry payload; skipping", item.get("id"))
        return None

    if entry_type == "Stimulus":
        # Shared prompt for adjacent items. Render as a description so the
        # stimulus body is preserved in the question bank ordering. Canvas's
        # StimulusItem shape has three independent rich-text fields
        # (title / instructions / body) — concatenate so none are dropped.
        # `stem` is kept as a body fallback for legacy/abbreviated payloads.
        title = str(entry.get("title") or "")
        instructions = str(entry.get("instructions") or "")
        body = str(entry.get("body") or entry.get("stem") or "")
        parts: list[str] = []
        if title:
            parts.append(f"<h4>{html.escape(title)}</h4>")
        if instructions:
            parts.append(
                instructions if "<" in instructions else f"<p>{html.escape(instructions)}</p>"
            )
        if body:
            parts.append(body if "<" in body else f"<p>{html.escape(body)}</p>")
        stem = "\n".join(parts)
        stem, stem_refs = _rewrite_stem(stem, canvas_key, ids, rewrite_ctx)
        ctx = {"questiontext": stem, "default_mark": 0.0, "extras": {}, "children": []}
        return "description", render("qbank/description.xml.j2"), ctx, list(stem_refs)

    interaction = str(entry.get("interaction_type_slug") or "").lower()
    stem = str(entry.get("stem") or entry.get("item_body") or "")
    stem, stem_refs = _rewrite_stem(stem, canvas_key, ids, rewrite_ctx)
    feedback = entry.get("feedback") or {}
    qd = QuestionData(
        question_type=interaction or "unknown",
        question_text=stem,
        points_possible=points,
        answers=[],
        correct_comments=_str_or_none(feedback.get("correct")),
        neutral_comments=_str_or_none(feedback.get("neutral")),
        incorrect_comments=_str_or_none(feedback.get("incorrect")),
        extras={},
    )

    instance_id = ids.question_id(f"qinst:{canvas_key}")
    refs: list[FileRef] = list(stem_refs)
    children: list[ClozeChild] = []

    if interaction == "choice":
        single = _is_single_choice(entry)
        qd.answers = _choice_answers(entry, canvas_key, ids, rewrite_ctx, refs)
        wrong_override = _all_or_nothing_wrong_override(entry, single, item)
        plugin_xml = _render_multichoice(
            qd,
            instance_id,
            single,
            ids,
            canvas_key,
            wrong_fraction_override=wrong_override,
        )
        qtype = "multichoice"
    elif interaction == "multi-answer":
        # NQ multi-answer is structurally identical to a multi-select
        # ``choice`` item (PartialScore/AllOrNothing): same choices array,
        # same scoring_data.value list-of-correct-ids shape. Always
        # multi-select by definition.
        qd.answers = _choice_answers(entry, canvas_key, ids, rewrite_ctx, refs)
        wrong_override = _all_or_nothing_wrong_override(entry, single=False, item=item)
        plugin_xml = _render_multichoice(
            qd,
            instance_id,
            False,
            ids,
            canvas_key,
            wrong_fraction_override=wrong_override,
        )
        qtype = "multichoice"
    elif interaction == "true-false":
        qd.answers = _true_false_answers(entry, canvas_key, ids)
        plugin_xml = _render_truefalse(qd, instance_id, ids, canvas_key)
        qtype = "truefalse"
    elif interaction == "essay":
        plugin_xml = _render_essay(qd, instance_id)
        qtype = "essay"
    elif interaction == "matching":
        qd.answers = _matching_answers(entry, canvas_key, ids)
        plugin_xml = _render_match(qd, instance_id, ids, canvas_key)
        qtype = "match"
    elif interaction == "categorization":
        qd.answers = _categorization_answers(entry)
        if qd.answers:
            # NQ scores categorization all-or-nothing per item; Moodle match
            # scores per pair. Record the degradation so it surfaces in the
            # audit log alongside other quiz_downgrade_* entries.
            diagnostics.record(
                "quiz_downgrade_nq_categorization_to_match",
                "all-or-nothing → per-pair scoring",
                question_canvas_id=str(item.get("id") or ""),
            )
            plugin_xml = _render_match(qd, instance_id, ids, canvas_key)
            qtype = "match"
        else:
            log.info(
                "nq item %s interaction='categorization' has no scorable "
                "distractor→category mapping; downgrading to description",
                item.get("id"),
            )
            diagnostics.record(
                "quiz_downgrade_nq_categorization_no_scoring",
                "missing scoring_data",
                question_canvas_id=str(item.get("id") or ""),
            )
            plugin_xml = render("qbank/description.xml.j2")
            qtype = "description"
    elif interaction == "file-upload":
        # Set question_type so _render_essay's file-attachment branch triggers.
        qd.question_type = "file-upload"
        plugin_xml = _render_essay(qd, instance_id)
        qtype = "essay"
    elif interaction == "ordering":
        ordering_items = _ordering_items(entry)
        if ordering_items:
            # NQ ordering uses DeepEquals scoring (full order must match).
            # qtype_ordering's GRADING_ALL_OR_NOTHING (-1) is the native
            # equivalent — pinned in the template.
            qd.answers = []  # consumed via _render_ordering below
            # Author-supplied scale labels (e.g. "youngest → oldest") have
            # no direct slot in qtype_ordering options; surface them in
            # the stem instead so direction is preserved.
            aug = _ordering_stem_augmentation(entry)
            if aug:
                qd.question_text = qd.question_text + aug
            plugin_xml = _render_ordering(ordering_items, instance_id, ids, canvas_key)
            qtype = "ordering"
        else:
            log.info(
                "nq item %s interaction='ordering' has no scoring_data; downgrading to description",
                item.get("id"),
            )
            diagnostics.record(
                "quiz_downgrade_nq_ordering_no_scoring",
                "missing scoring_data",
                question_canvas_id=str(item.get("id") or ""),
            )
            plugin_xml = render("qbank/description.xml.j2")
            qtype = "description"
    elif interaction == "formula":
        calc_input = _nq_formula_input(entry)
        if calc_input is None or not calc_input.variants:
            log.info(
                "nq item %s interaction='formula' has no usable scoring data; "
                "downgrading to description",
                item.get("id"),
            )
            diagnostics.record(
                "quiz_downgrade_nq_formula_no_scoring",
                "missing formula/variables/generated_solutions",
                question_canvas_id=str(item.get("id") or ""),
            )
            plugin_xml = render("qbank/description.xml.j2")
            qtype = "description"
        else:
            variable_set = set(calc_input.variables)
            qd.question_text = canvas_to_moodle_text(qd.question_text, variable_set)
            plugin_xml = render_calculated(calc_input, canvas_key=canvas_key, ids=ids)
            qtype = "calculated"
    elif interaction == "numeric":
        qd.answers = _numeric_answers(entry, canvas_key, ids)
        plugin_xml = _render_numerical(qd, instance_id, ids, canvas_key)
        qtype = "numerical"
    elif interaction == "rich-fill-blank":
        cloze = _build_rich_fill_blank_cloze(entry, canvas_key, qd.question_text, ids)
        if cloze is not None:
            qd.question_text = cloze.placeholder_text
            children = cloze.children
            plugin_xml = render(
                "qbank/multianswer.xml.j2",
                instance_id=instance_id,
                parent_qid=ids.question_id(canvas_key),
                child_qids=[c.qid for c in cloze.children],
            )
            qtype = "multianswer"
        else:
            answers = _rich_fill_blank_answers(entry, canvas_key, ids)
            if answers:
                qd.answers = answers
                plugin_xml = _render_shortanswer(qd, instance_id, ids, canvas_key)
                qtype = "shortanswer"
            else:
                log.info(
                    "nq item %s interaction=rich-fill-blank has no openEntry accepted "
                    "values; downgrading to description",
                    item.get("id"),
                )
                diagnostics.record(
                    "quiz_downgrade_nq_rich_fill_blank_no_open_entry",
                    "no scoring data",
                    question_canvas_id=str(item.get("id") or ""),
                )
                plugin_xml = render("qbank/description.xml.j2")
                qtype = "description"
    else:
        log.info(
            "nq item %s interaction=%r has no Moodle equivalent; downgrading to description",
            item.get("id"),
            interaction,
        )
        diagnostics.record(
            "quiz_downgrade_nq_unsupported_interaction",
            f"interaction={interaction}",
            question_canvas_id=str(item.get("id") or ""),
        )
        plugin_xml = render("qbank/description.xml.j2")
        qtype = "description"

    ctx = {
        "questiontext": qd.question_text,
        "default_mark": qd.points_possible or 1.0,
        "extras": {},
        "children": children,
    }
    return qtype, plugin_xml, ctx, refs


# ---------------------------------------------------------------------------
# Per-interaction adapters: NQ entry → list[Answer]
# ---------------------------------------------------------------------------


def _is_single_choice(entry: dict[str, Any]) -> bool:
    """True when the item is authored as single-choice (radio), not multi-select.

    NQ's ``scoring_algorithm`` is the authoritative signal: ``Equivalence``
    and ``VaryPointsByAnswer`` are both single-select radios — the
    distinction is whether non-top options earn partial credit. Multi-
    select uses ``PartialDeep`` / ``AllOrNothing`` / ``PartialScore``
    (even when only one option happens to be correct). Falling back to
    counting correct ids (the legacy v1 heuristic) misclassified
    "checkbox with one correct answer" as a radio.
    """
    algo = str(entry.get("scoring_algorithm") or "").strip().lower()
    if algo:
        return algo in {
            "equivalence",
            "matchonecorrectanswer",
            "exactmatch",
            "varypointsbyanswer",
        }
    scoring = entry.get("scoring_data") or {}
    value = scoring.get("value")
    if isinstance(value, list):
        return len(value) <= 1
    return True


def _choice_answers(
    entry: dict[str, Any],
    canvas_key: str,
    ids: MoodleIdAllocator,
    rewrite_ctx: QuestionRewriteContext | None,
    refs: list[FileRef],
) -> list[Answer]:
    interaction = entry.get("interaction_data") or {}
    choices = interaction.get("choices") or []
    scoring = entry.get("scoring_data") or {}
    algo = str(entry.get("scoring_algorithm") or "").strip().lower()

    # VaryPointsByAnswer is single-choice with per-option weights. The
    # canonical shape carries scoring_data.values (plural) — a list of
    # {value: choice_id, points: number}. The top correct id is also
    # mirrored in scoring_data.value (singular). Per-option weights take
    # priority when present so partial-credit options aren't flattened to
    # 0/100. _render_multichoice normalises by max weight so any positive
    # scale is fine.
    per_choice_weight: dict[str, float] | None = None
    if algo == "varypointsbyanswer":
        values_list = scoring.get("values")
        if isinstance(values_list, list):
            per_choice_weight = {}
            for row in values_list:
                if not isinstance(row, dict):
                    continue
                cid = str(row.get("value") or "")
                if not cid:
                    continue
                per_choice_weight[cid] = _f(row.get("points"), 0.0)
            if not per_choice_weight:
                per_choice_weight = None

    raw_correct = scoring.get("value")
    correct_ids: set[str] = set()
    if isinstance(raw_correct, list):
        correct_ids = {str(v) for v in raw_correct}
    elif raw_correct is not None:
        correct_ids = {str(raw_correct)}
    answer_feedback = entry.get("answer_feedback") or {}

    answers: list[Answer] = []
    for i, ch in enumerate(choices):
        if not isinstance(ch, dict):
            continue
        cid = str(ch.get("id") or i)
        body = str(ch.get("item_body") or ch.get("body") or ch.get("text") or "")
        if rewrite_ctx is not None and body:
            ans_itemid = ids.question_id(f"{canvas_key}:ans:{cid}")
            body, r = rewrite_ctx.rewrite(body, filearea="answer", itemid=ans_itemid)
            refs.extend(r)
        comments = _str_or_none(answer_feedback.get(cid))
        if per_choice_weight is not None:
            weight = per_choice_weight.get(cid, 0.0)
        else:
            weight = 100.0 if cid in correct_ids else 0.0
        answers.append(
            Answer(
                id=cid,
                text=_strip_outer_p(body),
                html=body if "<" in body else None,
                weight=weight,
                comments=comments,
            )
        )
    return answers


def _true_false_answers(
    entry: dict[str, Any], canvas_key: str, ids: MoodleIdAllocator
) -> list[Answer]:
    # The display labels for "True"/"False" are surfaced by Moodle's truefalse
    # template directly; the NQ-supplied alternates are not threaded through.
    scoring_value = (entry.get("scoring_data") or {}).get("value")
    correct_true = _coerce_bool(scoring_value)
    answer_feedback = entry.get("answer_feedback") or {}
    return [
        Answer(
            id="true",
            text="true",
            html=None,
            weight=100.0 if correct_true else 0.0,
            comments=_str_or_none(answer_feedback.get("true")),
        ),
        Answer(
            id="false",
            text="false",
            html=None,
            weight=0.0 if correct_true else 100.0,
            comments=_str_or_none(answer_feedback.get("false")),
        ),
    ]


def _matching_answers(
    entry: dict[str, Any], canvas_key: str, ids: MoodleIdAllocator
) -> list[Answer]:
    # Canvas NQ `matching` shape (per docs/canvas_rest_api/new_quiz_items.md):
    #   interaction_data.answers : list[str]   — right-side options (correct + distractors)
    #   interaction_data.questions: list[{id, item_body}]
    #   scoring_data.value       : {question_id: answer_text}
    interaction = entry.get("interaction_data") or {}
    questions = interaction.get("questions") or []
    answers_raw = interaction.get("answers") or []
    scoring = (entry.get("scoring_data") or {}).get("value") or {}
    out: list[Answer] = []
    used_answer_texts: set[str] = set()
    for q in questions:
        if not isinstance(q, dict):
            continue
        qid = str(q.get("id") or "")
        q_text = str(q.get("item_body") or q.get("body") or q.get("text") or "")
        a_text = str(scoring.get(qid) or "") if isinstance(scoring, dict) else ""
        if a_text:
            used_answer_texts.add(a_text)
        out.append(
            Answer(
                id=qid,
                text=_strip_outer_p(q_text),
                right=_strip_outer_p(a_text),
                weight=100.0,
            )
        )

    # Distractors: interaction.answers entries not referenced by scoring.value
    # are right-hand-only options the author added to make matching non-trivial.
    # Emit them as Moodle match subquestions with empty prompts so the dropdown
    # contains the extra options but they pair to nothing. Without this the
    # dropdown only shows the N correct values and matching is trivial.
    for idx, a in enumerate(answers_raw):
        a_text = (
            str(a)
            if not isinstance(a, dict)
            else str(a.get("item_body") or a.get("body") or a.get("text") or "")
        )
        if not a_text.strip() or a_text in used_answer_texts:
            continue
        out.append(
            Answer(
                id=f"distractor:{idx}",
                text="",
                right=_strip_outer_p(a_text),
                weight=0.0,
            )
        )
    return out


_CATEGORIZATION_NONE_LABEL = "(none of these)"


def _categorization_answers(entry: dict[str, Any]) -> list[Answer]:
    """Flatten an NQ categorization item into Moodle ``match`` subquestions.

    NQ shape:
      interaction_data.categories  = {cat_id: {id, item_body}, …}
      interaction_data.distractors = {distractor_id: {id, item_body}, …}
      scoring_data.value           = [{id: cat_id, scoring_data: {value: [distractor_id, …]}}, …]

    Each distractor becomes one ``Answer`` (match subquestion) with
    ``text=distractor.item_body`` and ``right=category.item_body``.
    Moodle's match qtype deduplicates the dropdown by right-text, so the
    student sees one entry per category.

    Distractors not referenced by any category's scoring_data are
    intentional "wrong answer" decoys — per the Canvas docs, correct AND
    incorrect items live together in interaction_data.distractors. We
    synthesise a single extra "(none of these)" right-side target so
    those decoys appear in the dropdown and the student must explicitly
    pick "(none of these)" to get them right.
    """
    interaction = entry.get("interaction_data") or {}
    categories = interaction.get("categories") or {}
    distractors = interaction.get("distractors") or {}
    if not isinstance(categories, dict) or not isinstance(distractors, dict):
        return []
    scoring_value = (entry.get("scoring_data") or {}).get("value") or []
    if not isinstance(scoring_value, list):
        return []

    distractor_to_category: dict[str, str] = {}
    for cat_row in scoring_value:
        if not isinstance(cat_row, dict):
            continue
        cat_id = str(cat_row.get("id") or "")
        cat_info = categories.get(cat_id)
        if not isinstance(cat_info, dict):
            continue
        cat_label = _strip_outer_p(str(cat_info.get("item_body") or ""))
        if not cat_label:
            continue
        inner = cat_row.get("scoring_data") or {}
        dlist = inner.get("value") if isinstance(inner, dict) else None
        if not isinstance(dlist, list):
            continue
        for did in dlist:
            distractor_to_category[str(did)] = cat_label

    # If no distractor maps to any category, there's nothing scorable —
    # caller falls back to description.
    if not distractor_to_category:
        return []

    # Deterministic iteration order: sort by distractor id so two runs
    # over the same input produce byte-identical match plugin XML.
    out: list[Answer] = []
    for did in sorted(str(k) for k in distractors):
        drow = distractors.get(did)
        if not isinstance(drow, dict):
            continue
        d_text = _strip_outer_p(str(drow.get("item_body") or ""))
        if not d_text:
            continue
        cat_label = distractor_to_category.get(did, _CATEGORIZATION_NONE_LABEL)
        out.append(
            Answer(
                id=did,
                text=d_text,
                right=cat_label,
                weight=100.0,
            )
        )
    return out


def _all_or_nothing_wrong_override(
    entry: dict[str, Any],
    single: bool,
    item: NewQuizItemRow | NewQuizItemBankItemRow | dict[str, Any],
) -> float | None:
    """Return -1.0 when NQ multi-select uses ``AllOrNothing`` scoring.

    Moodle multichoice can't strictly enforce "all correct or zero" — the
    closest approximation is to make each wrong option contribute -1.0,
    so any single wrong selection caps the score at 0. Partial credit
    on a strict subset of correct selections still leaks through (Moodle
    has no toggle that disables that path); we accept the leak and
    diagnose it so the audit log surfaces the degradation.
    """
    if single:
        return None
    algo = str(entry.get("scoring_algorithm") or "").strip().lower()
    if algo != "allornothing":
        return None
    diagnostics.record(
        "quiz_downgrade_nq_all_or_nothing_to_partial",
        "AllOrNothing → multichoice with wrong=-1.0 (subset partial credit still leaks)",
        question_canvas_id=str(item.get("id") or ""),
    )
    return -1.0


def _nq_formula_input(entry: dict[str, Any]) -> CalculatedInput | None:
    """Translate an NQ ``formula`` entry into a :class:`CalculatedInput`.

    NQ ships pre-materialised variants in ``scoring_data.value
    .generated_solutions`` — each row has ``inputs`` (list of
    ``{name, value}``) and ``output`` (the expected answer).
    ``scoring_data.value.numeric`` carries the tolerance descriptor:
    ``{type, margin, margin_type}`` where ``margin_type`` is
    ``"absolute"`` or ``"percent"``. Returns ``None`` when the data is
    too sparse to render usefully.
    """
    sv = (entry.get("scoring_data") or {}).get("value")
    if not isinstance(sv, dict):
        return None
    formula = str(sv.get("formula") or "").strip()
    variables_raw = sv.get("variables") or []
    solutions = sv.get("generated_solutions") or []
    if not formula or not isinstance(variables_raw, list) or not isinstance(solutions, list):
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
        try:
            lo = float(v.get("min")) if v.get("min") is not None else None
            hi = float(v.get("max")) if v.get("max") is not None else None
            precision = int(v.get("precision") or 0)
            if lo is not None and hi is not None:
                variable_options[name] = (
                    f"uniform:{lo:.{precision}f}:{hi:.{precision}f}:{precision}"
                )
        except TypeError, ValueError:
            pass

    if not variable_names:
        return None

    variants: list[Variant] = []
    for sol in solutions:
        if not isinstance(sol, dict):
            continue
        inputs = sol.get("inputs")
        output = sol.get("output")
        if not isinstance(inputs, list) or output is None:
            continue
        values: dict[str, float] = {}
        try:
            for row in inputs:
                if not isinstance(row, dict):
                    continue
                vname = str(row.get("name") or "")
                if vname in variable_names:
                    values[vname] = float(row.get("value"))
            answer_val = float(output)
        except TypeError, ValueError:
            continue
        if values:
            variants.append(Variant(values=values, answer=answer_val))
    if not variants:
        return None

    # Tolerance: NQ's "numeric" block describes the match algorithm.
    # ``marginOfError`` with ``margin_type=absolute`` maps to Moodle
    # tolerancetype=2 (nominal). ``margin_type=percent`` maps to
    # tolerancetype=1 (relative) — Moodle then computes
    # tolerance * |answer| as the actual acceptance window.
    numeric = sv.get("numeric") or {}
    tol_type = 2  # nominal/absolute
    tol_value = 0.01
    if isinstance(numeric, dict):
        margin_type = str(numeric.get("margin_type") or "").lower()
        try:
            tol_value = float(numeric.get("margin") or 0.0)
        except TypeError, ValueError:
            tol_value = 0.0
        if margin_type == "percent":
            tol_type = 1
            tol_value = tol_value / 100.0  # Moodle relative tol is a fraction

    return CalculatedInput(
        formula=formula,
        variables=variable_names,
        variants=variants,
        default_tolerance=tol_value,
        tolerance_type=tol_type,
        correct_answer_length=2,
        correct_answer_format=1,
        variable_options=variable_options,
    )


def _ordering_items(entry: dict[str, Any]) -> list[tuple[str, str]]:
    """Resolve an NQ ordering item to ``[(choice_id, item_text), …]`` in correct order.

    NQ shape:
      interaction_data.choices = {choice_id: {id, item_body}, …}
      scoring_data.value       = [choice_id, …]  (correct order)

    Returns an empty list when scoring data is missing or no choice in
    ``scoring_value`` resolves to a non-empty text body. ``choice_id`` is
    preserved on each tuple so the per-answer Moodle id is deterministic
    (re-runs produce byte-identical XML).
    """
    interaction = entry.get("interaction_data") or {}
    choices = interaction.get("choices") or {}
    if not isinstance(choices, dict):
        return []
    scoring_value = (entry.get("scoring_data") or {}).get("value") or []
    if not isinstance(scoring_value, list) or not scoring_value:
        return []

    out: list[tuple[str, str]] = []
    for choice_id in scoring_value:
        cid = str(choice_id)
        cinfo = choices.get(cid)
        if not isinstance(cinfo, dict):
            continue
        item_text = _strip_outer_p(str(cinfo.get("item_body") or ""))
        if not item_text:
            continue
        out.append((cid, item_text))
    return out


def _render_ordering(
    items: list[tuple[str, str]],
    instance_id: int,
    ids: MoodleIdAllocator,
    canvas_key: str,
) -> str:
    """Render the ``<plugin_qtype_ordering_question>`` subtree.

    Each ``(choice_id, text)`` tuple becomes one ``<answer>`` whose
    ``answertext`` is the item body and ``fraction`` is the 1-based
    position in the correct order. The ``<ordering>` options block
    pins ``gradingtype=-1`` (GRADING_ALL_OR_NOTHING) to match NQ's
    ``DeepEquals`` scoring algorithm.
    """
    answers = [
        {
            "id": ids.question_id(f"{canvas_key}:ord:{cid}"),
            "text": text,
            "fraction": position,
        }
        for position, (cid, text) in enumerate(items, start=1)
    ]
    return render(
        "qbank/ordering.xml.j2",
        answers=answers,
        options_id=ids.ordering_options_id(canvas_key),
    )


def _ordering_stem_augmentation(entry: dict[str, Any]) -> str:
    """Return an HTML snippet describing the ordering scale, or "" if none.

    NQ's ``properties.top_label`` / ``properties.bottom_label`` carry the
    semantic ends of the list (e.g. "youngest" → "oldest"). Position
    numbers alone don't convey direction, so when labels are present we
    append a clarifying line to the stem.
    """
    props = entry.get("properties") or {}
    if not isinstance(props, dict):
        return ""
    top = str(props.get("top_label") or "").strip()
    bottom = str(props.get("bottom_label") or "").strip()
    if not top and not bottom:
        return ""
    if top and bottom:
        return (
            f"<p><em>Order from {html.escape(top)} (position 1) "
            f"to {html.escape(bottom)} (last position).</em></p>"
        )
    if top:
        return f"<p><em>Position 1 (top): {html.escape(top)}.</em></p>"
    return f"<p><em>Last position (bottom): {html.escape(bottom)}.</em></p>"


def _numeric_answers(
    entry: dict[str, Any], canvas_key: str, ids: MoodleIdAllocator
) -> list[Answer]:
    """Translate an NQ ``numeric`` entry into Moodle ``numerical`` answers.

    Per ``docs/canvas_rest_api/new_quiz_items.md`` (Numeric section), each
    row in ``scoring_data.value`` carries a ``type`` discriminator that
    selects which fields describe the tolerance:

    * ``exactResponse``     — ``value``; no tolerance.
    * ``marginOfError``     — ``value`` + ``margin`` + ``margin_type``
                              ∈ {``absolute``, ``percent``}. Percent
                              margins are scaled to absolute against the
                              answer value (Moodle ``qtype_numerical``
                              only supports absolute tolerance — see
                              ``docs/moodle_schema/question_types/numerical_install.xml``).
    * ``withinARange``      — ``start`` + ``end`` (inclusive).
    * ``preciseResponse``   — ``value`` + ``precision`` + ``precision_type``
                              ∈ {``decimals``, ``significantDigits``}.
                              Converted to an equivalent absolute tolerance
                              of half a ULP at the requested precision so a
                              correctly-rounded answer is accepted.

    Both NQ conversions (percent → absolute, precision → absolute) record
    diagnostics so operators can see when the tolerance shape was lossy.

    Falls back to the legacy ``{value, margin, start, end}`` shape (which
    has no ``type`` field) for any row that lacks a discriminator — that
    path stays compatible with hand-written fixtures and the
    pre-2026 emitter behavior.
    """
    scoring_value = (entry.get("scoring_data") or {}).get("value")
    if not isinstance(scoring_value, list):
        # Single-value shape: scoring_data: {value: <number>, margin: <m>}
        scoring_value = [entry.get("scoring_data") or {}]
    item_id = str(entry.get("id") or canvas_key)
    out: list[Answer] = []
    for i, row in enumerate(scoring_value):
        if not isinstance(row, dict):
            continue
        kind = str(row.get("type") or "").strip()
        value = row.get("value")
        if kind == "withinARange":
            out.append(
                Answer(
                    id=str(row.get("id") or i),
                    text="",
                    weight=100.0,
                    start=_f(row.get("start")) if row.get("start") is not None else None,
                    end=_f(row.get("end")) if row.get("end") is not None else None,
                )
            )
            continue

        exact = _f(value) if value is not None else None
        margin: float | None = None

        if kind == "marginOfError" and row.get("margin") is not None:
            raw_margin = _f(row.get("margin"), 0.0)
            margin_type = str(row.get("margin_type") or "absolute").strip().lower()
            if margin_type == "percent":
                if exact is not None:
                    margin = abs(exact) * raw_margin / 100.0
                    diagnostics.record(
                        "quiz_numeric_nq_percent_margin_converted",
                        f"{raw_margin}% of {exact} -> ±{margin}",
                        question_canvas_id=item_id,
                    )
                else:
                    margin = raw_margin
            else:
                margin = raw_margin
        elif kind == "preciseResponse" and row.get("precision") is not None:
            precision = _f(row.get("precision"), 0.0)
            precision_type = str(row.get("precision_type") or "decimals").strip().lower()
            if precision_type == "significantdigits" and exact is not None and exact != 0:
                # n sig figs → tolerance = 0.5 × 10^(floor(log10|value|) - n + 1)
                exponent = math.floor(math.log10(abs(exact))) - int(precision) + 1
                margin = 0.5 * (10.0**exponent)
            else:
                # decimals (default): tolerance = 0.5 × 10^-precision
                margin = 0.5 * (10.0 ** (-int(precision)))
            diagnostics.record(
                "quiz_numeric_nq_precision_converted",
                f"{precision} {precision_type or 'decimals'} -> ±{margin}",
                question_canvas_id=item_id,
            )
        elif kind == "exactResponse":
            margin = 0.0
        else:
            # Unknown/missing type or legacy {value, margin, start, end} shape.
            if row.get("margin") is not None:
                margin = _f(row.get("margin"), 0.0)
            if row.get("start") is not None or row.get("end") is not None:
                out.append(
                    Answer(
                        id=str(row.get("id") or i),
                        text="",
                        weight=100.0,
                        start=_f(row.get("start")) if row.get("start") is not None else None,
                        end=_f(row.get("end")) if row.get("end") is not None else None,
                    )
                )
                continue

        out.append(
            Answer(
                id=str(row.get("id") or i),
                text=str(value) if value is not None else "",
                weight=100.0,
                exact=exact,
                margin=margin,
            )
        )
    return out


# NQ stems mark blanks with one of two shapes the API has been seen to emit:
#  - <span class='inline_choice' id='b1'></span>  (regular)
#  - <span class='question_text' id='b1'></span>  (dropdown-only items)
# Both use single or double quotes; the id attribute uniquely identifies the
# blank and lines up with scoring rows. The regex captures the id only.
_NQ_BLANK_SPAN_RE = re.compile(
    r"""<span\b[^>]*?\bid\s*=\s*['"]([^'"]+)['"][^>]*>\s*</span>""",
    re.IGNORECASE,
)


def _normalize_blank_id(span_id: str) -> str:
    """Match a stem-span id back to ``interaction_data.blanks[].id``.

    Canvas's production rfb items emit the span as ``id="blank_<uuid>"``
    but key the matching row in ``interaction_data.blanks`` and
    ``scoring_data.value`` by the bare ``<uuid>``. Strip the prefix so
    lookups land on the right row.
    """
    return span_id.removeprefix("blank_") if span_id.startswith("blank_") else span_id


def _build_rich_fill_blank_cloze(
    entry: dict[str, Any],
    canvas_key: str,
    stem: str,
    ids: MoodleIdAllocator,
) -> ClozeBuild | None:
    """Build a Moodle multianswer from an NQ rich-fill-blank stem.

    Handles three blank types:
      * ``openEntry`` — accepted text strings from
        ``scoring_data.value[i].scoring_data.value`` → SHORTANSWER child
      * ``dropdown``  — per-blank ``interaction_data.blanks[i].choices`` is
        the option set; the correct choice's id is in scoring →
        MULTICHOICE child with that body as ``=correct`` and the rest as
        distractors
      * ``wordbank``  — shared ``interaction_data.word_bank_choices`` pool;
        per-blank correct id in ``scoring_data.value[i].scoring_data.choice_id``
        → MULTICHOICE child with all words as options; Moodle has no
        analog for "use each word at most once", so the no-reuse
        constraint is lost

    Returns None when:
      * the stem has no blank spans, or
      * the only blank is open-entry (caller falls back to
        single-shortanswer for terser output), or
      * no blank has scorable data.
    """
    if not stem:
        return None
    blanks = list(_NQ_BLANK_SPAN_RE.finditer(stem))
    if not blanks:
        return None

    scoring_value = (entry.get("scoring_data") or {}).get("value")
    if not isinstance(scoring_value, list):
        return None

    interaction = entry.get("interaction_data") or {}
    blanks_meta = interaction.get("blanks") or []
    word_bank_list = interaction.get("word_bank_choices") or []

    blank_meta_by_id: dict[str, dict[str, Any]] = {}
    if isinstance(blanks_meta, list):
        for bm in blanks_meta:
            if not isinstance(bm, dict):
                continue
            bid = str(bm.get("id") or "")
            if bid:
                blank_meta_by_id[bid] = bm

    wb_by_id: dict[str, str] = {}
    wb_texts: list[str] = []
    if isinstance(word_bank_list, list):
        for wb in word_bank_list:
            if not isinstance(wb, dict):
                continue
            wid = str(wb.get("id") or "")
            body = _strip_outer_p(str(wb.get("item_body") or ""))
            if wid and body:
                wb_by_id[wid] = body
                wb_texts.append(body)

    per_blank: dict[str, dict[str, Any]] = {}
    for row in scoring_value:
        if not isinstance(row, dict):
            continue
        bid = str(row.get("id") or "")
        if not bid:
            continue
        bm = blank_meta_by_id.get(bid, {})
        answer_type = str(bm.get("answer_type") or "openentry").strip().lower()
        inner_raw = row.get("scoring_data")
        inner: dict[str, Any] = inner_raw if isinstance(inner_raw, dict) else row

        if answer_type == "dropdown":
            choices = bm.get("choices") or []
            correct_id = str(inner.get("value") or "")
            correct_texts: list[str] = []
            distractor_texts: list[str] = []
            if isinstance(choices, list):
                for c in choices:
                    if not isinstance(c, dict):
                        continue
                    cid = str(c.get("id") or "")
                    body = _strip_outer_p(str(c.get("item_body") or ""))
                    if not body:
                        continue
                    if cid == correct_id:
                        correct_texts.append(body)
                    else:
                        distractor_texts.append(body)
            if correct_texts:
                per_blank[bid] = {
                    "type": "dropdown",
                    "correct": correct_texts,
                    "distractors": distractor_texts,
                }
        elif answer_type == "wordbank":
            correct_id = str(inner.get("choice_id") or "")
            correct_text = wb_by_id.get(correct_id) or str(inner.get("value") or "").strip()
            if correct_text:
                distractor_texts = [t for t in wb_texts if t != correct_text]
                per_blank[bid] = {
                    "type": "wordbank",
                    "correct": [correct_text],
                    "distractors": distractor_texts,
                }
        else:
            # openEntry (or unknown answer_type — default to text input)
            val = inner.get("value")
            accepted: list[str] = []
            if isinstance(val, list):
                accepted = [str(v) for v in val if v not in (None, "")]
            elif val not in (None, ""):
                accepted = [str(val)]
            if accepted:
                per_blank[bid] = {
                    "type": "openentry",
                    "correct": accepted,
                    "distractors": [],
                }

    if not per_blank:
        return None

    # A single open-entry blank renders more naturally as a top-level
    # shortanswer than a cloze-with-one-child. Bail so the caller's
    # _rich_fill_blank_answers path takes over. Dropdown / wordbank
    # single-blank items always need MULTICHOICE, which only the cloze
    # path provides — no bail in that case.
    if len(blanks) == 1:
        only_bid = _normalize_blank_id(blanks[0].group(1))
        only_info = per_blank.get(only_bid)
        if only_info and only_info["type"] == "openentry":
            return None

    children: list[ClozeChild] = []
    parts: list[str] = []
    last_end = 0
    seen: set[str] = set()
    for match in blanks:
        bid = _normalize_blank_id(match.group(1))
        if bid in seen or bid not in per_blank:
            continue
        seen.add(bid)
        parts.append(stem[last_end : match.start()])
        position = len(children) + 1
        parts.append(f"{{#{position}}}")
        last_end = match.end()

        info = per_blank[bid]
        child_key = f"{canvas_key}:blank:{bid}"
        child_qid = ids.question_id(child_key)
        child_qbe = ids.question_bank_entry_id(child_key)
        child_ver = ids.question_version_id(child_key)

        if info["type"] == "openentry":
            accepted = info["correct"]
            fragment = _shortanswer_fragment(1, accepted)
            plugin_xml = _child_shortanswer_plugin(
                child_qid,
                [Answer(id="", text=val, weight=100.0) for val in accepted],
                canvas_key,
                bid,
                ids,
            )
            child_qtype = "shortanswer"
        else:
            # dropdown or wordbank → MULTICHOICE
            correct = info["correct"]
            distractors = info["distractors"]
            fragment = _multichoice_fragment(1, correct, distractors)
            plugin_xml = _child_multichoice_plugin(
                child_qid,
                [Answer(id=f"c{i}", text=t, weight=100.0) for i, t in enumerate(correct)],
                [Answer(id=f"d{i}", text=t, weight=0.0) for i, t in enumerate(distractors)],
                canvas_key,
                bid,
                ids,
            )
            child_qtype = "multichoice"

        children.append(
            ClozeChild(
                qid=child_qid,
                qbe_id=child_qbe,
                version_id=child_ver,
                name=bid[:80] or f"Blank {position}",
                questiontext=fragment,
                default_mark=1.0,
                qtype=child_qtype,
                plugin_xml=plugin_xml,
            )
        )

    if not children:
        return None
    parts.append(stem[last_end:])
    return ClozeBuild(placeholder_text="".join(parts), children=children)


def _rich_fill_blank_answers(
    entry: dict[str, Any], canvas_key: str, ids: MoodleIdAllocator
) -> list[Answer]:
    """Best-effort extraction of accepted open-entry strings.

    Full multi-blank cloze support would require parsing NQ's stem
    placeholders and matching them to scoring_data rows by blank id. For
    v1 we collect every open-entry blank's accepted value(s) and emit
    them as a single shortanswer with all values as accepted strings.
    """
    scoring = entry.get("scoring_data") or {}
    value_rows = scoring.get("value")
    if not isinstance(value_rows, list):
        return []
    out: list[Answer] = []
    for i, raw_row in enumerate(value_rows):
        if not isinstance(raw_row, dict):
            continue
        row: Any = raw_row
        inner_raw = row.get("scoring_data")
        inner: Any = inner_raw if isinstance(inner_raw, dict) else row
        text = inner.get("value")
        if text is None:
            continue
        if isinstance(text, list):
            for j, t in enumerate(text):
                out.append(Answer(id=f"{i}.{j}", text=str(t), weight=100.0))
        else:
            out.append(Answer(id=str(i), text=str(text), weight=100.0))
    return out


def build_item_bank_title_map(banks: list[NewQuizItemBankRow]) -> dict[str, str]:
    """Return ``bank_id → title`` lookup used by BankEntry rendering."""
    out: dict[str, str] = {}
    for b in banks:
        bid = b.get("id")
        if bid is None:
            continue
        out[str(bid)] = str(b.get("title") or f"Bank {bid}")
    return out


# Interaction slugs that ``render_new_quiz_item`` maps to an answerable Moodle
# qtype. Anything else (or no entry at all) lands on the ``description``
# branch, which is informational only and can't earn points.
_GRADED_NQ_INTERACTIONS = frozenset(
    {"choice", "multi-answer", "true-false", "essay", "matching", "numeric", "file-upload"}
)


def nq_item_is_graded(item: NewQuizItemRow | NewQuizItemBankItemRow | dict[str, Any]) -> bool:
    """True iff the item would render as an answerable Moodle qtype.

    Mirrors the dispatch in :func:`render_new_quiz_item`. Items that
    downgrade to the ``description`` qtype (Stimulus, BankEntry
    random-pulls without an inline inner entry, unsupported interactions,
    and ``rich-fill-blank`` with no scoring data) are unanswerable — the
    points they nominally carry can never be earned, so the activity
    emitter zeroes their slot ``max_mark`` and excludes them from
    ``sum_grades`` to keep the quiz's grade ceiling reachable.
    """
    entry_type = item.get("entry_type") or "Item"
    entry = item.get("entry")

    if entry_type == "BankEntry":
        inner = entry if isinstance(entry, dict) else {}
        inner_entry = inner.get("entry") if isinstance(inner, dict) else None
        if isinstance(inner_entry, dict):
            return nq_item_is_graded(
                {
                    "entry_type": (inner.get("entry_type") or "Item"),
                    "entry": inner_entry,
                }
            )
        # Random pull (no inline inner entry). Graded iff we have a bank_id
        # to point a question_set_reference at — without that we fall back
        # to a description placeholder which can't earn points.
        bank_id = str(inner.get("bank_id") or "") if isinstance(inner, dict) else ""
        return bool(bank_id)

    if entry_type == "Stimulus":
        return False

    if not isinstance(entry, dict):
        return False

    interaction = str(entry.get("interaction_type_slug") or "").lower()
    if interaction in _GRADED_NQ_INTERACTIONS:
        return True
    if interaction == "rich-fill-blank":
        return _rich_fill_blank_has_scoring(entry)
    if interaction == "categorization":
        # Routes to ``match`` only when scoring_data maps distractors to
        # categories; without that the item downgrades to description.
        return bool(_categorization_answers(entry))
    if interaction == "ordering":
        # Routes to ``qtype_ordering`` only when scoring_data.value is a
        # non-empty ordered list of choice ids; without that the item
        # downgrades to description.
        return bool(_ordering_items(entry))
    if interaction == "formula":
        # Routes to ``calculated`` only with a non-empty input shape
        # (formula + variables + generated_solutions).
        return _nq_formula_input(entry) is not None
    return False


def _rich_fill_blank_has_scoring(entry: dict[str, Any]) -> bool:
    """True iff a rich-fill-blank entry carries at least one accepted value.

    Mirrors the existence check in :func:`_build_rich_fill_blank_cloze` and
    :func:`_rich_fill_blank_answers` — both fall back to ``description``
    when no row has any open-entry value. Without this, dropdown-only
    fill-blanks (no openEntry) would keep their points despite being
    unanswerable in the rendered description.
    """
    scoring = entry.get("scoring_data") or {}
    value_rows = scoring.get("value")
    if not isinstance(value_rows, list):
        return False
    for raw_row in value_rows:
        if not isinstance(raw_row, dict):
            continue
        inner_raw = raw_row.get("scoring_data")
        inner = inner_raw if isinstance(inner_raw, dict) else raw_row
        val = inner.get("value")
        if isinstance(val, list):
            if any(v not in (None, "") for v in val):
                return True
        elif val not in (None, ""):
            return True
    return False


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def _rewrite_stem(
    stem: str,
    canvas_key: str,
    ids: MoodleIdAllocator,
    rewrite_ctx: QuestionRewriteContext | None,
) -> tuple[str, list[FileRef]]:
    if not stem or rewrite_ctx is None:
        return stem, []
    moodle_question_id = ids.question_id(canvas_key)
    return rewrite_ctx.rewrite(stem, filearea="questiontext", itemid=moodle_question_id)


def _str_or_none(value: Any) -> str | None:
    if value is None:
        return None
    s = str(value)
    return s if s else None


def _strip_outer_p(s: str) -> str:
    """Strip a single wrapping ``<p>…</p>`` if present.

    NQ choice/match bodies are often wrapped in a single paragraph that
    looks ugly inside Moodle's compact answer-cell rendering. Trim that
    one outer layer; leave inner HTML intact.
    """
    s = s.strip()
    if s.lower().startswith("<p>") and s.lower().endswith("</p>"):
        inner = s[3:-4].strip()
        if "<p" not in inner.lower():
            return inner
    return s


def _coerce_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"true", "t", "1", "yes"}
    return bool(value)


def _f(value: Any, default: float = 0.0) -> float:
    if value is None or value == "":
        return default
    try:
        return float(value)
    except TypeError, ValueError:
        return default
