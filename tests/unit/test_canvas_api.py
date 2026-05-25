"""Tests for the Canvas API content-export path."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
import requests

from canvas_export.canvas_api.content_export import (
    ContentExportError,
    CourseNotFoundOnCanvas,
    LTIWaitAbandoned,
    export_course,
)
from canvas_export.config import CanvasApiConfig
from canvas_export.orchestrator import run_canvas_step


@pytest.fixture
def cfg() -> CanvasApiConfig:
    # Default-off NQ fetch for tests that don't exercise it — tests that do
    # set include_new_quizzes_via_api=True explicitly (see _nq_cfg).
    return CanvasApiConfig(
        base_url="https://canvas.test",
        token="t0ken",
        poll_interval_s=0.0,
        poll_timeout_s=10.0,
        include_new_quizzes_via_api=False,
    )


def test_canvas_api_config_new_quizzes_flags_default_on() -> None:
    """The NQ-via-API fetch and the Quiz-LTI retry are both default-on:
    without them, NQ question content is silently lost (IMSCC carries only
    an LTI launch shell) and the IMSCC half can stall on Quiz LTI."""
    c = CanvasApiConfig(base_url="https://canvas.test", token="t0ken")
    assert c.include_new_quizzes_via_api is True
    assert c.retry_excluding_new_quizzes_on_lti_wait is True


def _export(state: str, *, attachment: dict | None = None, export_id: int = 42) -> MagicMock:
    e = MagicMock()
    e.id = export_id
    e.workflow_state = state
    e.attachment = attachment
    return e


def _course_with_states(states: list[str], *, attachment: dict | None = None) -> MagicMock:
    """Course mock whose get_content_export returns each state in turn, then sticks on the last."""
    course = MagicMock()
    course.id = 999
    initial = _export("created")
    course.export_content.return_value = initial
    queue = list(states)

    def _get(_export_id: int) -> MagicMock:
        s = queue.pop(0) if queue else states[-1]
        return _export(s, attachment=attachment)

    course.get_content_export.side_effect = _get
    return course


@contextmanager
def _stub_requests_get(body: bytes = b"cartridge-bytes", status: int = 200):
    """Stub requests.get with a streaming context manager that yields the given bytes."""
    import requests

    resp = MagicMock()
    resp.status_code = status
    if status < 400:
        resp.raise_for_status = MagicMock()
    else:
        resp.raise_for_status = MagicMock(side_effect=requests.HTTPError(f"HTTP {status}"))
    resp.iter_content = MagicMock(return_value=[body])
    resp.__enter__ = MagicMock(return_value=resp)
    resp.__exit__ = MagicMock(return_value=False)
    with patch("canvas_export.canvas_api.content_export.requests.get", return_value=resp) as m:
        yield m


def test_export_course_happy_path(tmp_path: Path, cfg: CanvasApiConfig) -> None:
    course = _course_with_states(
        ["created", "exporting", "exported"],
        attachment={"url": "https://canvas.test/file.imscc?token=x"},
    )
    canvas = MagicMock()
    canvas.get_course.return_value = course

    target = tmp_path / "111.imscc"
    with _stub_requests_get(b"abc123") as get:
        outcome = export_course(canvas, "111", target, cfg)

    assert outcome.bytes_written == 6
    assert outcome.excluded_new_quizzes == 0
    assert target.read_bytes() == b"abc123"
    canvas.get_course.assert_called_once_with(111)
    course.export_content.assert_called_once_with(
        export_type="common_cartridge", skip_notifications=True
    )
    get.assert_called_once()
    sent_headers = get.call_args.kwargs["headers"]
    assert sent_headers == {"Authorization": "Bearer t0ken"}


def test_poll_loop_uses_exponential_backoff_capped_at_poll_interval_cap(
    tmp_path: Path,
) -> None:
    """The per-poll sleep should ramp 1.5× from poll_interval_s, clamp at the
    cap, and reset on workflow_state transitions."""
    cfg = CanvasApiConfig(
        base_url="https://canvas.test",
        token="t",
        poll_interval_s=4.0,
        poll_interval_cap_s=10.0,
        poll_timeout_s=10000.0,
        include_new_quizzes_via_api=False,
    )
    # exporting × 4 (so backoff has time to plateau), then a state change to
    # exported (which should reset interval — but we hit the terminal state
    # before the next sleep, so we'll just observe the four ramp values).
    course = _course_with_states(
        ["exporting", "exporting", "exporting", "exporting", "exported"],
        attachment={"url": "https://canvas.test/file.imscc"},
    )
    canvas = MagicMock()
    canvas.get_course.return_value = course

    sleeps: list[float] = []
    with (
        _stub_requests_get(b"x") as _get,
        patch(
            "canvas_export.canvas_api.content_export.time.sleep",
            side_effect=sleeps.append,
        ),
    ):
        export_course(canvas, "111", tmp_path / "111.imscc", cfg)

    # First sleep is poll_interval_s (after the initial "created" → "exporting"
    # transition resets to base). Then ramps 1.5×, capped at 10s.
    # Sequence of sleeps after each "exporting" poll: 4, 6, 9, 10.
    assert sleeps == pytest.approx([4.0, 6.0, 9.0, 10.0])


def test_poll_loop_resets_backoff_on_state_transition(tmp_path: Path) -> None:
    """When workflow_state changes, the per-poll sleep snaps back to
    poll_interval_s so we catch the next transition quickly."""
    cfg = CanvasApiConfig(
        base_url="https://canvas.test",
        token="t",
        poll_interval_s=2.0,
        poll_interval_cap_s=8.0,
        poll_timeout_s=10000.0,
        include_new_quizzes_via_api=False,
    )
    # exporting × 3 (ramps 2, 3, 4.5), then transitions to "exported" terminal.
    # We expect the reset to happen on every transition we observe.
    course = _course_with_states(
        ["exporting", "exporting", "exporting", "exported"],
        attachment={"url": "https://canvas.test/file.imscc"},
    )
    canvas = MagicMock()
    canvas.get_course.return_value = course

    sleeps: list[float] = []
    with (
        _stub_requests_get(b"x") as _get,
        patch(
            "canvas_export.canvas_api.content_export.time.sleep",
            side_effect=sleeps.append,
        ),
    ):
        export_course(canvas, "111", tmp_path / "111.imscc", cfg)

    # "created" → "exporting" resets backoff to base 2, then 3, then 4.5.
    # Then state transitions to "exported" before the next sleep.
    assert sleeps == pytest.approx([2.0, 3.0, 4.5])


def test_export_course_not_found_raises(tmp_path: Path, cfg: CanvasApiConfig) -> None:
    from canvasapi.exceptions import ResourceDoesNotExist

    canvas = MagicMock()
    canvas.get_course.side_effect = ResourceDoesNotExist("nope")

    with pytest.raises(CourseNotFoundOnCanvas):
        export_course(canvas, "999", tmp_path / "999.imscc", cfg)


def test_export_failed_state_raises(tmp_path: Path, cfg: CanvasApiConfig) -> None:
    course = _course_with_states(["exporting", "failed"])
    canvas = MagicMock()
    canvas.get_course.return_value = course

    with pytest.raises(ContentExportError, match="failed"):
        export_course(canvas, "111", tmp_path / "111.imscc", cfg)


def test_export_timeout_raises(tmp_path: Path) -> None:
    cfg = CanvasApiConfig(
        base_url="https://canvas.test",
        token="t",
        poll_interval_s=0.0,
        poll_timeout_s=-1.0,  # already past deadline
    )
    course = _course_with_states(["created"])
    canvas = MagicMock()
    canvas.get_course.return_value = course

    with pytest.raises(ContentExportError, match="did not finish"):
        export_course(canvas, "111", tmp_path / "111.imscc", cfg)


def test_export_missing_attachment_url_raises(tmp_path: Path, cfg: CanvasApiConfig) -> None:
    course = _course_with_states(["exported"], attachment={})
    canvas = MagicMock()
    canvas.get_course.return_value = course

    with pytest.raises(ContentExportError, match="no attachment url"):
        export_course(canvas, "111", tmp_path / "111.imscc", cfg)


def test_download_cleans_tmp_on_failure(tmp_path: Path, cfg: CanvasApiConfig) -> None:
    course = _course_with_states(["exported"], attachment={"url": "https://canvas.test/file.imscc"})
    canvas = MagicMock()
    canvas.get_course.return_value = course
    target = tmp_path / "111.imscc"

    import requests

    with _stub_requests_get(status=500), pytest.raises(requests.HTTPError):
        export_course(canvas, "111", target, cfg)

    assert not target.exists()
    assert not target.with_suffix(target.suffix + ".tmp").exists()


# -- orchestrator wrapper -----------------------------------------------------


def test_orchestrator_no_fetch_is_noop(tmp_path: Path, cfg: CanvasApiConfig) -> None:
    """fetch_imscc=False and fetch_nq=False is the no-op signal: SKIP_EXISTS,
    Canvas not touched. Cache-presence skipping now lives in
    ``export_course_full``; ``run_canvas_step`` is caller-driven."""
    canvas = MagicMock()
    r = run_canvas_step(canvas, "111", tmp_path, cfg, fetch_imscc=False, fetch_nq=False)
    assert r.status == "SKIP_EXISTS"
    canvas.get_course.assert_not_called()


def test_orchestrator_dry_run(tmp_path: Path, cfg: CanvasApiConfig) -> None:
    r = run_canvas_step(
        MagicMock(), "111", tmp_path, cfg, fetch_imscc=True, fetch_nq=False, dry_run=True
    )
    assert r.status == "DRY_RUN"
    assert not (tmp_path / "111.imscc").exists()


def test_orchestrator_ok(tmp_path: Path, cfg: CanvasApiConfig) -> None:
    canvas = MagicMock()
    course = _course_with_states(["exported"], attachment={"url": "https://canvas.test/x.imscc"})
    canvas.get_course.return_value = course
    with _stub_requests_get(b"hello"):
        r = run_canvas_step(canvas, "111", tmp_path, cfg, fetch_imscc=True, fetch_nq=False)
    assert r.status == "OK"
    assert r.counts == {"bytes": 5}
    assert (tmp_path / "111.imscc").read_bytes() == b"hello"


def test_orchestrator_not_found(tmp_path: Path, cfg: CanvasApiConfig) -> None:
    from canvasapi.exceptions import ResourceDoesNotExist

    canvas = MagicMock()
    canvas.get_course.side_effect = ResourceDoesNotExist("nope")
    r = run_canvas_step(canvas, "999", tmp_path, cfg, fetch_imscc=True, fetch_nq=False)
    assert r.status == "NOT_FOUND"


def test_orchestrator_failed_export(tmp_path: Path, cfg: CanvasApiConfig) -> None:
    canvas = MagicMock()
    course = _course_with_states(["failed"])
    canvas.get_course.return_value = course
    r = run_canvas_step(canvas, "111", tmp_path, cfg, fetch_imscc=True, fetch_nq=False)
    assert r.status == "FAILED"
    assert r.error and "failed" in r.error


# -- export_type variants -----------------------------------------------------


@pytest.fixture
def zip_cfg() -> CanvasApiConfig:
    return CanvasApiConfig(
        base_url="https://canvas.test",
        token="t0ken",
        poll_interval_s=0.0,
        poll_timeout_s=10.0,
        export_type="zip",
    )


def test_export_course_zip_passes_zip_export_type(tmp_path: Path, zip_cfg: CanvasApiConfig) -> None:
    course = _course_with_states(["exported"], attachment={"url": "https://canvas.test/files.zip"})
    canvas = MagicMock()
    canvas.get_course.return_value = course

    with _stub_requests_get(b"zipdata"):
        export_course(canvas, "111", tmp_path / "111-files.zip", zip_cfg)

    course.export_content.assert_called_once_with(export_type="zip", skip_notifications=True)


def test_orchestrator_zip_writes_files_zip_path(tmp_path: Path, zip_cfg: CanvasApiConfig) -> None:
    canvas = MagicMock()
    course = _course_with_states(["exported"], attachment={"url": "https://canvas.test/files.zip"})
    canvas.get_course.return_value = course

    with _stub_requests_get(b"zip-bytes"):
        r = run_canvas_step(canvas, "222", tmp_path, zip_cfg, fetch_imscc=True, fetch_nq=False)

    assert r.status == "OK"
    assert (tmp_path / "222-files.zip").read_bytes() == b"zip-bytes"
    assert not (tmp_path / "222.imscc").exists()


def test_orchestrator_fetch_imscc_false_with_nq_off_returns_ok(
    tmp_path: Path, cfg: CanvasApiConfig
) -> None:
    """fetch_imscc=False, fetch_nq=False is the no-op signal even when the
    NQ sub-step is disabled by cfg. Canvas is not touched."""
    canvas = MagicMock()
    r = run_canvas_step(canvas, "111", tmp_path, cfg, fetch_imscc=False, fetch_nq=False)
    assert r.status == "SKIP_EXISTS"
    canvas.get_course.assert_not_called()
    assert not (tmp_path / "111.imscc").exists()


def test_orchestrator_fetch_nq_only_leaves_imscc_alone(
    tmp_path: Path, cfg: CanvasApiConfig
) -> None:
    """fetch_imscc=False with fetch_nq=True: imscc untouched, but the
    function still runs (in this fixture cfg.include_new_quizzes_via_api
    is False so the NQ sub-step is skipped too)."""
    canvas = MagicMock()
    r = run_canvas_step(canvas, "111", tmp_path, cfg, fetch_imscc=False, fetch_nq=True)
    assert r.status == "OK"
    canvas.get_course.assert_not_called()
    assert not (tmp_path / "111.imscc").exists()


# -- LTI wait timeout ---------------------------------------------------------


def test_lti_wait_timeout_aborts_stuck_course(tmp_path: Path) -> None:
    """A course pinned in waiting_for_external_tool past the LTI cap should
    fail fast with a clear message, even if poll_timeout_s is much larger."""
    cfg = CanvasApiConfig(
        base_url="https://canvas.test",
        token="t",
        poll_interval_s=0.0,
        poll_timeout_s=300.0,  # global budget is plenty; LTI cap is what trips
        lti_wait_timeout_s=0.0,  # abandon the moment we see the state
    )
    course = _course_with_states(["waiting_for_external_tool"])
    canvas = MagicMock()
    canvas.get_course.return_value = course

    with pytest.raises(ContentExportError, match="stuck in waiting_for_external_tool"):
        export_course(canvas, "111", tmp_path / "111.imscc", cfg)


# -- network retry ------------------------------------------------------------


@pytest.fixture
def retry_cfg() -> CanvasApiConfig:
    return CanvasApiConfig(
        base_url="https://canvas.test",
        token="t0ken",
        poll_interval_s=0.0,
        poll_timeout_s=10.0,
        network_retry_max_attempts=5,
        network_retry_backoff_initial_s=1.0,
        network_retry_backoff_cap_s=10.0,
    )


def test_get_course_retries_on_connection_error(tmp_path: Path, retry_cfg: CanvasApiConfig) -> None:
    course = _course_with_states(["exported"], attachment={"url": "https://canvas.test/x.imscc"})
    canvas = MagicMock()
    canvas.get_course.side_effect = [
        requests.exceptions.ConnectionError("boom"),
        requests.exceptions.SSLError("ssl handshake failed"),
        course,
    ]

    with (
        _stub_requests_get(b"ok"),
        patch("canvas_export.canvas_api.content_export.time.sleep") as sleep,
    ):
        outcome = export_course(canvas, "111", tmp_path / "111.imscc", retry_cfg)

    assert outcome.bytes_written == 2
    assert canvas.get_course.call_count == 3
    # First retry sleeps 1s, second sleeps 2s.
    assert [c.args[0] for c in sleep.call_args_list] == [1.0, 2.0]


def test_retry_backoff_caps_and_gives_up(tmp_path: Path, retry_cfg: CanvasApiConfig) -> None:
    canvas = MagicMock()
    canvas.get_course.side_effect = requests.exceptions.ConnectionError("dead")

    with (
        patch("canvas_export.canvas_api.content_export.time.sleep") as sleep,
        pytest.raises(requests.exceptions.ConnectionError),
    ):
        export_course(canvas, "111", tmp_path / "111.imscc", retry_cfg)

    # 5 attempts -> 4 sleeps. Backoff doubles 1,2,4,8 — all under the 10s cap.
    assert canvas.get_course.call_count == 5
    assert [c.args[0] for c in sleep.call_args_list] == [1.0, 2.0, 4.0, 8.0]


def test_retry_backoff_caps_at_configured_max(tmp_path: Path) -> None:
    # 6 attempts with initial=1s would otherwise produce 1,2,4,8,16; the cap
    # should clamp the last sleep to 10s.
    cfg = CanvasApiConfig(
        base_url="https://canvas.test",
        token="t",
        poll_interval_s=0.0,
        poll_timeout_s=10.0,
        network_retry_max_attempts=6,
        network_retry_backoff_initial_s=1.0,
        network_retry_backoff_cap_s=10.0,
    )
    canvas = MagicMock()
    canvas.get_course.side_effect = requests.exceptions.ConnectionError("dead")

    with (
        patch("canvas_export.canvas_api.content_export.time.sleep") as sleep,
        pytest.raises(requests.exceptions.ConnectionError),
    ):
        export_course(canvas, "111", tmp_path / "111.imscc", cfg)

    assert [c.args[0] for c in sleep.call_args_list] == [1.0, 2.0, 4.0, 8.0, 10.0]


def test_download_retries_on_chunked_encoding_error(
    tmp_path: Path, retry_cfg: CanvasApiConfig
) -> None:
    course = _course_with_states(["exported"], attachment={"url": "https://canvas.test/x.imscc"})
    canvas = MagicMock()
    canvas.get_course.return_value = course

    ok_resp = MagicMock()
    ok_resp.raise_for_status = MagicMock()
    ok_resp.iter_content = MagicMock(return_value=[b"recovered"])
    ok_resp.__enter__ = MagicMock(return_value=ok_resp)
    ok_resp.__exit__ = MagicMock(return_value=False)

    side_effects = [
        requests.exceptions.ChunkedEncodingError("disconnected"),
        ok_resp,
    ]

    with (
        patch(
            "canvas_export.canvas_api.content_export.requests.get",
            side_effect=side_effects,
        ),
        patch("canvas_export.canvas_api.content_export.time.sleep"),
    ):
        outcome = export_course(canvas, "111", tmp_path / "111.imscc", retry_cfg)

    assert outcome.bytes_written == len(b"recovered")
    assert (tmp_path / "111.imscc").read_bytes() == b"recovered"
    assert not (tmp_path / "111.imscc.tmp").exists()


def test_retry_does_not_apply_to_http_errors(tmp_path: Path, retry_cfg: CanvasApiConfig) -> None:
    course = _course_with_states(["exported"], attachment={"url": "https://canvas.test/x.imscc"})
    canvas = MagicMock()
    canvas.get_course.return_value = course

    with (
        _stub_requests_get(status=500),
        patch("canvas_export.canvas_api.content_export.time.sleep") as sleep,
        pytest.raises(requests.HTTPError),
    ):
        export_course(canvas, "111", tmp_path / "111.imscc", retry_cfg)

    sleep.assert_not_called()


def test_lti_wait_timeout_does_not_apply_to_other_states(
    tmp_path: Path,
) -> None:
    """A short LTI cap should not affect courses that never enter the state."""
    cfg = CanvasApiConfig(
        base_url="https://canvas.test",
        token="t",
        poll_interval_s=0.0,
        poll_timeout_s=300.0,
        lti_wait_timeout_s=0.0,
    )
    course = _course_with_states(
        ["created", "exporting", "exported"],
        attachment={"url": "https://canvas.test/x.imscc"},
    )
    canvas = MagicMock()
    canvas.get_course.return_value = course

    with _stub_requests_get(b"ok"):
        outcome = export_course(canvas, "111", tmp_path / "111.imscc", cfg)
    assert outcome.bytes_written == 2


# -- New Quizzes exclusion fallback ------------------------------------------


def _assignment(assignment_id: int, *, is_quiz_lti: bool) -> MagicMock:
    a = MagicMock()
    a.id = assignment_id
    a.is_quiz_lti_assignment = is_quiz_lti
    return a


def _course_with_attempt_states(
    attempts: list[list[str]],
    *,
    attachments: list[dict | None] | None = None,
    assignments: list[MagicMock] | None = None,
) -> MagicMock:
    """Course mock supporting multiple sequential export_content calls.

    `attempts[i]` is the state queue for the i-th call to export_content;
    each attempt gets a distinct export_id so the poll loop can route
    get_content_export results to the right queue.
    """
    course = MagicMock()
    course.id = 999
    if assignments is not None:
        course.get_assignments.return_value = assignments

    attachments = attachments or [None] * len(attempts)
    queues: dict[int, list[str]] = {i + 1: list(states) for i, states in enumerate(attempts)}

    next_id = [0]

    def _start_export(*_args: Any, **_kwargs: Any) -> MagicMock:
        next_id[0] += 1
        return _export("created", export_id=next_id[0])

    course.export_content.side_effect = _start_export

    def _get(export_id: int) -> MagicMock:
        idx = export_id - 1
        states = attempts[idx]
        queue = queues[export_id]
        s = queue.pop(0) if queue else states[-1]
        return _export(s, attachment=attachments[idx], export_id=export_id)

    course.get_content_export.side_effect = _get
    return course


def test_lti_wait_abandon_propagates_when_retry_disabled(tmp_path: Path) -> None:
    """Without the retry flag, LTI-wait abandonment surfaces unchanged."""
    cfg = CanvasApiConfig(
        base_url="https://canvas.test",
        token="t",
        poll_interval_s=0.0,
        poll_timeout_s=300.0,
        lti_wait_timeout_s=0.0,
        retry_excluding_new_quizzes_on_lti_wait=False,
    )
    course = _course_with_attempt_states([["waiting_for_external_tool"]])
    canvas = MagicMock()
    canvas.get_course.return_value = course

    with pytest.raises(LTIWaitAbandoned, match="stuck in waiting_for_external_tool"):
        export_course(canvas, "111", tmp_path / "111.imscc", cfg)
    course.get_assignments.assert_not_called()
    assert course.export_content.call_count == 1


def test_lti_wait_retry_excludes_new_quizzes_and_succeeds(tmp_path: Path) -> None:
    """When the flag is set, abandonment triggers a second export with a
    select that omits Quiz LTI assignment IDs and uses all_<type> for the
    rest. The second attempt's success is reported as PARTIAL via the
    `excluded_new_quizzes` count."""
    cfg = CanvasApiConfig(
        base_url="https://canvas.test",
        token="t",
        poll_interval_s=0.0,
        poll_timeout_s=300.0,
        lti_wait_timeout_s=0.0,
        retry_excluding_new_quizzes_on_lti_wait=True,
    )
    course = _course_with_attempt_states(
        [
            ["waiting_for_external_tool"],
            ["created", "exporting", "exported"],
        ],
        attachments=[None, {"url": "https://canvas.test/x.imscc"}],
        assignments=[
            _assignment(10, is_quiz_lti=False),
            _assignment(20, is_quiz_lti=True),
            _assignment(30, is_quiz_lti=False),
            _assignment(40, is_quiz_lti=True),
        ],
    )
    canvas = MagicMock()
    canvas.get_course.return_value = course

    with _stub_requests_get(b"partial-cartridge"):
        outcome = export_course(canvas, "111", tmp_path / "111.imscc", cfg)

    assert outcome.bytes_written == len(b"partial-cartridge")
    assert outcome.excluded_new_quizzes == 2
    assert (tmp_path / "111.imscc").read_bytes() == b"partial-cartridge"

    # Two export_content calls: bare first, then with `select`.
    assert course.export_content.call_count == 2
    first_call, second_call = course.export_content.call_args_list
    assert first_call.kwargs == {
        "export_type": "common_cartridge",
        "skip_notifications": True,
    }

    second_kwargs = second_call.kwargs
    assert second_kwargs["export_type"] == "common_cartridge"
    assert second_kwargs["skip_notifications"] is True
    select = second_kwargs["select"]
    # Non-LTI assignments enumerated; LTI ones omitted.
    assert select["assignments"] == [10, 30]
    # All non-assignment categories included via Canvas's internal asset_type
    # names — verify a representative subset.
    for key in (
        "all_attachments",
        "all_wiki_pages",
        "all_context_modules",
        "all_quizzes",
        "all_discussion_topics",
    ):
        assert select[key] == 1


def test_lti_wait_retry_with_no_new_quizzes_re_raises(tmp_path: Path) -> None:
    """If the course has no Quiz LTI assignments, retrying with select would
    not change anything — re-raise the abandonment instead of producing a
    misleadingly-flagged partial export."""
    cfg = CanvasApiConfig(
        base_url="https://canvas.test",
        token="t",
        poll_interval_s=0.0,
        poll_timeout_s=300.0,
        lti_wait_timeout_s=0.0,
        retry_excluding_new_quizzes_on_lti_wait=True,
    )
    course = _course_with_attempt_states(
        [["waiting_for_external_tool"]],
        assignments=[_assignment(10, is_quiz_lti=False)],
    )
    canvas = MagicMock()
    canvas.get_course.return_value = course

    with pytest.raises(LTIWaitAbandoned, match="no Quiz LTI assignments found"):
        export_course(canvas, "111", tmp_path / "111.imscc", cfg)
    # Original attempt + assignment listing, no second export.
    assert course.export_content.call_count == 1


def test_lti_wait_retry_propagates_second_abandonment(tmp_path: Path) -> None:
    """If the select-restricted retry also lands in waiting_for_external_tool,
    surface that — we shouldn't loop indefinitely."""
    cfg = CanvasApiConfig(
        base_url="https://canvas.test",
        token="t",
        poll_interval_s=0.0,
        poll_timeout_s=300.0,
        lti_wait_timeout_s=0.0,
        retry_excluding_new_quizzes_on_lti_wait=True,
    )
    course = _course_with_attempt_states(
        [
            ["waiting_for_external_tool"],
            ["waiting_for_external_tool"],
        ],
        assignments=[_assignment(20, is_quiz_lti=True)],
    )
    canvas = MagicMock()
    canvas.get_course.return_value = course

    with pytest.raises(LTIWaitAbandoned):
        export_course(canvas, "111", tmp_path / "111.imscc", cfg)
    assert course.export_content.call_count == 2


