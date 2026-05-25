"""Thin HTTP client for Canvas's ``/api/quiz/v1/`` (New Quizzes) namespace.

The :mod:`canvasapi` package doesn't model these routes, and calling them
through its private ``_requester`` would mean stuffing raw URLs through a
non-public interface. A small ``requests.Session`` keeps headers, auth,
and retry centralised, and reuses
:func:`canvas_export.canvas_api.content_export._with_network_retry` (the
same exponential-backoff helper the content-export path already uses for
transient failures).

Pagination follows Canvas's standard ``Link`` header convention —
``requests`` exposes ``resp.links`` natively. ``429`` responses with a
``Retry-After`` are honoured inline, separate from the network-retry
helper (which is for transient connect/SSL errors, not server-directed
throttling).
"""

from __future__ import annotations

import logging
import time
from collections.abc import Iterator
from typing import Any

import requests

from canvas_export.canvas_api.content_export import _with_network_retry
from canvas_export.config import CanvasApiConfig

log = logging.getLogger(__name__)

DEFAULT_PER_PAGE = 100
DEFAULT_TIMEOUT_S = 30.0
# Bound on Retry-After to avoid pathologically long sleeps from a
# misconfigured server. Canvas's published guidance keeps Retry-After under
# a minute in practice; 120s is generous.
MAX_RETRY_AFTER_S = 120.0


class QuizV1NotFound(LookupError):
    """Raised for 404 on a resource we expected to exist (e.g. a specific
    quiz or item bank). 404 on a *list* endpoint is treated as "no items"
    by the fetcher and does not raise."""


class QuizV1Client:
    """Bearer-auth client for ``/api/quiz/v1/`` calls.

    Build one per worker thread (``requests.Session`` is not safely
    shared across threads). Reuses ``cfg.token`` and ``cfg.base_url`` from
    the existing Canvas-API config so callers don't need a second token.
    """

    def __init__(self, cfg: CanvasApiConfig, *, timeout_s: float = DEFAULT_TIMEOUT_S) -> None:
        self._cfg = cfg
        self._base = cfg.base_url.rstrip("/")
        self._timeout_s = timeout_s
        self._session = requests.Session()
        self._session.headers.update(
            {
                "Authorization": f"Bearer {cfg.token}",
                "Accept": "application/json",
            }
        )

    def close(self) -> None:
        self._session.close()

    def __enter__(self) -> QuizV1Client:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    # ---- public surface ----------------------------------------------------

    def get_json(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        allow_404: bool = False,
    ) -> Any:
        """GET ``path`` (relative to base URL) and return decoded JSON.

        ``allow_404=True`` makes a 404 return ``None`` instead of raising —
        appropriate for list endpoints where "course has no New Quizzes"
        is a normal answer. Other 4xx/5xx still raise.
        """
        url = self._url(path)
        op_name = f"GET {path}"

        def _do() -> Any:
            resp = self._request_once(url, params=params)
            if resp.status_code == 404:
                if allow_404:
                    return None
                raise QuizV1NotFound(url)
            resp.raise_for_status()
            return resp.json()

        return _with_network_retry(op_name, _do, self._cfg)

    def paginate(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        allow_404: bool = False,
    ) -> Iterator[Any]:
        """Yield each result from a paginated ``/api/quiz/v1/`` endpoint.

        Follows ``Link: rel="next"`` until exhausted. Each page's JSON body
        is expected to be a list; non-list bodies yield their single item.
        ``allow_404`` applies to the first page only.
        """
        url: str | None = self._url(path)
        first_params: dict[str, Any] | None = {"per_page": DEFAULT_PER_PAGE}
        if params:
            first_params = {**first_params, **params}

        page_index = 0
        while url is not None:
            op_name = f"GET {path}" if page_index == 0 else f"GET (page {page_index + 1}) {path}"
            is_first_page = page_index == 0

            result = _with_network_retry(
                op_name,
                lambda u=url, p=first_params, f=is_first_page: self._paginate_one(
                    u, p, allow_404 if f else False
                ),
                self._cfg,
            )
            if result is None:
                # 404 on the first page with allow_404=True → no content.
                return
            body, next_url = result

            if isinstance(body, list):
                yield from body
            else:
                yield body

            url = next_url
            first_params = None  # cursor URLs already include per_page
            page_index += 1

    def _paginate_one(
        self,
        url: str,
        params: dict[str, Any] | None,
        allow_404: bool,
    ) -> tuple[Any, str | None] | None:
        """Fetch one page; return ``(body, next_url)`` or ``None`` for a
        permitted 404 sentinel. Lives outside :meth:`paginate` so the
        loop body doesn't define a closure over the loop variable."""
        resp = self._request_once(url, params=params)
        if resp.status_code == 404:
            if allow_404:
                return None
            raise QuizV1NotFound(url)
        resp.raise_for_status()
        next_url = resp.links.get("next", {}).get("url")
        return resp.json(), next_url

    # ---- internals ---------------------------------------------------------

    def _url(self, path: str) -> str:
        if path.startswith("http://") or path.startswith("https://"):
            return path
        if not path.startswith("/"):
            path = "/" + path
        return f"{self._base}{path}"

    def _request_once(
        self,
        url: str,
        *,
        params: dict[str, Any] | None,
    ) -> requests.Response:
        """Issue one GET, honouring 429+Retry-After inline.

        Server-directed throttling is intentionally outside
        ``_with_network_retry`` — that helper is for transient
        connect/SSL/timeout errors with exponential backoff, not for
        polite waits on a Retry-After header. We sleep here and retry the
        single request; if it 429s again we surface it via raise_for_status.
        """
        resp = self._session.get(url, params=params, timeout=self._timeout_s)
        if resp.status_code != 429:
            return resp

        retry_after = _parse_retry_after(resp.headers.get("Retry-After"))
        log.info("429 on %s; sleeping %.1fs per Retry-After", url, retry_after)
        time.sleep(retry_after)
        return self._session.get(url, params=params, timeout=self._timeout_s)


def _parse_retry_after(value: str | None) -> float:
    if not value:
        return 1.0
    try:
        seconds = float(value)
    except ValueError:
        # HTTP-date format is allowed by RFC 7231 but Canvas uses integer
        # seconds in practice; fall back to a small default if we hit one.
        return 5.0
    return max(0.0, min(seconds, MAX_RETRY_AFTER_S))
