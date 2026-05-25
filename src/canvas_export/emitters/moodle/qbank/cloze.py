"""Build Moodle ``multianswer`` (cloze) payloads from Canvas blank questions.

Canvas's ``fill_in_multiple_blanks_question`` and ``multiple_dropdowns_question``
embed ``[blank_id]`` tokens in the question text and store one or more Answer
rows per blank (matched by ``Answer.blank_id``). Moodle's cloze qtype splits
the data across two storage shapes:

  * The **parent**'s ``question.questiontext`` holds the prompt with each
    blank replaced by a position placeholder — ``{#1}``, ``{#2}``, … . That
    is what ``qtype_multianswer::initialise_question_instance`` splits on
    via ``preg_split('/\\{#(\\d+)\\}/', …)`` to build ``textfragments`` /
    ``places``; the renderer substitutes each ``places[i]`` slot with the
    rendered child widget. Emitting raw cloze syntax in the parent leaves
    Moodle with zero placeholder matches, no places, and the question
    renders as raw text.
  * Each **child** subquestion's ``question.questiontext`` holds the actual
    cloze block — ``{1:SHORTANSWER:=Paris~=PARIS}`` for fill-in-blank,
    ``{1:MULTICHOICE:=Right~Wrong1~Wrong2}`` for dropdown. Children are
    ordered by text appearance so the Nth id in ``<sequence>`` lines up
    with ``{#N}`` in the parent.

Every blank carries weight ``1`` inside the cloze block. Moodle's CLOZE
parser regex (``\\{([0-9]*):(TYPE):`` in
``question/type/multianswer/questiontype.php``) only matches non-negative
integers, so decimal or negative weights leave the block as literal text.
Equal weights also match Canvas semantics — all blanks count the same —
and let ``compute_final_grade`` normalise the sum to a fraction in [0, 1].
The quiz slot's ``<maxmark>`` (set from ``points_possible`` in
``activities/quizzes.py``) then scales the earned score back to Canvas's
point value.
"""

from __future__ import annotations

import logging
import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from canvas_export.emitters.moodle._ids import MoodleIdAllocator
from canvas_export.emitters.moodle._render import render
from canvas_export.model.question_data import Answer, QuestionData

log = logging.getLogger(__name__)


@dataclass
class ClozeChild:
    qid: int
    qbe_id: int
    version_id: int
    name: str
    questiontext: str
    default_mark: float
    qtype: str
    plugin_xml: str


@dataclass
class ClozeBuild:
    # Parent's questiontext: original prompt with each blank replaced by a
    # ``{#N}`` position placeholder. Children carry the per-blank cloze
    # syntax in their own ``questiontext``.
    placeholder_text: str
    children: list[ClozeChild]


def _escape_cloze(s: str) -> str:
    """Escape characters that are syntactically significant inside cloze syntax."""
    # Cloze parser treats ~ as option separator, = as correct marker, # as
    # feedback, } as block end, / as fraction. Backslash-escape them.
    out = []
    for ch in s:
        if ch in "~=#}{\\/":
            out.append("\\" + ch)
        else:
            out.append(ch)
    return "".join(out)


def _shortanswer_fragment(points: int, accepted: list[str]) -> str:
    if not accepted:
        # Malformed: blank token in text but no answers. Emit an empty
        # SHORTANSWER so Moodle still renders an input field.
        return f"{{{points}:SHORTANSWER:=}}"
    inner = "~".join(f"={_escape_cloze(a)}" for a in accepted if a)
    if not inner:
        return f"{{{points}:SHORTANSWER:=}}"
    return f"{{{points}:SHORTANSWER:{inner}}}"


def _multichoice_fragment(points: int, correct: list[str], distractors: list[str]) -> str:
    if not correct and not distractors:
        return f"{{{points}:MULTICHOICE:=}}"
    parts = [f"={_escape_cloze(c)}" for c in correct]
    parts += [_escape_cloze(d) for d in distractors]
    return f"{{{points}:MULTICHOICE:{'~'.join(parts)}}}"


_BLANK_TOKEN_RE = re.compile(r"\[([^\[\]]+)\]")


