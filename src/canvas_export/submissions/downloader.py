from __future__ import annotations

import concurrent.futures
import contextlib
import logging
import os
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from canvas_export.canvas_api.rest_client import CanvasClient, CanvasError

from .manifest import Manifest

log = logging.getLogger(__name__)


@dataclass
class DownloadJob:
    url: str | None
    dest: Path
    manifest_kind: str
    manifest_key: str
    excluded_ext: set[str]
    headers: dict | None = None
    url_factory: Callable[[], str | None] | None = None
    # A web page in answer is a sign-in or error page, not the file asked for.
    refuse_html: bool = False


class FileDownloader:
    def __init__(
        self,
        client: CanvasClient,
        manifest: Manifest,
        failed_log: Path,
        workers: int = 16,
        dry_run: bool = False,
    ):
        self.client = client
        self.manifest = manifest
        self.failed_log = failed_log
        self.dry_run = dry_run
        self.executor = concurrent.futures.ThreadPoolExecutor(
            max_workers=workers, thread_name_prefix="dl"
        )
        self._futures: list[concurrent.futures.Future] = []
        self._lock = threading.Lock()
        self._stats = {"downloaded": 0, "skipped": 0, "failed": 0, "dry": 0}

    def submit(self, job: DownloadJob) -> None:
        self._futures.append(self.executor.submit(self._run, job))

    def _run(self, job: DownloadJob) -> None:
        ext = job.dest.suffix.lower()
        if ext in job.excluded_ext:
            with self._lock:
                self._stats["skipped"] += 1
            return
        if self.manifest.is_done(job.manifest_kind, job.manifest_key) and job.dest.exists():
            with self._lock:
                self._stats["skipped"] += 1
            return
        if self.dry_run:
            with self._lock:
                self._stats["dry"] += 1
            log.info("DRY would download %s", job.dest)
            return

        url = job.url
        if job.url_factory is not None:
            try:
                url = job.url_factory()
            except Exception as e:
                with self._lock:
                    self._stats["failed"] += 1
                self._log_failure(job, 0, f"url_factory: {e!r}")
                return
            if not url:
                with self._lock:
                    self._stats["skipped"] += 1
                return

        job.dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = job.dest.with_suffix(job.dest.suffix + ".part")
        try:
            resp = self.client.request("GET", url, stream=True, headers=job.headers)
            if job.refuse_html and resp.headers.get("Content-Type", "").startswith("text/html"):
                raise CanvasError(resp.status_code, str(job.url), "got a web page, not a file")
            with tmp.open("wb") as f:
                for chunk in resp.iter_content(chunk_size=65536):
                    if chunk:
                        f.write(chunk)
            os.replace(tmp, job.dest)
            size = job.dest.stat().st_size
            self.manifest.mark(
                job.manifest_kind, job.manifest_key,
                path=str(job.dest), bytes=size,
                ts=datetime.now(UTC).isoformat(),
            )
            with self._lock:
                self._stats["downloaded"] += 1
        except CanvasError as e:
            with self._lock:
                self._stats["failed"] += 1
            self._log_failure(job, e.status, str(e))
            if tmp.exists():
                with contextlib.suppress(OSError):
                    tmp.unlink()
        except Exception as e:
            with self._lock:
                self._stats["failed"] += 1
            self._log_failure(job, 0, repr(e))
            if tmp.exists():
                with contextlib.suppress(OSError):
                    tmp.unlink()

    def _log_failure(self, job: DownloadJob, status: int, msg: str) -> None:
        try:
            self.failed_log.parent.mkdir(parents=True, exist_ok=True)
            with self.failed_log.open("a", encoding="utf-8") as f:
                ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                f.write(f"[{ts}] {status} {job.dest} {job.url} :: {msg}\n")
        except OSError:
            pass

    def record_failure(self, what: str, status: int, msg: str) -> None:
        """Note in failed.log something that couldn't be fetched and isn't a download."""
        try:
            with self._lock:
                self.failed_log.parent.mkdir(parents=True, exist_ok=True)
                with self.failed_log.open("a", encoding="utf-8") as f:
                    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    f.write(f"[{ts}] {status} {what} :: {msg}\n")
        except OSError:
            pass

    def drain(self) -> dict[str, int]:
        for fut in concurrent.futures.as_completed(self._futures):
            try:
                fut.result()
            except Exception as e:
                log.error("download future error: %s", e)
        self._futures.clear()
        return dict(self._stats)

    def shutdown(self) -> None:
        self.executor.shutdown(wait=True)


def write_text_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        f.write(content)
    os.replace(tmp, path)


def write_json_atomic(path: Path, obj) -> None:
    import json
    write_text_atomic(path, json.dumps(obj, indent=2, default=str))