def test_lti_wait_retry_other_failures_not_caught(tmp_path: Path) -> None:
    """Non-LTI ContentExportError (e.g. workflow_state=failed) shouldn't
    trigger the retry — only the specific LTIWaitAbandoned subclass does."""
    cfg = CanvasApiConfig(
        base_url="https://canvas.test",
        token="t",
        poll_interval_s=0.0,
        poll_timeout_s=300.0,
        retry_excluding_new_quizzes_on_lti_wait=True,
    )
    course = _course_with_attempt_states([["failed"]])
    canvas = MagicMock()
    canvas.get_course.return_value = course

    with pytest.raises(ContentExportError, match="failed"):
        export_course(canvas, "111", tmp_path / "111.imscc", cfg)
    course.get_assignments.assert_not_called()
    assert course.export_content.call_count == 1


def test_orchestrator_marks_partial_when_new_quizzes_excluded_and_no_sidecar(
    tmp_path: Path,
) -> None:
    """When the cartridge retry drops NQ LTI stubs AND the sidecar fetch is
    off (or fails), the course is PARTIAL because NQ content is genuinely
    missing from the export."""
    cfg = CanvasApiConfig(
        base_url="https://canvas.test",
        token="t",
        poll_interval_s=0.0,
        poll_timeout_s=300.0,
        lti_wait_timeout_s=0.0,
        retry_excluding_new_quizzes_on_lti_wait=True,
        include_new_quizzes_via_api=False,
    )
    course = _course_with_attempt_states(
        [
            ["waiting_for_external_tool"],
            ["exported"],
        ],
        attachments=[None, {"url": "https://canvas.test/x.imscc"}],
        assignments=[
            _assignment(10, is_quiz_lti=False),
            _assignment(20, is_quiz_lti=True),
        ],
    )
    canvas = MagicMock()
    canvas.get_course.return_value = course

    with _stub_requests_get(b"hello"):
        r = run_canvas_step(canvas, "111", tmp_path, cfg, fetch_imscc=True, fetch_nq=True)

    assert r.status == "PARTIAL"
    assert r.counts == {"bytes": 5, "excluded_new_quizzes": 1}
    assert r.error and "1 New Quiz" in r.error


