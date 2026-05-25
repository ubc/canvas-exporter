"""Click-based CLI entrypoint for ``canvas-exporter``.

The CLI exposes a single top-level subcommand, :mod:`canvas_export.cli.pipeline`
(``canvas-exporter pipeline``), which composes Canvas API + CD2 emitters into
one flow. Each per-course step is auto-skipped when its staging artefact
is already present; pass ``--refresh`` to force a refetch and
``--regen-output`` to rebuild output unconditionally. See ``--help`` for
details.

Shared helpers (course-id parsing, format normalization, summary printing,
failure persistence, the parallel run loop) live in private ``_`` modules
beside it.
"""

from __future__ import annotations

import contextlib
import logging
import os
import resource
import signal

import click
import dotenv

# Re-exports kept stable for tests and external callers that historically
# imported from ``canvas_export.cli`` directly. New code should reach into
# the focused submodules instead.
from canvas_export.shutdown import shutdown_event as _shutdown_event

from ._common import _normalize_formats, parse_course_ids  # noqa: F401
from ._failures import (  # noqa: F401
    _clear_prior_failure_dir,
    _failed_dir,
    _record_failures,
    _write_audit_log,
)
from .pipeline import pipeline_cmd
from .submissions import submissions_cmd

log = logging.getLogger(__name__)


# --------------------------------------------------------------------------- #
# Signal handling                                                             #
# --------------------------------------------------------------------------- #

# First SIGINT/SIGTERM sets the shared shutdown_event so the run loop in
# _runners.py finishes its in-flight course(s) and prints a summary; a second
# signal falls through to the default handler for an immediate exit. State
# lives at the package level so tests can reset it via monkeypatching.
_shutdown_signal_count = 0


def _handle_shutdown_signal(signum, frame):  # noqa: ARG001
    global _shutdown_signal_count
    _shutdown_signal_count += 1
    name = signal.Signals(signum).name
    if _shutdown_signal_count == 1:
        log.warning(
            "received %s; finishing in-flight course(s) and shutting down. "
            "Press Ctrl-C again to abort immediately.",
            name,
        )
        _shutdown_event.set()
    else:
        signal.signal(signum, signal.SIG_DFL)
        os.kill(os.getpid(), signum)


def _install_signal_handlers() -> None:
    signal.signal(signal.SIGINT, _handle_shutdown_signal)
    # SIGTERM not handlable on some platforms (e.g. Windows main thread).
    with contextlib.suppress(AttributeError, ValueError):  # pragma: no cover
        signal.signal(signal.SIGTERM, _handle_shutdown_signal)


def _raise_fd_limit(target: int = 65536) -> None:
    """Bump RLIMIT_NOFILE soft limit toward ``target`` (clamped to the hard cap).

    macOS launchd hands new processes a soft cap of 256, which a parallel
    run (workers × imscc zip + spool writes + Postgres conns) blows past
    fast. Doing it here means the binary doesn't depend on whatever
    ``ulimit -n`` the launching shell happens to have set.
    """
    with contextlib.suppress(OSError, ValueError):  # pragma: no cover
        soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
        new_soft = min(target, hard) if hard != resource.RLIM_INFINITY else target
        if new_soft > soft:
            resource.setrlimit(resource.RLIMIT_NOFILE, (new_soft, hard))


# --------------------------------------------------------------------------- #
# Top-level group                                                             #
# --------------------------------------------------------------------------- #


@click.group(name="canvas-exporter")
def main() -> None:
    """Canvas course export utilities.

    \b
      pipeline      Canvas API + CD2 emitters in one flow. Builds offline
                    course backups (.mbz / -html.zip / .xml.zip /
                    -files.zip). Each per-course step is auto-skipped when
                    its staging artefact is already present; use --refresh
                    to force a refetch and --regen-output to rebuild output
                    unconditionally. With every cache present and no
                    --refresh the run is fully offline.
      submissions   Canvas REST student-data export. Writes per-course CSVs
                    (grades, comments, rubric scores, attachments,
                    classic-quiz responses, discussions, peer reviews,
                    group membership) plus binary attachments and
                    SpeedGrader-annotated PDFs. Reads only the Canvas REST
                    API; no Postgres / CD2 needed.
    """


main.add_command(pipeline_cmd)
main.add_command(submissions_cmd)


def _entry() -> None:
    """Real CLI entrypoint: load `.env` first so envvar-backed Click options see it."""
    path = dotenv.find_dotenv(usecwd=True)
    if path:
        dotenv.load_dotenv(path, override=False)
        # logging isn't configured yet; stash the path so subcommands can log it.
        os.environ.setdefault("_CANVAS_EXPORT_DOTENV_LOADED_FROM", path)
    _raise_fd_limit()
    _install_signal_handlers()
    main()


if __name__ == "__main__":
    _entry()
