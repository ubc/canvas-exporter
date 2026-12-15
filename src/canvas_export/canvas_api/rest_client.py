"""Hand-rolled rate-limit-aware Canvas REST client used by the
``submissions`` subcommand.

The pipeline subcommand uses ``canvasapi`` (via ``canvas_api.client``) for
Content Exports + Quiz LTI; the submissions subcommand needs features
``canvasapi`` doesn't expose: ``X-Rate-Limit-Remaining`` budget gating,
``Link``-header-driven parallel pagination fan-out, and DocViewer / Canvadocs
JWT-based session resolution. Both clients coexist in this package.

Ported verbatim from the standalone ``canvas-assignment-submission-download``
project; behaviour-preserving (no signature or semantics changes).
"""

from __future__ import annotations

import base64
import concurrent.futures
import json
import logging
import random
import re
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import requests
from requests.adapters import HTTPAdapter

log = logging.getLogger(__name__)

_LINK_RE = re.compile(r'<([^>]+)>;\s*rel="([^"]+)"')
_PAGE_PARAM_RE = re.compile(r"([?&])page=\d+")
_PAGINATE_WORKERS = 8


class CanvasError(RuntimeError):
    def __init__(self, status: int, url: str, body: str):
        super().__init__(f"{status} {url}: {body[:200]}")
        self.status = status
        self.url = url
        self.body = body


def _parse_links(header: str | None) -> dict[str, str]:
    if not header:
        return {}
    return {rel: url for url, rel in _LINK_RE.findall(header)}


def _extract_page_num(url: str) -> int | None:
    m = re.search(r"[?&]page=(\d+)", url)
    return int(m.group(1)) if m else None


def _with_page(url: str, page: int) -> str:
    return _PAGE_PARAM_RE.sub(rf"\1page={page}", url, count=1)


@dataclass
class CanvadocsSession:
    """A resolved DocViewer session for one submission attachment.

    ``session_jwt`` doubles as the Bearer token for the DocViewer (canvadocs)
    ``v2`` API; ``document_id`` is the ``d`` claim decoded from that JWT.
    """

    host: str
    session_jwt: str
    document_id: str


def _jwt_payload(token: str) -> dict:
    try:
        seg = token.split(".")[1]
        seg += "=" * (-len(seg) % 4)
        return json.loads(base64.urlsafe_b64decode(seg))
    except Exception:
        return {}


def _first_url(obj: Any) -> str | None:
    if isinstance(obj, str):
        return obj if obj.startswith(("http://", "https://")) else None
    if isinstance(obj, dict):
        for v in obj.values():
            found = _first_url(v)
            if found:
                return found
    elif isinstance(obj, list):
        for v in obj:
            found = _first_url(v)
            if found:
                return found
    return None


