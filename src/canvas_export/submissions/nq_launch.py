"""Headless New Quizzes LTI 1.3 launch — mints a quiz-api bearer credential.

The "Export CSV" button on a New Quiz's Reports tab does not hit the Canvas
REST API. It hits the New Quizzes microservice ("quiz-api") on a separate host
(`<inst>.quiz-api-<region>-prod.instructure.com`), which only accepts a
short-lived JWT minted during the New Quizzes LTI 1.3 launch — the Canvas API
token does not authenticate there.

This module replicates that launch headlessly. See the source for the full
description of the OIDC chain and bearer-candidate harvesting heuristics;
behaviour is unchanged from the standalone project.
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests

try:
    import jwt as _jwt
except ImportError:  # pragma: no cover
    _jwt = None

from canvas_export.canvas_api.rest_client import CanvasClient, CanvasError

log = logging.getLogger(__name__)

_JWT_RE = re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")
_QUIZ_API_HOST_RE = re.compile(r"[A-Za-z0-9.-]*quiz-api[A-Za-z0-9.-]*\.instructure\.com")
_BUILD_ID_RE = re.compile(r"/build/([0-9a-fA-F-]+)")
_QUIZ_ID_RE = re.compile(r"/api/quizzes/([0-9a-fA-F-]+)")

_LTI_CUSTOM_CLAIM = "https://purl.imsglobal.org/spec/lti/claim/custom"
_LTI_RESOURCE_LINK_CLAIM = "https://purl.imsglobal.org/spec/lti/claim/resource_link"

_MAX_HOPS = 12


class NQLaunchError(RuntimeError):
    def __init__(self, stage: str, message: str, *, url: str = "", status: int = 0):
        detail = f"[{stage}] {message}"
        if url:
            detail += f" (url={url}"
            detail += f", status={status})" if status else ")"
        super().__init__(detail)
        self.stage = stage
        self.url = url
        self.status = status


@dataclass
class NQLaunch:
    assignment_id: int
    quiz_api_base: str | None
    nq_quiz_id: str | None
    bearer_candidates: list[str]
    launch_params: dict = field(default_factory=dict)
    claims: dict = field(default_factory=dict)
    expires_at: float = 0.0
    working_bearer: str | None = None

    def is_expired(self) -> bool:
        return self.expires_at > 0 and time.time() >= self.expires_at - 60

    @property
    def usable(self) -> bool:
        return bool(self.quiz_api_base and self.nq_quiz_id and self.bearer_candidates)

    def bearers_to_try(self) -> list[str]:
        if self.working_bearer:
            return [self.working_bearer]
        return self.bearer_candidates


class _FormParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.forms: list[dict] = []
        self._cur: dict | None = None

    def handle_starttag(self, tag: str, attrs: list) -> None:
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "form":
            self._cur = {
                "action": a.get("action", ""),
                "method": (a.get("method") or "post").upper(),
                "fields": {},
            }
            self.forms.append(self._cur)
        elif tag == "input" and self._cur is not None and a.get("name"):
            self._cur["fields"][a["name"]] = a.get("value", "")

    def handle_endtag(self, tag: str) -> None:
        if tag == "form":
            self._cur = None


def _autosubmit_form(html: str) -> dict | None:
    parser = _FormParser()
    try:
        parser.feed(html)
    except Exception:
        return None
    forms = [f for f in parser.forms if f["fields"]]
    if not forms:
        return None
    for f in forms:
        if "id_token" in f["fields"]:
            return f
    return forms[0]


def _decode_jwt(token: str) -> dict:
    if _jwt is None:
        raise NQLaunchError("token_exchange", "PyJWT is not installed")
    try:
        return _jwt.decode(token, options={"verify_signature": False})
    except Exception as e:
        raise NQLaunchError("token_exchange", f"could not decode id_token: {e}") from e


def _extract_js_object(html: str, var_name: str) -> dict | None:
    idx = html.find(var_name)
    while idx != -1:
        brace = html.find("{", idx + len(var_name))
        eq = html.find("=", idx + len(var_name))
        if brace == -1 or eq == -1 or eq > brace:
            idx = html.find(var_name, idx + 1)
            continue
        depth = 0
        in_str = False
        esc = False
        for i in range(brace, len(html)):
            ch = html[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            elif ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(html[brace:i + 1])
                    except ValueError:
                        break
        idx = html.find(var_name, idx + 1)
    return None


def _iter_strings(obj) -> list[str]:
    out: list[str] = []
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            out.extend(_iter_strings(v))
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            out.extend(_iter_strings(v))
    return out


class NQLaunchSession:
    def __init__(self, client: CanvasClient, course_id: int):
        self.client = client
        self.course_id = course_id
        self._lock = threading.Lock()
        self._tool_id: int | None = None
        self._launches: dict[int, NQLaunch] = {}
        self._launch_locks: dict[int, threading.Lock] = {}
        self._timeout = getattr(client, "timeout", 60.0)
        dump = os.getenv("NQ_LAUNCH_DUMP_DIR")
        self._dump_dir = Path(dump) if dump else None
        self._dump_seq = 0

    def prepare(self, assignment_id: int, *, force: bool = False) -> NQLaunch:
        with self._lock:
            lock = self._launch_locks.setdefault(assignment_id, threading.Lock())
        with lock:
            cached = self._launches.get(assignment_id)
            if cached is not None and not force and not cached.is_expired():
                return cached
            launch = self._do_launch(assignment_id)
            self._launches[assignment_id] = launch
            return launch

    def quiz_id_for_assignment(self, assignment: dict) -> str | None:
        a_id = assignment.get("id")
        if a_id is None:
            return None
        try:
            return self.prepare(int(a_id)).nq_quiz_id
        except NQLaunchError:
            return None

    def _do_launch(self, assignment_id: int) -> NQLaunch:
        tool_id = self._tool_id_cached()
        launch_url = self._sessionless_launch_url(tool_id, assignment_id)

        sess = requests.Session()
        sess.headers["User-Agent"] = "canvas-exporter/nq-launch"
        id_token, final_resp, quiz_lti_host = self._drive_oidc(sess, launch_url)

        body = final_resp.text if final_resp is not None else ""
        launch_params = _extract_js_object(body, "launch_params") or {}
        claims = _decode_jwt(id_token) if id_token else {}
        if launch_params:
            log.debug("nq_launch a=%s launch_params keys: %s",
                      assignment_id, sorted(launch_params.keys()))
        if claims:
            log.debug("nq_launch a=%s id_token claims: %s",
                      assignment_id, sorted(claims.keys()))

        quiz_api_base = self._derive_quiz_api_base(quiz_lti_host, claims, body)
        nq_quiz_id = self._extract_quiz_id(launch_params, claims, body)
        bearers = self._bearer_candidates(launch_params, id_token, final_resp, body)

        if not bearers:
            raise NQLaunchError(
                "token_exchange",
                "no quiz-api access token found in launched page or id_token",
            )

        launch = NQLaunch(
            assignment_id=assignment_id,
            quiz_api_base=quiz_api_base,
            nq_quiz_id=nq_quiz_id,
            bearer_candidates=bearers,
            launch_params=launch_params,
            claims=claims,
            expires_at=self._expiry(launch_params, claims),
        )
        log.debug(
            "nq_launch a=%s ready: quiz_api_base=%s nq_quiz_id=%s candidates=%d",
            assignment_id, quiz_api_base, nq_quiz_id, len(bearers),
        )
        return launch

    @staticmethod
    def _expiry(launch_params: dict, claims: dict) -> float:
        for token in (launch_params.get("launch_token"),):
            if isinstance(token, str) and token.count(".") == 2:
                try:
                    exp = _decode_jwt(token).get("exp")
                    if isinstance(exp, (int, float)):
                        return float(exp)
                except NQLaunchError:
                    pass
        exp = claims.get("exp")
        return float(exp) if isinstance(exp, (int, float)) else 0.0

    def _tool_id_cached(self) -> int:
        with self._lock:
            if self._tool_id is not None:
                return self._tool_id
        tool_id = self._discover_tool_id()
        with self._lock:
            self._tool_id = tool_id
        return tool_id

    def _discover_tool_id(self) -> int:
        try:
            tools = list(self.client.get_paginated(
                f"courses/{self.course_id}/external_tools",
                params={"include_parents": "true", "per_page": 100},
            ))
        except CanvasError as e:
            raise NQLaunchError("find_tool", f"could not list external tools: {e}") from e

        def _is_nq(tool: dict) -> bool:
            blob = " ".join(str(tool.get(k, "")) for k in
                            ("name", "domain", "url", "tool_id")).lower()
            return "quiz-lti" in blob or "quizzes 2" in blob or "new quiz" in blob

        for tool in tools:
            if _is_nq(tool):
                log.debug("nq_launch found NQ tool id=%s name=%r domain=%r",
                          tool.get("id"), tool.get("name"), tool.get("domain"))
                return int(tool["id"])
        raise NQLaunchError(
            "find_tool",
            f"no New Quizzes LTI tool found among {len(tools)} external tool(s)",
        )

    def _sessionless_launch_url(self, tool_id: int, assignment_id: int) -> str:
        params = {
            "id": tool_id,
            "launch_type": "assessment",
            "assignment_id": assignment_id,
        }
        try:
            resp = self.client.request(
                "GET",
                f"courses/{self.course_id}/external_tools/sessionless_launch",
                params=params,
                allow_status=(400, 401, 403, 404, 422),
            )
        except CanvasError as e:
            raise NQLaunchError("sessionless_launch", str(e)) from e
        if resp.status_code >= 400:
            raise NQLaunchError(
                "sessionless_launch", resp.text[:300],
                url=resp.url, status=resp.status_code,
            )
        url = (resp.json() or {}).get("url")
        if not url:
            raise NQLaunchError("sessionless_launch", "response had no 'url'")
        log.debug("nq_launch a=%s sessionless launch url host=%s",
                  assignment_id, urlparse(url).netloc)
        return url

    def _drive_oidc(self, sess: requests.Session, start_url: str):
        url, method, data = start_url, "GET", None
        id_token: str | None = None
        quiz_lti_host: str | None = None
        last: requests.Response | None = None

        for hop in range(_MAX_HOPS):
            try:
                resp = sess.request(
                    method, url, data=data, allow_redirects=False,
                    timeout=self._timeout,
                )
            except requests.RequestException as e:
                raise NQLaunchError("oidc", f"request failed: {e}", url=url) from e
            last = resp
            self._dump(f"hop{hop}_{method}", resp)
            log.debug("nq_launch oidc hop %d: %s %s -> %d",
                      hop, method, urlparse(url).netloc + urlparse(url).path,
                      resp.status_code)

            if resp.status_code in (301, 302, 303, 307, 308):
                loc = resp.headers.get("Location")
                if not loc:
                    raise NQLaunchError("oidc", "redirect without Location",
                                        url=url, status=resp.status_code)
                url, method, data = urljoin(url, loc), "GET", None
                continue

            ctype = resp.headers.get("Content-Type", "")
            form = _autosubmit_form(resp.text) if "html" in ctype else None
            if form is not None:
                if "id_token" in form["fields"]:
                    id_token = form["fields"]["id_token"]
                action = urljoin(url, form["action"])
                if "quiz-lti" in urlparse(action).netloc:
                    quiz_lti_host = urlparse(action).netloc
                log.debug("nq_launch oidc hop %d: auto-post form -> %s (fields: %s)",
                          hop, urlparse(action).netloc, sorted(form["fields"]))
                url, method, data = action, form["method"], form["fields"]
                continue

            return id_token, resp, quiz_lti_host

        raise NQLaunchError("oidc", f"exceeded {_MAX_HOPS} hops", url=url,
                            status=last.status_code if last else 0)

    @staticmethod
    def _derive_quiz_api_base(quiz_lti_host: str | None, claims: dict,
                              body: str) -> str | None:
        m = _QUIZ_API_HOST_RE.search(body or "")
        if m:
            return "https://" + m.group(0)
        for s in _iter_strings(claims):
            cm = _QUIZ_API_HOST_RE.search(s)
            if cm:
                return "https://" + cm.group(0)
        if quiz_lti_host and "quiz-lti" in quiz_lti_host:
            return "https://" + quiz_lti_host.replace("quiz-lti", "quiz-api")
        return None

    @staticmethod
    def _extract_quiz_id(launch_params: dict, claims: dict,
                         body: str) -> str | None:
        launch_url = launch_params.get("launch_url")
        if isinstance(launch_url, str):
            m = _BUILD_ID_RE.search(launch_url)
            if m:
                return m.group(1)
        for rx in (_BUILD_ID_RE, _QUIZ_ID_RE):
            m = rx.search(body or "")
            if m:
                return m.group(1)
        custom = claims.get(_LTI_CUSTOM_CLAIM)
        if isinstance(custom, dict):
            for key, val in custom.items():
                kl = key.lower()
                if "quiz" in kl and "id" in kl and val:
                    return str(val)
        rl = claims.get(_LTI_RESOURCE_LINK_CLAIM)
        if isinstance(rl, dict) and rl.get("id"):
            return str(rl["id"])
        return None

    @staticmethod
    def _bearer_candidates(launch_params: dict, id_token: str | None,
                           final_resp, body: str) -> list[str]:
        candidates: list[str] = []
        seen: set[str] = set()

        def _add(tok) -> None:
            if isinstance(tok, str) and tok and tok not in seen and len(tok) > 20:
                seen.add(tok)
                candidates.append(tok)

        _add(launch_params.get("access_token"))
        for key, val in launch_params.items():
            kl = key.lower()
            if kl in ("launch_token", "rcs_jwt") or not isinstance(val, str):
                continue
            if "token" in kl or "jwt" in kl:
                _add(val)
        _add(id_token)
        for m in _JWT_RE.finditer(body or ""):
            _add(m.group(0))
        return candidates

    def _dump(self, label: str, resp: requests.Response) -> None:
        if self._dump_dir is None:
            return
        try:
            self._dump_dir.mkdir(parents=True, exist_ok=True)
            with self._lock:
                seq = self._dump_seq
                self._dump_seq += 1
            path = self._dump_dir / f"{seq:02d}_{label}_{resp.status_code}.txt"
            header = (
                f"{resp.request.method} {resp.url}\n"
                f"status: {resp.status_code}\n"
                f"location: {resp.headers.get('Location', '')}\n"
                f"set-cookie names: "
                f"{[c.name for c in resp.cookies]}\n"
                f"{'-' * 60}\n"
            )
            path.write_text(header + resp.text, encoding="utf-8", errors="replace")
        except OSError as e:
            log.debug("nq_launch dump failed: %s", e)
