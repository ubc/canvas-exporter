"""Tests for the New Quizzes /api/quiz/v1/ fetcher and HTTP client.

These tests are intentionally fixture-driven against stubbed
``requests.Session`` responses — they verify the *plumbing*
(pagination, 429 handling, 404 semantics, payload shape) rather than the
exact field set returned by the live API. Once real fixtures are
recorded against a Canvas instance, additional shape-specific tests
can be layered on top.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from canvas_export.canvas_api._quiz_v1_client import QuizV1Client, QuizV1NotFound
from canvas_export.canvas_api.new_quizzes import fetch_new_quizzes_for_course
from canvas_export.config import CanvasApiConfig


@pytest.fixture
def cfg() -> CanvasApiConfig:
    return CanvasApiConfig(
        base_url="https://canvas.test",
        token="t0ken",
        network_retry_max_attempts=1,
        network_retry_backoff_initial_s=0.0,
        network_retry_backoff_cap_s=0.0,
    )


def _resp(
    body: Any = None,
    *,
    status: int = 200,
    next_url: str | None = None,
    headers: dict[str, str] | None = None,
) -> MagicMock:
    """Build a mock ``requests.Response`` with the given JSON body.

    ``next_url`` populates ``resp.links`` as ``requests`` would after
    parsing a ``Link`` header — i.e. as ``{"next": {"url": ...}}``.
    """
    resp = MagicMock()
    resp.status_code = status
    resp.headers = headers or {}
    resp.json.return_value = body
    resp.links = {"next": {"url": next_url}} if next_url else {}
    if status >= 400 and status != 404:
        import requests

        resp.raise_for_status = MagicMock(side_effect=requests.HTTPError(f"HTTP {status}"))
    else:
        resp.raise_for_status = MagicMock()
    return resp


class _Router:
    """Map (url, params-tuple) → list of responses in order.

    The fetcher hits multiple endpoints in sequence and re-uses some
    paths across pages; a simple url→queue mapping keeps each test's
    expected call sequence explicit.
    """

    def __init__(self, routes: dict[tuple[str, Any], list[MagicMock]]):
        self._routes = {k: list(v) for k, v in routes.items()}
        self.calls: list[tuple[str, Any]] = []

    def __call__(
        self, url: str, *, params: dict[str, Any] | None = None, timeout: float = 0.0
    ) -> MagicMock:
        params_key = tuple(sorted((params or {}).items()))
        key = (url, params_key)
        self.calls.append(key)
        if key in self._routes and self._routes[key]:
            return self._routes[key].pop(0)
        # Allow callers to register a route by URL only (params don't matter).
        for (u, p), queue in self._routes.items():
            if u == url and p == () and queue:
                self.calls.append((u, p))
                return queue.pop(0)
        raise AssertionError(f"unexpected request: {key!r}")


# ---------------------------------------------------------------------------
# Client basics
# ---------------------------------------------------------------------------


def test_get_json_returns_decoded_body(cfg: CanvasApiConfig) -> None:
    client = QuizV1Client(cfg)
    router = _Router({("https://canvas.test/api/quiz/v1/foo", ()): [_resp({"ok": True})]})
    with patch.object(client._session, "get", side_effect=router):
        assert client.get_json("/api/quiz/v1/foo") == {"ok": True}


def test_get_json_404_raises_unless_allowed(cfg: CanvasApiConfig) -> None:
    client = QuizV1Client(cfg)
    router = _Router(
        {("https://canvas.test/api/quiz/v1/missing", ()): [_resp(status=404)]}
    )
    with (
        patch.object(client._session, "get", side_effect=router),
        pytest.raises(QuizV1NotFound),
    ):
        client.get_json("/api/quiz/v1/missing")


def test_get_json_404_allowed_returns_none(cfg: CanvasApiConfig) -> None:
    client = QuizV1Client(cfg)
    router = _Router(
        {("https://canvas.test/api/quiz/v1/missing", ()): [_resp(status=404)]}
    )
    with patch.object(client._session, "get", side_effect=router):
        assert client.get_json("/api/quiz/v1/missing", allow_404=True) is None


def test_paginate_follows_link_next(cfg: CanvasApiConfig) -> None:
    client = QuizV1Client(cfg)
    routes = {
        (
            "https://canvas.test/api/quiz/v1/things",
            (("per_page", 100),),
        ): [_resp([{"id": 1}, {"id": 2}], next_url="https://canvas.test/api/quiz/v1/things?page=2")],
        ("https://canvas.test/api/quiz/v1/things?page=2", ()): [_resp([{"id": 3}])],
    }
    router = _Router(routes)
    with patch.object(client._session, "get", side_effect=router):
        items = list(client.paginate("/api/quiz/v1/things"))
    assert [i["id"] for i in items] == [1, 2, 3]


def test_paginate_404_with_allow_returns_empty(cfg: CanvasApiConfig) -> None:
    client = QuizV1Client(cfg)
    routes = {
        (
            "https://canvas.test/api/quiz/v1/things",
            (("per_page", 100),),
        ): [_resp(status=404)],
    }
    router = _Router(routes)
    with patch.object(client._session, "get", side_effect=router):
        items = list(client.paginate("/api/quiz/v1/things", allow_404=True))
    assert items == []


def test_429_with_retry_after_sleeps_and_retries(cfg: CanvasApiConfig) -> None:
    """A 429 with Retry-After must be honoured inline — the same request
    is retried once after sleeping."""
    client = QuizV1Client(cfg)
    routes = {
        ("https://canvas.test/api/quiz/v1/foo", ()): [
            _resp(status=429, headers={"Retry-After": "0"}),
            _resp({"ok": True}),
        ],
    }
    router = _Router(routes)
    with (
        patch.object(client._session, "get", side_effect=router),
        patch(
            "canvas_export.canvas_api._quiz_v1_client.time.sleep",
        ) as sleep,
    ):
        result = client.get_json("/api/quiz/v1/foo")
    assert result == {"ok": True}
    sleep.assert_called_once()
    assert sleep.call_args.args[0] == 0.0


# ---------------------------------------------------------------------------
# Fetcher integration
# ---------------------------------------------------------------------------


def test_fetch_for_course_with_no_quizzes_returns_empty_payload(
    cfg: CanvasApiConfig,
) -> None:
    client = QuizV1Client(cfg)
    base = "https://canvas.test/api/quiz/v1/courses/100"
    routes = {
        (f"{base}/quizzes", (("per_page", 100),)): [_resp(status=404)],
        (f"{base}/item_banks", (("per_page", 100),)): [_resp(status=404)],
    }
    router = _Router(routes)
    with patch.object(client._session, "get", side_effect=router):
        payload = fetch_new_quizzes_for_course(client, "100")
    assert payload.quizzes == []
    assert payload.items == []
    assert payload.item_banks == []
    assert payload.item_bank_items == []


def test_fetch_for_course_collects_quizzes_items_and_banks(
    cfg: CanvasApiConfig,
) -> None:
    client = QuizV1Client(cfg)
    base = "https://canvas.test/api/quiz/v1/courses/100"
    routes = {
        # List of new quizzes
        (f"{base}/quizzes", (("per_page", 100),)): [
            _resp([{"id": 1, "assignment_id": 7000, "title": "Q1"}])
        ],
        # Per-quiz settings GET (merged onto the list row)
        (f"{base}/quizzes/7000", ()): [
            _resp({"id": 1, "assignment_id": 7000, "title": "Q1", "instructions": "<p>Read</p>"})
        ],
        # Items for that quiz
        (f"{base}/quizzes/7000/items", (("per_page", 100),)): [
            _resp(
                [
                    {"id": 11, "position": 1, "entry_type": "Item", "entry": {}},
                    {"id": 12, "position": 2, "entry_type": "Item", "entry": {}},
                ]
            )
        ],
        # Course-shared item banks
        (f"{base}/item_banks", (("per_page", 100),)): [
            _resp([{"id": 50, "title": "Bank A"}])
        ],
        # Items in that bank
        (
            "https://canvas.test/api/quiz/v1/item_banks/50/items",
            (("per_page", 100),),
        ): [_resp([{"id": 60, "position": 1, "entry_type": "Item", "entry": {}}])],
    }
    router = _Router(routes)
    with patch.object(client._session, "get", side_effect=router):
        payload = fetch_new_quizzes_for_course(client, "100")

    assert len(payload.quizzes) == 1
    # Per-quiz GET merged its fields onto the list-row.
    assert payload.quizzes[0]["instructions"] == "<p>Read</p>"
    # quiz_id is set synthetically on items from the parent's assignment_id.
    assert [i["quiz_id"] for i in payload.items] == [7000, 7000]
    assert [i["id"] for i in payload.items] == [11, 12]
    assert payload.item_banks[0]["id"] == 50
    # item_bank_id is set synthetically on bank items.
    assert payload.item_bank_items[0]["item_bank_id"] == 50