def test_orchestrator_marks_ok_when_excluded_but_sidecar_succeeds(tmp_path: Path) -> None:
    """When the cartridge retry drops NQ LTI stubs but the sidecar fetched
    the NQ content via /api/quiz/v1/, the course is OK — downstream Moodle
    emit renders native mod_quiz from the sidecar and would discard the
    cartridge stubs anyway, so nothing is missing."""
    cfg = CanvasApiConfig(
        base_url="https://canvas.test",
        token="t",
        poll_interval_s=0.0,
        poll_timeout_s=300.0,
        lti_wait_timeout_s=0.0,
        retry_excluding_new_quizzes_on_lti_wait=True,
        include_new_quizzes_via_api=True,
        network_retry_max_attempts=1,
        network_retry_backoff_initial_s=0.0,
        network_retry_backoff_cap_s=0.0,
    )
    course = _course_with_attempt_states(
        [
            ["waiting_for_external_tool"],
            ["exported"],
        ],
        attachments=[None, {"url": "https://canvas.test/x.imscc"}],
        assignments=[
            _assignment(10, is_quiz_lti=False),
            _assignment(20, is_quiz_lti=True),
        ],
    )
    canvas = MagicMock()
    canvas.get_course.return_value = course

    def fake_fetch(_client: Any, course_id: str):
        from canvas_export.model.new_quiz import NewQuizPayload

        return NewQuizPayload(
            quizzes=[{"id": 1, "assignment_id": 20, "title": "Recovered NQ"}],
            items=[{"id": 11, "quiz_id": 20, "position": 1, "entry_type": "Item"}],
        )

    with (
        _stub_requests_get(b"hello"),
        patch("canvas_export.orchestrator.fetch_new_quizzes_for_course", side_effect=fake_fetch),
    ):
        r = run_canvas_step(canvas, "111", tmp_path, cfg, fetch_imscc=True, fetch_nq=True)

    assert r.status == "OK"
    assert r.error is None
    assert r.failures == []
    assert r.counts["excluded_new_quizzes"] == 1
    assert r.counts["new_quizzes"] == 1
    assert r.counts["new_quiz_items"] == 1
    assert (tmp_path / "111-new-quizzes.json.gz").is_file()


