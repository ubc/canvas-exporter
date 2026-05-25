"""Typed shapes for New Quizzes (Quiz LTI / Quizzes.Next) data fetched from
Canvas's ``/api/quiz/v1/`` REST API.

These mirror the JSON keys returned by the API verbatim — one less layer of
translation between the wire and the bundle. Field shapes here are derived
from public documentation
(https://canvas.instructure.com/doc/api/new_quizzes.html and
https://canvas.instructure.com/doc/api/new_quiz_items.html) and may need
refinement once real-world responses are recorded. Every TypedDict is
``total=False`` so missing keys don't fail typing and per-key access uses
``.get()`` defensively.

``NewQuizPayload`` is the in-memory container the fetcher returns and the
sidecar file persists. It is *not* a row dict — it's the four lists grouped
together for convenient handoff. ``CourseBundle`` keeps the four fields
flat (mirroring the row-dict convention used everywhere else in
``course_bundle.py``); the payload is just a transient wrapper.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, TypedDict


class NewQuizRow(TypedDict, total=False):
    """One New Quiz, as returned by
    ``GET /api/quiz/v1/courses/:course_id/quizzes`` and
    ``GET /api/quiz/v1/courses/:course_id/quizzes/:assignment_id``.

    ``id`` is the Quiz LTI's internal id; ``assignment_id`` is the Canvas
    assignment row that the LTI is attached to. The latter is the join
    key with ``CourseBundle.assignments``.
    """

    id: int | str
    course_id: int | str
    assignment_id: int | str
    title: str
    instructions: str
    points_possible: float
    due_at: Any
    lock_at: Any
    unlock_at: Any
    shuffle_questions: bool
    shuffle_answers: bool
    one_at_a_time_type: str
    allowed_attempts: int
    scoring_policy: str
    time_limit: int
    show_correct_answers: bool
    anonymous_grading: bool
    quiz_settings: dict[str, Any]


class NewQuizItemRow(TypedDict, total=False):
    """One item in a New Quiz, as returned by
    ``GET /api/quiz/v1/courses/:course_id/quizzes/:assignment_id/items``.

    ``quiz_id`` is set synthetically by the fetcher (the API does not echo
    it on every item) so downstream lookups can group items by quiz without
    threading the parent through.

    ``entry_type`` is one of ``"Item"``, ``"Stimulus"``, ``"BankEntry"``.
    For ``"Item"`` the ``entry`` payload describes the question
    (``interaction_type``, ``interaction_data``, ``scoring_data``,
    ``properties``, ``stem``). For ``"BankEntry"`` it describes how to
    pull random items from a bank.
    """

    id: int | str
    quiz_id: int | str
    position: int
    points_possible: float
    entry_type: str
    entry: dict[str, Any]
    stimulus_quiz_entry_id: int | str


class NewQuizItemBankRow(TypedDict, total=False):
    """One item bank, as returned by
    ``GET /api/quiz/v1/courses/:course_id/item_banks`` or the account
    variant.

    Item banks can be shared into a course (course-scoped) or live at the
    account level. ``context_type``/``context_id`` indicates the owner.
    """

    id: int | str
    title: str
    context_type: str
    context_id: int | str
    created_at: Any
    updated_at: Any


class NewQuizItemBankItemRow(TypedDict, total=False):
    """One item inside an item bank, as returned by
    ``GET /api/quiz/v1/item_banks/:bank_id/items``. Shape parallels
    ``NewQuizItemRow``; ``item_bank_id`` is set synthetically by the
    fetcher.
    """

    id: int | str
    item_bank_id: int | str
    position: int
    points_possible: float
    entry_type: str
    entry: dict[str, Any]


@dataclass
class NewQuizPayload:
    """In-memory grouping of the four lists fetched from
    ``/api/quiz/v1/`` for one course. Used as the fetcher's return value
    and as the on-disk sidecar's shape under the ``new_quizzes_v1`` key.
    """

    quizzes: list[NewQuizRow] = field(default_factory=list)
    items: list[NewQuizItemRow] = field(default_factory=list)
    item_banks: list[NewQuizItemBankRow] = field(default_factory=list)
    item_bank_items: list[NewQuizItemBankItemRow] = field(default_factory=list)