def build_cloze(
    qd: QuestionData,
    parent_canvas_qid: int | str,
    ids: MoodleIdAllocator,
) -> ClozeBuild | None:
    """Walk the question text in order, emitting ``{#N}`` placeholders + children.

    Returns None when no ``[blank_id]`` token in the question text matches an
    answer's ``blank_id`` (caller falls back to ``description`` so the prompt
    isn't lost). Children are produced in text-appearance order — the Nth
    child's id is what restore puts at position N of ``<sequence>``, lining up
    with ``{#N}`` in the parent's questiontext.

    If the same ``blank_id`` appears more than once in the text, only the
    first occurrence becomes a placeholder/child; subsequent occurrences are
    left as literal ``[bid]``. Canvas treats each blank as a single dropdown
    so this is a defensive case.
    """
    by_blank: dict[str, list[Answer]] = defaultdict(list)
    for a in qd.answers:
        if a.blank_id:
            by_blank[a.blank_id].append(a)
    if not by_blank:
        return None

    text = qd.question_text or ""
    is_dropdown = qd.question_type == "multiple_dropdowns_question"

    children: list[ClozeChild] = []
    parts: list[str] = []
    last_end = 0
    seen_blanks: set[str] = set()

    for match in _BLANK_TOKEN_RE.finditer(text):
        bid = match.group(1)
        if bid not in by_blank or bid in seen_blanks:
            continue
        seen_blanks.add(bid)

        parts.append(text[last_end : match.start()])
        position = len(children) + 1
        parts.append(f"{{#{position}}}")
        last_end = match.end()

        answers = by_blank[bid]
        # Canvas weights are typically 0 or 100, but partial-credit weights
        # (e.g. 100/50) are honored by the child renderer below.
        correct_answers = [a for a in answers if a.weight > 0]
        distractor_answers = [a for a in answers if a.weight <= 0]

        if is_dropdown:
            fragment = _multichoice_fragment(
                1,
                [a.text or "" for a in correct_answers],
                [a.text or "" for a in distractor_answers],
            )
            child_qtype = "multichoice"
        else:
            fragment = _shortanswer_fragment(1, [a.text or "" for a in correct_answers])
            child_qtype = "shortanswer"

        child_canvas_key = f"{parent_canvas_qid}:blank:{bid}"
        child_qid = ids.question_id(child_canvas_key)
        child_qbe = ids.question_bank_entry_id(child_canvas_key)
        child_ver = ids.question_version_id(child_canvas_key)

        if is_dropdown:
            child_plugin = _child_multichoice_plugin(
                child_qid, correct_answers, distractor_answers, parent_canvas_qid, bid, ids
            )
        else:
            child_plugin = _child_shortanswer_plugin(
                child_qid, correct_answers, parent_canvas_qid, bid, ids
            )

        children.append(
            ClozeChild(
                qid=child_qid,
                qbe_id=child_qbe,
                version_id=child_ver,
                name=bid[:80] or f"Blank {position}",
                questiontext=fragment,
                # Must match the cloze block's weight of 1 — Moodle's
                # compute_final_grade reads this as the subquestion weight in
                # fractionsum / fractionmax. The parent's <defaultmark> and
                # the quiz slot's <maxmark> carry the actual point value.
                default_mark=1.0,
                qtype=child_qtype,
                plugin_xml=child_plugin,
            )
        )

    if not children:
        return None

    parts.append(text[last_end:])
    return ClozeBuild(placeholder_text="".join(parts), children=children)


def _child_shortanswer_plugin(
    instance_id: int,
    correct: list[Answer],
    parent_qid: int | str,
    blank_id: str,
    ids: MoodleIdAllocator,
) -> str:
    answers = []
    for i, a in enumerate(correct):
        answers.append(
            {
                "id": ids.question_id(f"{parent_qid}:blank:{blank_id}:ans:{a.id or i}"),
                "text": a.text or "",
                "fraction": 1.0,
                "feedback": a.comments or "",
            }
        )
    if not answers:
        # Always emit one answer row so Moodle's restore doesn't choke.
        answers = [
            {
                "id": ids.question_id(f"{parent_qid}:blank:{blank_id}:ans:0"),
                "text": "",
                "fraction": 0.0,
                "feedback": "",
            }
        ]
    return render("qbank/shortanswer.xml.j2", instance_id=instance_id, answers=answers)


def _child_multichoice_plugin(
    instance_id: int,
    correct: list[Answer],
    distractors: list[Answer],
    parent_qid: int | str,
    blank_id: str,
    ids: MoodleIdAllocator,
) -> str:
    answers: list[dict[str, Any]] = []
    # Partial-credit weights: Canvas may set weights >0 on multiple options
    # (e.g. 100/50/0). Normalise so the top-weighted option earns 1.0 and
    # lower-weighted ones earn proportional fractions.
    max_weight = max((a.weight for a in correct), default=0.0)
    for i, a in enumerate(correct):
        fraction = (a.weight / max_weight) if max_weight > 0 else 1.0
        answers.append(
            {
                "id": ids.question_id(f"{parent_qid}:blank:{blank_id}:ans:{a.id or i}"),
                "text": a.text or "",
                "fraction": fraction,
                "feedback": a.comments or "",
            }
        )
    for j, a in enumerate(distractors):
        answers.append(
            {
                "id": ids.question_id(f"{parent_qid}:blank:{blank_id}:dist:{a.id or j}"),
                "text": a.text or "",
                "fraction": 0.0,
                "feedback": a.comments or "",
            }
        )
    return render(
        "qbank/multichoice.xml.j2",
        instance_id=instance_id,
        single=True,
        shuffle_answers=True,
        answers=answers,
        correct_feedback="",
        partially_correct_feedback="",
        incorrect_feedback="",
    )