class CanvasClient:
    def __init__(
        self,
        api_url: str,
        token: str,
        max_retries: int = 5,
        timeout: float = 60.0,
        pool_size: int = 256,
    ):
        self.base = api_url.rstrip("/")
        self.token = token
        self.max_retries = max_retries
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers["Authorization"] = f"Bearer {token}"
        self.session.headers["Accept"] = "application/json+canvas-string-ids"
        adapter = HTTPAdapter(pool_connections=pool_size, pool_maxsize=pool_size)
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)
        self._rate_lock = threading.Lock()
        self._next_allowed = 0.0

    def _respect_cost(self, resp: requests.Response) -> None:
        try:
            remaining = float(resp.headers.get("X-Rate-Limit-Remaining", "999"))
        except ValueError:
            remaining = 999.0
        if remaining < 100.0:
            with self._rate_lock:
                self._next_allowed = max(self._next_allowed, time.monotonic() + 1.0)
            log.warning(
                "rate budget low: remaining=%.0f — injecting 1s global cooldown",
                remaining,
            )

    def _await_rate(self) -> None:
        with self._rate_lock:
            wait = self._next_allowed - time.monotonic()
        if wait > 0:
            time.sleep(wait)

    def _abs(self, url: str) -> str:
        if url.startswith("http://") or url.startswith("https://"):
            return url
        if url.startswith("/"):
            return self.base + url
        return f"{self.base}/api/v1/{url.lstrip('/')}"

    def request(
        self,
        method: str,
        url: str,
        *,
        params: Any = None,
        json: Any = None,
        stream: bool = False,
        allow_status: tuple[int, ...] = (),
        headers: dict | None = None,
        allow_redirects: bool = True,
    ) -> requests.Response:
        absurl = self._abs(url)
        for attempt in range(self.max_retries + 1):
            self._await_rate()
            t0 = time.monotonic()
            try:
                resp = self.session.request(
                    method, absurl, params=params, json=json,
                    stream=stream, timeout=self.timeout, headers=headers,
                    allow_redirects=allow_redirects,
                )
            except (requests.ConnectionError, requests.Timeout) as e:
                if attempt >= self.max_retries:
                    raise CanvasError(0, absurl, str(e)) from e
                backoff = min(2 ** attempt, 16) + random.random()
                log.warning("conn error %s — retry in %.1fs", e, backoff)
                time.sleep(backoff)
                continue

            if not stream:
                elapsed = time.monotonic() - t0
                if elapsed > 5.0:
                    log.warning("slow %s %s took %.1fs", method, absurl, elapsed)

            self._respect_cost(resp)

            if resp.status_code in allow_status:
                return resp
            if resp.status_code == 429:
                retry_after = float(resp.headers.get("Retry-After", "5"))
                log.warning("429 rate-limited on %s — sleeping %.1fs", absurl, retry_after)
                time.sleep(retry_after)
                continue
            if 500 <= resp.status_code < 600 and attempt < self.max_retries:
                backoff = min(2 ** attempt, 16) + random.random()
                log.warning("%d on %s — retry in %.1fs", resp.status_code, absurl, backoff)
                time.sleep(backoff)
                continue
            if resp.status_code >= 400:
                raise CanvasError(resp.status_code, absurl, resp.text)
            return resp
        raise CanvasError(0, absurl, "exhausted retries")

    def get_json(self, url: str, *, params: Any = None, allow_status: tuple[int, ...] = ()) -> Any:
        resp = self.request("GET", url, params=params, allow_status=allow_status)
        if resp.status_code in allow_status:
            return None
        return resp.json()

    def get_paginated(self, url: str, *, params: dict | None = None) -> Iterator[Any]:
        params = dict(params or {})
        params.setdefault("per_page", 100)

        resp = self.request("GET", url, params=params)
        data = resp.json()
        if not isinstance(data, list):
            yield data
            return
        for item in data:
            yield item

        links = _parse_links(resp.headers.get("Link"))
        next_url = links.get("next")
        if not next_url:
            return

        last_url = links.get("last")
        last_page = _extract_page_num(last_url) if last_url else None

        if last_page and last_page > 1:
            page_urls = [_with_page(last_url, p) for p in range(2, last_page + 1)]

            def _fetch(u: str) -> Any:
                return self.request("GET", u).json()

            with concurrent.futures.ThreadPoolExecutor(
                max_workers=min(_PAGINATE_WORKERS, len(page_urls)),
                thread_name_prefix="paginate",
            ) as ex:
                for page_data in ex.map(_fetch, page_urls):
                    if isinstance(page_data, list):
                        for item in page_data:
                            yield item
                    elif page_data is not None:
                        yield page_data
            return

        while next_url:
            resp = self.request("GET", next_url)
            data = resp.json()
            if isinstance(data, list):
                for item in data:
                    yield item
            else:
                yield data
            links = _parse_links(resp.headers.get("Link"))
            next_url = links.get("next")

    # ------------- domain helpers -------------

    def get_course(self, course_id: int) -> dict:
        return self.get_json(f"courses/{course_id}", params={"include[]": ["term", "total_students"]})

    def list_courses_for_account(self, account_id: int, term_id: int | None = None) -> Iterator[dict]:
        params: dict[str, Any] = {"include[]": ["term"], "per_page": 100}
        if term_id is not None:
            params["enrollment_term_id"] = term_id
        yield from self.get_paginated(f"accounts/{account_id}/courses", params=params)

    def list_my_courses(self) -> Iterator[dict]:
        yield from self.get_paginated("courses", params={"per_page": 100, "include[]": ["term"]})

    def bulk_course_submissions(self, course_id: int) -> Iterator[dict]:
        params = {
            "student_ids[]": "all",
            "include[]": [
                "submission_comments",
                "rubric_assessment",
                "assignment",
                "user",
                "submission_history",
                "group",
            ],
            # Not "grouped": Canvas groups the answer by student whenever it is present,
            # "false" included, and the records are then nested where nothing reads them.
            "per_page": 100,
        }
        yield from self.get_paginated(
            f"courses/{course_id}/students/submissions", params=params
        )

    def list_assignment_submissions(self, course_id: int, assignment_id: int) -> Iterator[dict]:
        params = {
            "include[]": [
                "submission_comments",
                "rubric_assessment",
                "user",
                "submission_history",
                "group",
            ],
            "per_page": 100,
        }
        yield from self.get_paginated(
            f"courses/{course_id}/assignments/{assignment_id}/submissions",
            params=params,
        )

    def list_course_assignments(self, course_id: int) -> Iterator[dict]:
        yield from self.get_paginated(
            f"courses/{course_id}/assignments",
            params={"include[]": ["all_dates", "rubric"], "per_page": 100},
        )

    def list_discussion_topics(self, course_id: int) -> Iterator[dict]:
        yield from self.get_paginated(f"courses/{course_id}/discussion_topics")

    def get_discussion_view(self, course_id: int, topic_id: int) -> dict:
        return self.get_json(f"courses/{course_id}/discussion_topics/{topic_id}/view")

    def list_quizzes(self, course_id: int) -> Iterator[dict]:
        yield from self.get_paginated(f"courses/{course_id}/quizzes")

    def list_quiz_submissions(self, course_id: int, quiz_id: int) -> Iterator[dict]:
        params = {"include[]": ["user", "submission"], "per_page": 100}
        next_url: str | None = self._abs(
            f"courses/{course_id}/quizzes/{quiz_id}/submissions"
        )
        next_params: dict | None = params
        while next_url:
            resp = self.request("GET", next_url, params=next_params)
            payload = resp.json()
            yield from payload.get("quiz_submissions", [])
            links = _parse_links(resp.headers.get("Link"))
            next_url = links.get("next")
            next_params = None

    def list_quiz_submission_questions(self, quiz_submission_id: int) -> list[dict]:
        data = self.get_json(f"quiz_submissions/{quiz_submission_id}/questions")
        return data.get("quiz_submission_questions", []) if isinstance(data, dict) else []

    def list_assignment_peer_reviews(self, course_id: int, assignment_id: int) -> Iterator[dict]:
        yield from self.get_paginated(
            f"courses/{course_id}/assignments/{assignment_id}/peer_reviews",
            params={"include[]": ["submission_comments", "user"], "per_page": 100},
        )

    def list_course_groups(self, course_id: int) -> Iterator[dict]:
        yield from self.get_paginated(
            f"courses/{course_id}/groups",
            params={"include[]": ["users", "group_category"], "per_page": 100},
        )

    def list_course_enrollments(self, course_id: int) -> Iterator[dict]:
        params = {
            "type[]": "StudentEnrollment",
            "state[]": ["active", "invited", "completed"],
            "include[]": ["user"],
            "per_page": 100,
        }
        yield from self.get_paginated(f"courses/{course_id}/enrollments", params=params)

    def list_course_sections(self, course_id: int) -> Iterator[dict]:
        yield from self.get_paginated(f"courses/{course_id}/sections")

    def create_quiz_report(
        self,
        course_id: int,
        quiz_id: int,
        report_type: str,
        *,
        include_all_versions: bool = True,
    ) -> dict:
        body = {
            "quiz_report": {
                "report_type": report_type,
                "includes_all_versions": include_all_versions,
            }
        }
        resp = self.request(
            "POST",
            f"courses/{course_id}/quizzes/{quiz_id}/reports",
            json=body,
            allow_status=(400, 403, 404),
        )
        if resp.status_code in (400, 403, 404):
            raise CanvasError(resp.status_code, resp.url, resp.text)
        return resp.json()

    def get_quiz_report(self, course_id: int, quiz_id: int, report_id: int) -> dict:
        return self.get_json(f"courses/{course_id}/quizzes/{quiz_id}/reports/{report_id}")

    def poll_progress(
        self,
        progress_url: str,
        *,
        max_wait: float = 180.0,
        interval: float = 2.0,
    ) -> dict:
        deadline = time.monotonic() + max_wait
        last: dict = {}
        while time.monotonic() < deadline:
            last = self.get_json(progress_url) or {}
            state = last.get("workflow_state")
            if state in ("completed", "failed"):
                return last
            time.sleep(interval)
        return last

    _SESSION_RE = re.compile(r"^(https?://[^/]+)/\d+/sessions/([^/]+)/view")
    _JWT_RE = re.compile(r"eyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")

    def resolve_canvadocs_session(self, preview_url: str) -> CanvadocsSession | None:
        if not preview_url:
            return None
        resp = self.request(
            "GET",
            preview_url,
            allow_redirects=False,
            allow_status=(400, 401, 403, 404),
        )
        if resp.status_code >= 400:
            return None
        loc = resp.headers.get("Location")
        if not loc:
            return None
        m = self._SESSION_RE.match(loc)
        if not m:
            return None
        host, url_jwt = m.group(1), m.group(2)
        doc_id = _jwt_payload(url_jwt).get("d")
        if not doc_id:
            return None

        api_jwt: str | None = None
        try:
            view = self.request(
                "GET", loc,
                headers={"Authorization": None},
                allow_status=(400, 401, 403, 404),
            )
            if view.status_code < 400:
                for tok in self._JWT_RE.findall(view.text):
                    payload = _jwt_payload(tok)
                    if payload.get("d") == doc_id and "jti" not in payload:
                        api_jwt = tok
                        break
        except CanvasError as e:
            log.info("canvadocs /view fetch failed for doc=%s: %s", doc_id, e)
        if not api_jwt:
            log.info("canvadocs: no API token in /view page for doc=%s", doc_id)
            return None
        return CanvadocsSession(host=host, session_jwt=api_jwt, document_id=str(doc_id))

    def get_merged_document_url(self, session: CanvadocsSession) -> str | None:
        hdrs = {"Authorization": f"Bearer {session.session_jwt}", "Accept": "*/*"}
        base = f"{session.host}/v2/documents/{session.document_id}/merged-documents"

        resp = self.request("POST", base, headers=hdrs, allow_status=(400, 401, 403, 404))
        if resp.status_code >= 400:
            return None
        job = resp.json() if resp.content else {}
        job_id = (
            job.get("mergedDocumentId")
            or job.get("id")
            or job.get("merge_id")
            or job.get("job_id")
        )
        if not job_id:
            log.info("merged-documents: no job id for doc=%s: %s", session.document_id, job)
            return None

        ready_url = f"{base}/{job_id}/is_ready"
        deadline = time.monotonic() + 120.0
        ready = False
        while time.monotonic() < deadline:
            try:
                r = self.request("GET", ready_url, headers=hdrs, allow_status=(401, 403, 404))
            except CanvasError as e:
                log.info("merged-documents is_ready retry doc=%s: %s", session.document_id, e)
                time.sleep(2.0)
                continue
            if r.status_code >= 400:
                return None
            data = r.json() if r.content else {}
            if data is True or (isinstance(data, dict) and (data.get("is_ready") or data.get("ready"))):
                ready = True
                break
            time.sleep(1.5)
        if not ready:
            log.info("merged-documents: is_ready timed out for doc=%s", session.document_id)
            return None

        r = self.request(
            "POST",
            f"{base}/{job_id}/single-use-download-link",
            headers=hdrs,
            allow_status=(400, 401, 403, 404),
        )
        if r.status_code >= 400:
            return None
        link = r.json() if r.content else {}
        url = link.get("singleUseDownloadUrl") if isinstance(link, dict) else None
        url = url or _first_url(link)
        if not url:
            log.info("merged-documents: no URL in link response doc=%s: %s", session.document_id, link)
            return None
        if url.startswith("/"):
            url = session.host + url
        return url

    def new_quizzes_request(
        self,
        method: str,
        path: str,
        *,
        params: Any = None,
        json: Any = None,
        allow_status: tuple[int, ...] = (),
    ) -> requests.Response:
        url = path if path.startswith("/") else f"/api/quiz/v1/{path.lstrip('/')}"
        return self.request(method, url, params=params, json=json, allow_status=allow_status)

    def quiz_api_request(
        self,
        method: str,
        url: str,
        *,
        bearer: str,
        params: Any = None,
        json: Any = None,
        stream: bool = False,
        allow_status: tuple[int, ...] = (),
    ) -> requests.Response:
        if not url.startswith("http"):
            raise ValueError("quiz_api_request requires an absolute URL")
        headers = {
            "Authorization": f"Bearer {bearer}",
            "Accept": "application/json",
        }
        return self.request(
            method, url, params=params, json=json, stream=stream,
            allow_status=allow_status, headers=headers,
        )