# -- --include-new-quizzes-via-api -------------------------------------------


def _nq_cfg() -> CanvasApiConfig:
    return CanvasApiConfig(
        base_url="https://canvas.test",
        token="t0ken",
        poll_interval_s=0.0,
        poll_timeout_s=10.0,
        include_new_quizzes_via_api=True,
        network_retry_max_attempts=1,
        network_retry_backoff_initial_s=0.0,
        network_retry_backoff_cap_s=0.0,
    )


def test_orchestrator_writes_new_quizzes_sidecar_when_flag_set(tmp_path: Path) -> None:
    """When --include-new-quizzes-via-api is set, a successful IMSCC export
    is followed by a /api/quiz/v1/ fetch whose payload is written next to
    the .imscc as <course_id>-new-quizzes.json.gz."""
    cfg = _nq_cfg()
    canvas = MagicMock()
    course = _course_with_states(["exported"], attachment={"url": "https://canvas.test/x.imscc"})
    canvas.get_course.return_value = course

    payload_calls: list[str] = []

    def fake_fetch(_client: Any, course_id: str):
        from canvas_export.model.new_quiz import NewQuizPayload

        payload_calls.append(course_id)
        return NewQuizPayload(
            quizzes=[{"id": 1, "assignment_id": 7000, "title": "Q"}],
            items=[{"id": 11, "quiz_id": 7000, "position": 1, "entry_type": "Item"}],
        )

    with (
        _stub_requests_get(b"hello"),
        patch("canvas_export.orchestrator.fetch_new_quizzes_for_course", side_effect=fake_fetch),
    ):
        r = run_canvas_step(canvas, "111", tmp_path, cfg, fetch_imscc=True, fetch_nq=True)

    assert r.status == "OK"
    assert payload_calls == ["111"]
    assert (tmp_path / "111-new-quizzes.json.gz").is_file()
    assert r.counts["new_quizzes"] == 1
    assert r.counts["new_quiz_items"] == 1


def test_orchestrator_nq_fetch_failure_returns_partial(tmp_path: Path) -> None:
    """A failed /api/quiz/v1/ fetch after a successful IMSCC must not lose
    the .imscc — caller gets PARTIAL with the NQ error in the message."""
    cfg = _nq_cfg()
    canvas = MagicMock()
    course = _course_with_states(["exported"], attachment={"url": "https://canvas.test/x.imscc"})
    canvas.get_course.return_value = course

    with (
        _stub_requests_get(b"hello"),
        patch(
            "canvas_export.orchestrator.fetch_new_quizzes_for_course",
            side_effect=RuntimeError("boom"),
        ),
    ):
        r = run_canvas_step(canvas, "111", tmp_path, cfg, fetch_imscc=True, fetch_nq=True)

    assert r.status == "PARTIAL"
    assert (tmp_path / "111.imscc").exists()
    assert not (tmp_path / "111-new-quizzes.json.gz").exists()
    assert r.error and "new-quizzes fetch failed" in r.error
