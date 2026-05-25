"""Fetch New Quizzes (Quiz LTI / Quizzes.Next) content via Canvas's
``/api/quiz/v1/`` REST API.

This is the only route that yields question-level content for New
Quizzes: their data is not in Canvas Data 2 / DAP, and the IMSCC export
path hangs on Quiz LTI in practice (the existing
``--retry-excluding-new-quizzes`` fallback strips them out entirely).

Per-course payload comes back as a :class:`NewQuizPayload`; persistence
lives in :mod:`canvas_export.bundle.new_quizzes_io` as a sidecar JSON
file next to the ``.imscc`` produced by ``canvas-api-export``.

Field shapes in :mod:`canvas_export.model.new_quiz` are derived from
public Canvas docs; the live API may return additional keys or nested
structures we haven't modelled. The fetcher passes whatever the server
returns through ``.get()``-friendly dicts, so unknown fields survive the
round trip via the bundle encoder's sentinel mechanism.
"""

from __future__ import annotations

import logging
from typing import Any, cast

from canvas_export.canvas_api._quiz_v1_client import QuizV1Client
from canvas_export.model.new_quiz import (
    NewQuizItemBankItemRow,
    NewQuizItemBankRow,
    NewQuizItemRow,
    NewQuizPayload,
    NewQuizRow,
)

log = logging.getLogger(__name__)


def fetch_new_quizzes_for_course(client: QuizV1Client, course_id: str) -> NewQuizPayload:
    """Fetch all New Quizzes data for one course.

    Walks the documented endpoints in order:

    1. ``GET /api/quiz/v1/courses/:course_id/quizzes`` — list quizzes.
    2. For each quiz: ``GET /api/quiz/v1/courses/:course_id/quizzes/:id/items``.
    3. ``GET /api/quiz/v1/courses/:course_id/item_banks`` — list course-shared
       item banks; for each, fetch items.

    Item-bank items are fetched here (not via a separate account-level
    walk) because the course endpoint returns every bank visible to the
    course — account-level banks shared into the course included. A
    caller that wants account-wide bank coverage (banks that aren't yet
    referenced by any course) can additionally call
    :func:`fetch_account_item_banks`.

    Empty payload (zero quizzes + zero banks) is returned for courses
    that have no New Quizzes — 404s on list endpoints are treated as
    "no content" by the client, not as errors.
    """
    payload = NewQuizPayload()

    quizzes_path = f"/api/quiz/v1/courses/{course_id}/quizzes"
    for raw in client.paginate(quizzes_path, allow_404=True):
        quiz = cast(NewQuizRow, _row(raw))
        payload.quizzes.append(quiz)
        # The list endpoint sometimes returns abbreviated rows; settings
        # for some fields (instructions, quiz_settings) require a per-quiz
        # GET. We merge the per-quiz payload over the list row so the
        # most-detailed fields win.
        assignment_id = quiz.get("assignment_id") or quiz.get("id")
        if assignment_id is None:
            log.warning(
                "course %s: new quiz row has neither assignment_id nor id; "
                "skipping items fetch",
                course_id,
            )
            continue

        try:
            full = client.get_json(f"{quizzes_path}/{assignment_id}")
        except Exception as exc:  # noqa: BLE001 — log and continue per project policy
            log.warning(
                "course %s: failed to fetch quiz %s settings: %s",
                course_id,
                assignment_id,
                exc,
            )
        else:
            if isinstance(full, dict):
                # Per-quiz GET overrides/augments the list-row. Cast keeps
                # ty happy — TypedDict.update accepts only TypedDict or
                # tuple-iterables, but the live API may return keys outside
                # our typed schema, which we deliberately preserve.
                quiz_as_dict: dict[str, Any] = cast(dict[str, Any], quiz)
                quiz_as_dict.update(_row(full))

        items_path = f"{quizzes_path}/{assignment_id}/items"
        for raw_item in client.paginate(items_path, allow_404=True):
            item = cast(NewQuizItemRow, _row(raw_item))
            item["quiz_id"] = assignment_id
            payload.items.append(item)

    banks_path = f"/api/quiz/v1/courses/{course_id}/item_banks"
    for raw in client.paginate(banks_path, allow_404=True):
        bank = cast(NewQuizItemBankRow, _row(raw))
        payload.item_banks.append(bank)
        bank_id = bank.get("id")
        if bank_id is None:
            continue
        for raw_item in client.paginate(
            f"/api/quiz/v1/item_banks/{bank_id}/items", allow_404=True
        ):
            item = cast(NewQuizItemBankItemRow, _row(raw_item))
            item["item_bank_id"] = bank_id
            payload.item_bank_items.append(item)

    total = (
        len(payload.quizzes)
        + len(payload.items)
        + len(payload.item_banks)
        + len(payload.item_bank_items)
    )
    msg = (
        f"course {course_id}: fetched {len(payload.quizzes)} new quiz(es), "
        f"{len(payload.items)} item(s), {len(payload.item_banks)} bank(s), "
        f"{len(payload.item_bank_items)} bank item(s)"
    )
    if total > 0:
        log.info(f"[bold yellow]{msg}[/]", extra={"markup": True})
    else:
        log.info(msg)
    return payload


def fetch_account_item_banks(
    client: QuizV1Client, account_id: str
) -> tuple[list[NewQuizItemBankRow], list[NewQuizItemBankItemRow]]:
    """Fetch all item banks at an account and their items.

    Optional companion to :func:`fetch_new_quizzes_for_course`. Callers
    typically only need this if they want to capture banks that exist at
    the account level but aren't referenced by any course yet.
    """
    banks: list[NewQuizItemBankRow] = []
    items: list[NewQuizItemBankItemRow] = []
    banks_path = f"/api/quiz/v1/accounts/{account_id}/item_banks"
    for raw in client.paginate(banks_path, allow_404=True):
        bank = cast(NewQuizItemBankRow, _row(raw))
        banks.append(bank)
        bank_id = bank.get("id")
        if bank_id is None:
            continue
        for raw_item in client.paginate(
            f"/api/quiz/v1/item_banks/{bank_id}/items", allow_404=True
        ):
            item = cast(NewQuizItemBankItemRow, _row(raw_item))
            item["item_bank_id"] = bank_id
            items.append(item)
    return banks, items


def _row(raw: Any) -> dict[str, Any]:
    """Coerce a JSON-decoded value into a plain dict.

    The API consistently returns objects for these endpoints, but the
    cast keeps type checkers happy and gives us a single place to log if
    the assumption is ever violated by an upstream change.
    """
    if not isinstance(raw, dict):
        log.warning("expected dict row, got %r; coercing to empty dict", type(raw).__name__)
        return {}
    return dict(raw)
