"""Tests for SIGINT/SIGTERM cooperative shutdown in cli.py."""

from __future__ import annotations

import signal
from unittest.mock import patch

import pytest

from canvas_export import cli


@pytest.fixture(autouse=True)
def _reset_shutdown_state():
    """Module-level globals — clear between tests so they don't leak."""
    cli._shutdown_event.clear()
    cli._shutdown_signal_count = 0
    yield
    cli._shutdown_event.clear()
    cli._shutdown_signal_count = 0


def test_first_signal_sets_event_without_exiting():
    cli._handle_shutdown_signal(signal.SIGINT, None)
    assert cli._shutdown_event.is_set()
    assert cli._shutdown_signal_count == 1


def test_second_signal_falls_through_to_default_handler():
    cli._handle_shutdown_signal(signal.SIGINT, None)
    # Second signal should restore SIG_DFL and re-raise via os.kill.
    with patch("os.kill") as kill, patch("signal.signal") as sigsig:
        cli._handle_shutdown_signal(signal.SIGINT, None)
        sigsig.assert_called_once_with(signal.SIGINT, signal.SIG_DFL)
        kill.assert_called_once()
        # The re-raise targets our own pid with the same signum.
        args, _ = kill.call_args
        assert args[1] == signal.SIGINT


def test_install_signal_handlers_registers_sigint_and_sigterm():
    with patch("signal.signal") as sigsig:
        cli._install_signal_handlers()
        registered = {call.args[0] for call in sigsig.call_args_list}
        assert signal.SIGINT in registered
        assert signal.SIGTERM in registered


def test_serial_loop_breaks_when_shutdown_event_set(tmp_path):
    """If the user hits Ctrl-C between courses, the serial loop must stop
    dispatching new ones and let main() reach the summary + exit-130 path.

    Drives the shared :func:`canvas_export.cli._runners.run_courses` directly
    in single-worker (serial) mode with ``workers=1``.
    """
    from canvas_export.cli._runners import run_courses
    from canvas_export.orchestrator import CourseResult

    processed: list[str] = []

    def _do_one(cid: str) -> CourseResult:
        processed.append(cid)
        # Simulate the user hitting Ctrl-C right after the first course.
        if cid == "1":
            cli._shutdown_event.set()
        return CourseResult(course_id=cid, status="OK", elapsed_s=0.1)

    output_dir = tmp_path / "out"
    output_dir.mkdir()
    results = run_courses(["1", "2", "3", "4"], output_dir, 1, _do_one)

    # Only course "1" should have been processed; "2" / "3" / "4" skipped.
    assert processed == ["1"]
    assert len(results) == 1
