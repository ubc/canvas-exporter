"""Course-level ``questions.xml`` — Moodle question bank for all quizzes.

Each Canvas quiz gets one ``question_category`` ("Default for <quiz>") that
holds the quiz's directly-attached questions. Canvas's reusable question
banks (``assessment_question_banks``) get their own category hierarchy
under a "Question Banks" container so bank-sourced questions can be
referenced from multiple quizzes without duplication.

Moodle 4.x requires exactly one top-level category per context (the
``top`` pseudo-category, parent=0). All real categories descend from it.
Without this the restore aborts with "more than one top-level question
categories for context X".

When an :class:`ImsccFileIndex` is supplied, inline Canvas file URLs in
question stems, per-answer text/feedback, and overall correct/partial/
incorrect feedback are rewritten to ``@@PLUGINFILE@@`` tokens. The blobs
are embedded under the course context (component ``question``) and the
resulting :class:`FileRef` list is returned alongside the category ids
so the builder can wire it into ``files.xml`` + ``course/inforef.xml``.
"""

from __future__ import annotations

from collections import defaultdict
from html import escape
from typing import Any

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.moodle._ids import MoodleIdAllocator
from canvas_export.emitters.moodle._plan import LinkTargets
from canvas_export.emitters.moodle._refs import CourseRefs
from canvas_export.emitters.moodle._render import render
from canvas_export.emitters.moodle.files import FileRef, ImsccFileIndex
from canvas_export.emitters.moodle.qbank.mapping import QuestionRewriteContext, render_question
from canvas_export.emitters.moodle.qbank.new_quiz_mapping import (
    build_item_bank_title_map,
    render_new_quiz_item,
)
from canvas_export.model.quiz import Quiz
from canvas_export.package.moodle_writer import MoodleBackupWriter


def emit_questions(
    writer: MoodleBackupWriter,
    bundle: CourseBundle,
    refs: CourseRefs,
    ids: MoodleIdAllocator,
    *,
    index: ImsccFileIndex | None = None,
    link_targets: LinkTargets | None = None,
) -> tuple[list[int], list[FileRef]]:
    """Emit ``questions.xml`` and return ``(cat_ids, file_refs)``.

    Caller passes ``cat_ids`` into ``course/inforef.xml``'s
    ``question_categoryref`` and ``file_refs`` into both ``files.xml``
    and ``course/inforef.xml``'s ``fileref`` block.
    """
    by_quiz: dict[str, list[dict]] = defaultdict(list)
    for q in bundle.quiz_questions:
        by_quiz[str(q["quiz_id"])].append(q)

    rewrite_ctx = QuestionRewriteContext(
        writer=writer,
        bundle=bundle,
        index=index,
        ids=ids,
        contextid=refs.course_ctxid,
        log_label="questions",
        link_targets=link_targets,
    )

    # Single "top" pseudo-category per context. Real categories descend from it.
    top_cat_id = ids.question_category_id(f"top:course:{refs.canvas_course_id}")
    categories: list[dict] = [
        {
            "id": top_cat_id,
            "name": "top",
            "contextid": refs.course_ctxid,
            "contextlevel": 50,
            "contextinstanceid": refs.courseid,
            "info": "",
            "parent": 0,
            "questions": [],
        }
    ]
    cat_ids: list[int] = [top_cat_id]
    file_refs: list[FileRef] = []

    # quiz_questions whose AQ is in the bank go through the bank category
    # below; orphaned ones (AQ missing from the bundle) are rescued here via
    # their own embedded question_data — see the symmetric fallback in
    # ``activities/quizzes.py:_emit_classic_quiz``.
    aq_ids_in_bundle = {str(aq["id"]) for aq in bundle.assessment_questions if aq.get("id")}

    # Per-quiz categories. Skip quiz_questions whose question lives in a bank
    # (those are emitted under the bank's category and referenced from the
    # quiz via a deterministic qbe_id).
    for raw_quiz in bundle.quizzes:
        quiz = Quiz(raw_quiz)
        cat_id = ids.question_category_id(f"quiz:{quiz.id}")
        cat_ids.append(cat_id)

        questions_payload: list[dict] = []
        questions = sorted(
            by_quiz.get(quiz.id, []),
            key=lambda q: (int(q.get("position") or 0), str(q.get("id"))),
        )
        for raw_q in questions:
            aq_id = raw_q.get("assessment_question_id")
            if aq_id and str(aq_id) in aq_ids_in_bundle:
                continue
            if aq_id and not raw_q.get("question_data"):
                # Orphan with no embedded fallback; quizzes.py logs and skips
                # the slot, so don't emit a dangling qbank entry here.
                continue
            result = render_question(
                raw_q["id"],
                raw_q.get("question_data"),
                ids=ids,
                rewrite_ctx=rewrite_ctx,
            )
            if result is None:
                continue
            qtype, plugin_xml, ctx, refs_for_q = result
            file_refs.extend(refs_for_q)
            parent_qid = ids.question_id(raw_q["id"])
            questions_payload.append(
                {
                    "qid": parent_qid,
                    "qbe_id": ids.question_bank_entry_id(raw_q["id"]),
                    "version_id": ids.question_version_id(raw_q["id"]),
                    "name": _question_name(ctx, raw_q),
                    "questiontext": ctx["questiontext"],
                    "default_mark": float(ctx["default_mark"]),
                    "qtype": qtype,
                    "plugin_xml": plugin_xml,
                    "parent": 0,
                }
            )
            # Cloze sub-questions ride along as their own top-level entries —
            # Moodle's restore expects 1:1 between <question_bank_entry> and
            # <question>. Nesting them inside the parent's bank_entry causes
            # qbank_helper::get_question_structure() to fan out (multiple
            # question_versions rows per bank_entry) and triggers the
            # "duplicate value 'N' in column 'slot'" debug warning.
            for child in ctx.get("children", []):
                questions_payload.append(
                    {
                        "qid": child.qid,
                        "qbe_id": child.qbe_id,
                        "version_id": child.version_id,
                        "name": child.name,
                        "questiontext": child.questiontext,
                        "default_mark": child.default_mark,
                        "qtype": child.qtype,
                        "plugin_xml": child.plugin_xml,
                        "parent": parent_qid,
                    }
                )

        categories.append(
            {
                "id": cat_id,
                "name": f"Default for {quiz.title}",
                "contextid": refs.course_ctxid,
                "contextlevel": 50,
                "contextinstanceid": refs.courseid,
                "info": f"Question bank for quiz {quiz.title}",
                "parent": top_cat_id,
                "questions": questions_payload,
            }
        )

    # New Quizzes → one Moodle question category per NQ. Items from the NQ
    # sidecar (`/api/quiz/v1/`) carry their own per-interaction shape and
    # are translated by ``new_quiz_mapping`` into the same Moodle qtype
    # XML produced for classic quizzes.
    nq_bank_titles = build_item_bank_title_map(bundle.new_quiz_item_banks)
    for raw_nq in bundle.new_quizzes:
        nq_id_val = raw_nq.get("id")
        if nq_id_val is None:
            continue
        nq_id = str(nq_id_val)
        nq_title = str(raw_nq.get("title") or f"New Quiz {nq_id}")
        cat_id = ids.question_category_id(f"new_quiz:{nq_id}")
        cat_ids.append(cat_id)

        nq_payload: list[dict] = []
        nq_items = sorted(
            (i for i in bundle.new_quiz_items if str(i.get("quiz_id")) == nq_id),
            key=lambda i: (int(i.get("position") or 0), str(i.get("id"))),
        )
        for it in nq_items:
            canvas_key = f"nq_item:{it.get('id')}"
            result = render_new_quiz_item(
                it,
                canvas_key=canvas_key,
                ids=ids,
                rewrite_ctx=rewrite_ctx,
                item_bank_titles=nq_bank_titles,
            )
            if result is None:
                continue
            qtype, plugin_xml, ctx, refs_for_q = result
            file_refs.extend(refs_for_q)
            parent_qid = ids.question_id(canvas_key)
            nq_payload.append(
                {
                    "qid": parent_qid,
                    "qbe_id": ids.question_bank_entry_id(canvas_key),
                    "version_id": ids.question_version_id(canvas_key),
                    "name": _question_name(ctx, {"id": canvas_key}),
                    "questiontext": ctx["questiontext"],
                    "default_mark": float(ctx["default_mark"]),
                    "qtype": qtype,
                    "plugin_xml": plugin_xml,
                    "parent": 0,
                }
            )
            for child in ctx.get("children", []):
                nq_payload.append(
                    {
                        "qid": child.qid,
                        "qbe_id": child.qbe_id,
                        "version_id": child.version_id,
                        "name": child.name,
                        "questiontext": child.questiontext,
                        "default_mark": child.default_mark,
                        "qtype": child.qtype,
                        "plugin_xml": child.plugin_xml,
                        "parent": parent_qid,
                    }
                )

        categories.append(
            {
                "id": cat_id,
                "name": f"Default for {nq_title}",
                "contextid": refs.course_ctxid,
                "contextlevel": 50,
                "contextinstanceid": refs.courseid,
                "info": f"Question bank for new quiz {nq_title}",
                "parent": top_cat_id,
                "questions": nq_payload,
            }
        )

    # New Quiz item banks → grouped under a single "New Quiz Item Banks"
    # container so they don't crowd the quiz-named categories. Each NQ
    # bank gets its own category populated by the items returned from
    # ``/api/quiz/v1/item_banks/:bank_id/items``.
    if bundle.new_quiz_item_banks:
        nq_container_id = ids.question_category_id(
            f"nq-banks-container:course:{refs.canvas_course_id}"
        )
        cat_ids.append(nq_container_id)
        categories.append(
            {
                "id": nq_container_id,
                "name": "New Quiz Item Banks",
                "contextid": refs.course_ctxid,
                "contextlevel": 50,
                "contextinstanceid": refs.courseid,
                "info": "Canvas New Quiz item banks",
                "parent": top_cat_id,
                "questions": [],
            }
        )

        items_by_bank: dict[str, list[Any]] = defaultdict(list)
        for it in bundle.new_quiz_item_bank_items:
            bid = str(it.get("item_bank_id") or "")
            if bid:
                items_by_bank[bid].append(it)

        for bank in bundle.new_quiz_item_banks:
            bid_val = bank.get("id")
            if bid_val is None:
                continue
            bid = str(bid_val)
            bank_cat_id = ids.question_category_id(f"nq_bank:{bid}")
            cat_ids.append(bank_cat_id)

            payload: list[dict] = []
            sorted_items = sorted(
                items_by_bank.get(bid, []),
                key=lambda i: (int(i.get("position") or 0), str(i.get("id"))),
            )
            for it in sorted_items:
                canvas_key = f"nq_bank_item:{bid}:{it.get('id')}"
                result = render_new_quiz_item(
                    it,
                    canvas_key=canvas_key,
                    ids=ids,
                    rewrite_ctx=rewrite_ctx,
                    item_bank_titles=nq_bank_titles,
                )
                if result is None:
                    continue
                qtype, plugin_xml, ctx, refs_for_q = result
                file_refs.extend(refs_for_q)
                parent_qid = ids.question_id(canvas_key)
                payload.append(
                    {
                        "qid": parent_qid,
                        "qbe_id": ids.question_bank_entry_id(canvas_key),
                        "version_id": ids.question_version_id(canvas_key),
                        "name": _question_name(ctx, {"id": canvas_key}),
                        "questiontext": ctx["questiontext"],
                        "default_mark": float(ctx["default_mark"]),
                        "qtype": qtype,
                        "plugin_xml": plugin_xml,
                        "parent": 0,
                    }
                )
                for child in ctx.get("children", []):
                    payload.append(
                        {
                            "qid": child.qid,
                            "qbe_id": child.qbe_id,
                            "version_id": child.version_id,
                            "name": child.name,
                            "questiontext": child.questiontext,
                            "default_mark": child.default_mark,
                            "qtype": child.qtype,
                            "plugin_xml": child.plugin_xml,
                            "parent": parent_qid,
                        }
                    )

            categories.append(
                {
                    "id": bank_cat_id,
                    "name": str(bank.get("title") or f"Bank {bid}"),
                    "contextid": refs.course_ctxid,
                    "contextlevel": 50,
                    "contextinstanceid": refs.courseid,
                    "info": "",
                    "parent": nq_container_id,
                    "questions": payload,
                }
            )

    # Canvas question banks → one Moodle question category each, grouped
    # under a single "Question Banks" container so they don't crowd the
    # quiz-named categories.
    if bundle.assessment_question_banks:
        container_id = ids.question_category_id(f"banks-container:course:{refs.canvas_course_id}")
        cat_ids.append(container_id)
        categories.append(
            {
                "id": container_id,
                "name": "Question Banks",
                "contextid": refs.course_ctxid,
                "contextlevel": 50,
                "contextinstanceid": refs.courseid,
                "info": "Canvas reusable question banks",
                "parent": top_cat_id,
                "questions": [],
            }
        )

        bank_qs_by_bank: dict[str, list[dict]] = defaultdict(list)
        for aq in bundle.assessment_questions:
            bid = str(aq.get("assessment_question_bank_id") or "")
            if bid:
                bank_qs_by_bank[bid].append(aq)

        for raw_bank in bundle.assessment_question_banks:
            bank_id = str(raw_bank["id"])
            bank_cat_id = ids.question_category_id(f"bank:{bank_id}")
            cat_ids.append(bank_cat_id)

            payload: list[dict] = []
            sorted_questions = sorted(
                bank_qs_by_bank.get(bank_id, []),
                key=lambda q: (int(q.get("position") or 0), str(q.get("id"))),
            )
            for aq in sorted_questions:
                # Keep the qbe id stable across runs and across emitters by
                # keying off the assessment_question id (NOT the quiz_question
                # id) — quiz instances point at this same qbe.
                aq_canvas_id = f"aq:{aq['id']}"
                result = render_question(
                    aq_canvas_id,
                    aq.get("question_data"),
                    ids=ids,
                    rewrite_ctx=rewrite_ctx,
                )
                if result is None:
                    continue
                qtype, plugin_xml, ctx, refs_for_q = result
                file_refs.extend(refs_for_q)
                parent_qid = ids.question_id(aq_canvas_id)
                payload.append(
                    {
                        "qid": parent_qid,
                        "qbe_id": ids.question_bank_entry_id(aq_canvas_id),
                        "version_id": ids.question_version_id(aq_canvas_id),
                        "name": _question_name(ctx, aq),
                        "questiontext": ctx["questiontext"],
                        "default_mark": float(ctx["default_mark"]),
                        "qtype": qtype,
                        "plugin_xml": plugin_xml,
                        "parent": 0,
                    }
                )
                for child in ctx.get("children", []):
                    payload.append(
                        {
                            "qid": child.qid,
                            "qbe_id": child.qbe_id,
                            "version_id": child.version_id,
                            "name": child.name,
                            "questiontext": child.questiontext,
                            "default_mark": child.default_mark,
                            "qtype": child.qtype,
                            "plugin_xml": child.plugin_xml,
                            "parent": parent_qid,
                        }
                    )

            categories.append(
                {
                    "id": bank_cat_id,
                    "name": raw_bank.get("title") or f"Bank {bank_id}",
                    "contextid": refs.course_ctxid,
                    "contextlevel": 50,
                    "contextinstanceid": refs.courseid,
                    "info": "",
                    "parent": container_id,
                    "questions": payload,
                }
            )

    writer.write_text(
        "questions.xml",
        render("questions.xml.j2", categories=categories),
    )
    return cat_ids, file_refs


def _question_name(ctx: dict, raw_q: dict) -> str:
    """Generate a short human-readable name from the question text.

    An explicit ``ctx['name']`` wins — used by qtypes (e.g. random) whose
    questiontext is empty by convention but where a stable label like
    ``"Random (Bank: Anatomy)"`` carries the semantic.
    """
    explicit = (ctx.get("name") or "").strip() if isinstance(ctx, dict) else ""
    if explicit:
        return escape(explicit[:80])
    qt = (ctx.get("questiontext") or "").strip()
    # Strip tags and truncate.
    plain = _strip_html(qt)[:80] or f"Question {raw_q['id']}"
    return escape(plain)


def _strip_html(s: str) -> str:
    out = []
    in_tag = False
    for ch in s:
        if ch == "<":
            in_tag = True
        elif ch == ">":
            in_tag = False
        elif not in_tag:
            out.append(ch)
    return "".join(out).strip()
