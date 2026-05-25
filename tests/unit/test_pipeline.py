"""Tests for ``canvas_export.cli.pipeline``.

Drives the course-major pipeline end-to-end with the network and DB
boundaries mocked: a fake ``make_pool`` yields a stub connection whose
cursor returns canned identifier rows; ``export_course_full`` is
replaced with a fake that mirrors the real per-step dispatch
(``--refresh`` set, ``--regen-output`` flag, cache-presence checks,
the bundle/imscc/NQ tee-back) and emits the requested artefacts so
output-path assertions still work.
"""

from __future__ import annotations

import contextlib
import zipfile
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner

from canvas_export.course_bundle import CourseBundle


@pytest.fixture
def ids_file(tmp_path: Path) -> Path:
    p = tmp_path / "ids.csv"
    p.write_text("course_id\n12345\n12346\n", encoding="utf-8")
    return p


class _StubCursor:
    def __init__(self, rows: list[tuple[Any, Any]]) -> None:
        self._rows = rows
        self.executed: list[tuple[str, dict[str, Any]]] = []

    def __enter__(self) -> _StubCursor:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def execute(self, sql: str, params: dict[str, Any]) -> None:
        self.executed.append((sql, params))

    def fetchall(self) -> list[tuple[Any, Any]]:
        return list(self._rows)


class _StubConn:
    def __init__(self, rows: list[tuple[Any, Any]]) -> None:
        self._rows = rows

    def cursor(self) -> _StubCursor:
        return _StubCursor(self._rows)


class _StubPool:
    """Just enough ConnectionPool shape for pipeline.py's two call sites."""

    def __init__(self, rows: list[tuple[Any, Any]]) -> None:
        self._rows = rows
        self.closed = False

    @contextlib.contextmanager
    def connection(self):
        yield _StubConn(self._rows)

    def close(self) -> None:
        self.closed = True


def _make_imscc(path: Path, rel_path: str = "foo.txt", body: bytes = b"file body") -> None:
    """Write a minimal valid .imscc containing one web_resources/ entry."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"web_resources/{rel_path}", body)


def _stage_bundle(staging: Path, cid: str, course_code: str = "X") -> None:
    """Drop a current-version CourseBundle into staging."""
    from canvas_export.bundle import write_bundle

    staging.mkdir(parents=True, exist_ok=True)
    write_bundle(
        staging,
        cid,
        CourseBundle(course={"id": int(cid), "name": f"C{cid}", "course_code": course_code}),
        source="postgres",
        schema="canvas",
    )


def _stage_nq_sidecar(staging: Path, cid: str) -> None:
    """Drop an empty NQ sidecar so the Canvas auto-fetch is suppressed."""
    from canvas_export.bundle.new_quizzes_io import write_new_quizzes_sidecar
    from canvas_export.model.new_quiz import NewQuizPayload

    staging.mkdir(parents=True, exist_ok=True)
    write_new_quizzes_sidecar(staging, cid, NewQuizPayload())


def _write_stale_bundle(staging: Path, cid: str, course_code: str = "X") -> None:
    """Write a bundle file with bundle_version=BUNDLE_VERSION-1.

    Used to simulate a cache populated by a prior canvas-exporter version
    after BUNDLE_VERSION has since bumped. ``write_bundle`` always tags
    with current BUNDLE_VERSION, so we go straight to gzip+json.
    """
    import gzip
    import json

    from canvas_export.bundle import BUNDLE_VERSION, bundle_path

    staging.mkdir(parents=True, exist_ok=True)
    target = bundle_path(staging, cid)
    with gzip.open(target, "wt", encoding="utf-8") as fh:
        json.dump(
            {
                "bundle_version": BUNDLE_VERSION - 1,
                "course_id": cid,
                "source": "postgres",
                "schema": "canvas",
                "fetched_at": "2025-01-01T00:00:00+00:00",
                "bundle": {"course": {"id": int(cid), "course_code": course_code}},
            },
            fh,
        )


def _patch_pipeline_dependencies(
    monkeypatch: pytest.MonkeyPatch,
    *,
    id_rows: list[tuple[Any, Any]],
    imscc_failures: set[str] | None = None,
    canvas_calls: list[dict[str, Any]] | None = None,
    cd2_calls: list[dict[str, Any]] | None = None,
) -> None:
    """Patch the slow / external bits of pipeline.py.

    - ``make_pool`` returns a stub pool whose cursor yields ``id_rows``.
    - ``export_course_full`` is replaced with a fake that mirrors the
      real per-step dispatch: it decides per course whether to fetch
      imscc / NQ / bundle from cache presence + the ``refresh`` set,
      writes the tee-back files when fetches happen, and emits the
      requested CD2 artefacts into ``course_dir``.

    ``canvas_calls`` / ``cd2_calls`` (if supplied) collect a dict per
    call so tests can verify which kwargs the pipeline threaded
    through.
    """
    from canvas_export import cli
    from canvas_export.bundle import BUNDLE_VERSION, bundle_version_of, write_bundle
    from canvas_export.bundle.new_quizzes_io import sidecar_path
    from canvas_export.cli import pipeline as pl
    from canvas_export.orchestrator import CourseResult

    imscc_failures = imscc_failures or set()
    # Map course_id → course_code so the staged bundle gets the same
    # course_code the canned identifier rows imply. Without this, the
    # offline identifier fallback (no Postgres) would degrade folder names
    # to bare course ids on a second run.
    code_map: dict[str, str] = {}
    for cid, full in id_rows:
        full_str = str(full)
        if " - " in full_str:
            code_map[str(cid)] = full_str.split(" - ", 1)[1]

    def fake_make_pool(_cfg, _workers):
        return _StubPool(id_rows)

    monkeypatch.setattr(pl, "make_pool", fake_make_pool)

    def fake_export_course_full(
        course_id,
        course_dir,
        staging_dir,
        *,
        export_formats,
        refresh,
        regen_output,
        canvas_factory,
        canvas_cfg,
        pg_pool,
        pg_schema,
        pg_fetch_fn=None,
        dry_run=False,
        course_index=None,
        course_total=None,
        theme=None,
    ):
        course_dir = Path(course_dir)
        staging_dir = Path(staging_dir)
        agg_counts: dict[str, int] = {}
        agg_errors: list[str] = []
        agg_failures: list[Any] = []
        canvas_status: str | None = None

        # Per-course decisions mirroring the real export_course_full.
        imscc_path = staging_dir / f"{course_id}.imscc"
        nq_path = sidecar_path(staging_dir, course_id)
        imscc_present = imscc_path.exists() and imscc_path.stat().st_size > 0
        fetch_imscc = "imscc" in refresh or not imscc_present
        fetch_nq = "nq" in refresh or not nq_path.exists()
        needs_bundle = bool(set(export_formats) - {"fileszip"})
        cached_version = bundle_version_of(staging_dir, course_id) if needs_bundle else None
        fetch_bundle = needs_bundle and (
            "bundle" in refresh
            or cached_version is None
            or cached_version != BUNDLE_VERSION
        )

        # --- Canvas API step ------------------------------------------------
        if fetch_imscc or fetch_nq:
            if canvas_factory is None or canvas_cfg is None:
                return CourseResult(
                    course_id=course_id,
                    status="FAILED",
                    error="needs Canvas API fetch but no credentials configured",
                )
            if canvas_calls is not None:
                canvas_calls.append(
                    {
                        "course_id": course_id,
                        "fetch_imscc": fetch_imscc,
                        "fetch_nq": fetch_nq,
                    }
                )
            if dry_run:
                canvas_status = "DRY_RUN"
            elif course_id in imscc_failures:
                canvas_status = "FAILED"
                agg_errors.append("canvas boom")
            else:
                if fetch_imscc:
                    _make_imscc(
                        imscc_path,
                        rel_path=f"f_{course_id}.txt",
                        body=f"body-{course_id}".encode(),
                    )
                if fetch_nq:
                    _stage_nq_sidecar(staging_dir, course_id)
                if imscc_path.exists():
                    agg_counts["bytes"] = imscc_path.stat().st_size
                canvas_status = "OK"

        # --- Bundle resolution step -----------------------------------------
        bundle: CourseBundle | None = None
        source_name = ""
        if needs_bundle:
            if not fetch_bundle and cached_version == BUNDLE_VERSION:
                source_name = "Bundle (cached)"
                bundle = CourseBundle(course={"id": int(course_id), "name": "C"})
            else:
                # Need Postgres.
                if pg_pool is None:
                    return CourseResult(
                        course_id=course_id,
                        status="FAILED",
                        error=(
                            "bundle missing or stale and no Postgres connection "
                            "configured (rerun with --refresh=bundle and creds)"
                        ),
                    )
                source_name = "Postgres"
                bundle = CourseBundle(
                    course={
                        "id": int(course_id),
                        "name": "C",
                        "course_code": code_map.get(course_id, ""),
                    }
                )
                with contextlib.suppress(Exception):
                    write_bundle(
                        staging_dir,
                        course_id,
                        bundle,
                        source="postgres",
                        schema=pg_schema or "canvas",
                    )

            if cd2_calls is not None:
                cd2_calls.append(
                    {
                        "course_id": course_id,
                        "source_name": source_name,
                        "db": str(staging_dir if source_name != "Postgres" else pg_schema),
                        "conn_is_none": source_name != "Postgres",
                    }
                )

        # --- Emit step ------------------------------------------------------
        if dry_run:
            return CourseResult(course_id=course_id, status="DRY_RUN")

        # Output skip: with all caches present and regen_output False, mimic
        # the mtime-based decision via a quick existence check.
        expected = []
        if "mbz" in export_formats:
            expected.append(course_dir / f"{course_id}.mbz")
        if "html" in export_formats:
            expected.append(course_dir / f"{course_id}-html.zip")
        if "wxr" in export_formats:
            expected.append(course_dir / f"{course_id}.xml.zip")
        if "fileszip" in export_formats and imscc_path.is_file():
            expected.append(course_dir / f"{course_id}-files.zip")
        # If everything is already on disk and we didn't refresh anything,
        # don't rewrite — matches the real mtime path's net effect for tests
        # that pre-stage outputs.
        if (
            not regen_output
            and expected
            and all(p.exists() and p.stat().st_size > 0 for p in expected)
            and not (fetch_imscc or fetch_nq or fetch_bundle)
        ):
            return CourseResult(course_id=course_id, status="SKIP_EXISTS")

        if bundle is not None or needs_bundle:
            course_dir.mkdir(parents=True, exist_ok=True)
            if "mbz" in export_formats:
                (course_dir / f"{course_id}.mbz").write_bytes(b"fake-mbz")
            if "html" in export_formats:
                (course_dir / f"{course_id}-html.zip").write_bytes(b"fake-html-zip")
            if "wxr" in export_formats:
                (course_dir / f"{course_id}.xml.zip").write_bytes(b"fake-wxr-zip")
            if "fileszip" in export_formats and imscc_path.is_file():
                from canvas_export.files_zip import pack_web_resources

                pack_web_resources(imscc_path, course_dir / f"{course_id}-files.zip")
            agg_counts.update(
                {
                    "pages": 1,
                    "assignments": 0,
                    "quizzes": 0,
                    "discussions": 0,
                    "modules": 0,
                    "files": 0,
                    "rubrics": 0,
                }
            )
        elif "fileszip" in export_formats:
            course_dir.mkdir(parents=True, exist_ok=True)
            if imscc_path.is_file():
                from canvas_export.files_zip import pack_web_resources

                pack_web_resources(imscc_path, course_dir / f"{course_id}-files.zip")

        if canvas_status == "FAILED":
            final = "PARTIAL" if bundle is not None else "FAILED"
        else:
            final = "OK"
        return CourseResult(
            course_id=course_id,
            status=final,
            counts=agg_counts,
            error="; ".join(agg_errors) or None,
            failures=agg_failures,
        )

    monkeypatch.setattr(pl, "export_course_full", fake_export_course_full)

    # Avoid signal-handler reinstall noise in tests.
    monkeypatch.setattr(cli, "_install_signal_handlers", lambda: None, raising=False)


def _run_pipeline(
    tmp_path: Path,
    ids_file: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    id_rows: list[tuple[Any, Any]] | None = None,
    extra_args: list[str] | None = None,
    imscc_failures: set[str] | None = None,
    canvas_calls: list[dict[str, Any]] | None = None,
    cd2_calls: list[dict[str, Any]] | None = None,
    set_canvas_token: bool = True,
    include_canvas_base_url: bool = True,
    include_postgres_url: bool = True,
) -> tuple[Any, Path]:
    """Drive pipeline_cmd via CliRunner and return (result, output_dir)."""
    from canvas_export.cli.pipeline import pipeline_cmd

    if id_rows is None:
        id_rows = [(12345, "12345 - DEPTV 200 001 2026SS"), (12346, "12346 - PHYS 101 001 2026SS")]
    _patch_pipeline_dependencies(
        monkeypatch,
        id_rows=id_rows,
        imscc_failures=imscc_failures,
        canvas_calls=canvas_calls,
        cd2_calls=cd2_calls,
    )

    if set_canvas_token:
        monkeypatch.setenv("CANVAS_API_TOKEN", "fake-token")
    else:
        monkeypatch.delenv("CANVAS_API_TOKEN", raising=False)
    out_dir = tmp_path / "out"

    runner = CliRunner()
    args = [
        "--course-ids-file",
        str(ids_file),
        "--output-dir",
        str(out_dir),
    ]
    if include_postgres_url:
        args += ["--postgres-url", "postgresql://fake/fake"]
    if include_canvas_base_url:
        args += ["--canvas-base-url", "https://canvas.test"]
    args += extra_args or []
    result = runner.invoke(pipeline_cmd, args, catch_exceptions=False)
    return result, out_dir


# --------------------------------------------------------------------------- #
# Happy path                                                                  #
# --------------------------------------------------------------------------- #


def test_pipeline_writes_identifier_folders_with_files_zip(
    tmp_path: Path,
    ids_file: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result, out_dir = _run_pipeline(
        tmp_path,
        ids_file,
        monkeypatch,
        extra_args=["--format", "mbz,html,wxr,fileszip"],
    )
    assert result.exit_code == 0, result.output

    folder_a = out_dir / "12345 - DEPTV 200 001 2026SS"
    folder_b = out_dir / "12346 - PHYS 101 001 2026SS"

    assert (folder_a / "12345.mbz").is_file()
    assert (folder_a / "12345-html.zip").is_file()
    assert (folder_a / "12345.xml.zip").is_file()
    assert (folder_b / "12346.mbz").is_file()

    files_zip = folder_a / "12345-files.zip"
    assert files_zip.is_file()
    with zipfile.ZipFile(files_zip) as zf:
        names = [zi.filename for zi in zf.infolist()]
    assert names == ["web_resources/f_12345.txt"]


def test_pipeline_keeps_staging_by_default(
    tmp_path: Path,
    ids_file: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Staging is always kept now — there is no --no-keep-staging flag."""
    result, out_dir = _run_pipeline(tmp_path, ids_file, monkeypatch)
    assert result.exit_code == 0, result.output
    staging = out_dir / "_staging"
    assert staging.is_dir()
    assert (staging / "12345.imscc").is_file()
    assert (out_dir / "12345 - DEPTV 200 001 2026SS" / "12345.mbz").is_file()


# --------------------------------------------------------------------------- #
# Required-env validation                                                     #
# --------------------------------------------------------------------------- #


def test_pipeline_requires_canvas_api_token_when_canvas_fetch_needed(
    tmp_path: Path,
    ids_file: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When some course is missing its imscc/NQ, Canvas creds are required."""
    from canvas_export.cli.pipeline import pipeline_cmd

    monkeypatch.delenv("CANVAS_API_TOKEN", raising=False)
    runner = CliRunner()
    result = runner.invoke(
        pipeline_cmd,
        [
            "--course-ids-file",
            str(ids_file),
            "--output-dir",
            str(tmp_path / "out"),
            "--postgres-url",
            "postgresql://fake/fake",
            "--canvas-base-url",
            "https://canvas.test",
        ],
    )
    assert result.exit_code == 2
    assert "CANVAS_API_TOKEN" in result.output


def test_pipeline_requires_canvas_base_url_when_canvas_fetch_needed(
    tmp_path: Path,
    ids_file: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from canvas_export.cli.pipeline import pipeline_cmd

    monkeypatch.setenv("CANVAS_API_TOKEN", "fake-token")
    monkeypatch.delenv("CANVAS_BASE_URL", raising=False)
    monkeypatch.delenv("CANVAS_API_URL", raising=False)
    runner = CliRunner()
    result = runner.invoke(
        pipeline_cmd,
        [
            "--course-ids-file",
            str(ids_file),
            "--output-dir",
            str(tmp_path / "out"),
            "--postgres-url",
            "postgresql://fake/fake",
        ],
    )
    assert result.exit_code == 2
    assert "canvas-base-url" in result.output.lower()


def test_pipeline_accepts_canvas_api_url_env(
    tmp_path: Path,
    ids_file: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CANVAS_API_URL satisfies the URL requirement (unified with submissions)."""
    monkeypatch.delenv("CANVAS_BASE_URL", raising=False)
    monkeypatch.setenv("CANVAS_API_URL", "https://canvas.test")
    result, _ = _run_pipeline(
        tmp_path,
        ids_file,
        monkeypatch,
        include_canvas_base_url=False,
    )
    assert result.exit_code == 0, result.output


# --------------------------------------------------------------------------- #
# Failure isolation                                                           #
# --------------------------------------------------------------------------- #


def test_pipeline_continues_when_canvas_api_fails_for_one_course(
    tmp_path: Path,
    ids_file: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result, out_dir = _run_pipeline(
        tmp_path,
        ids_file,
        monkeypatch,
        imscc_failures={"12345"},
        extra_args=["--format", "mbz,html,wxr,fileszip"],
    )
    assert result.exit_code == 1
    a_folder = out_dir / "12345 - DEPTV 200 001 2026SS"
    b_folder = out_dir / "12346 - PHYS 101 001 2026SS"
    assert (a_folder / "12345.mbz").is_file()
    assert not (a_folder / "12345-files.zip").exists()
    assert (b_folder / "12346.mbz").is_file()
    assert (b_folder / "12346-files.zip").is_file()


# --------------------------------------------------------------------------- #
# Cache-driven skip / fetch behaviour                                         #
# --------------------------------------------------------------------------- #


def test_pipeline_skips_canvas_step_when_imscc_and_nq_already_staged(
    tmp_path: Path,
    ids_file: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With imscc + NQ sidecar present and no --refresh, Canvas is not contacted."""
    staging = tmp_path / "out" / "_staging"
    for cid in ("12345", "12346"):
        _make_imscc(staging / f"{cid}.imscc", rel_path=f"f_{cid}.txt", body=f"body-{cid}".encode())
        _stage_nq_sidecar(staging, cid)

    canvas_calls: list[dict[str, Any]] = []
    result, _out_dir = _run_pipeline(
        tmp_path,
        ids_file,
        monkeypatch,
        canvas_calls=canvas_calls,
    )
    assert result.exit_code == 0, result.output
    assert canvas_calls == []
    assert "canvas-api:" in result.output


def test_pipeline_fully_offline_when_all_caches_present(
    tmp_path: Path,
    ids_file: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With imscc + NQ + bundle all current, no creds are required at all."""
    from canvas_export.cli import pipeline as pl

    staging = tmp_path / "out" / "_staging"
    for cid in ("12345", "12346"):
        _make_imscc(staging / f"{cid}.imscc", rel_path=f"f_{cid}.txt", body=f"body-{cid}".encode())
        _stage_nq_sidecar(staging, cid)
        _stage_bundle(staging, cid, course_code=f"X{cid}")

    monkeypatch.setattr(pl, "make_pool", lambda *a, **kw: pytest.fail("make_pool called"))
    monkeypatch.delenv("POSTGRES_URL", raising=False)
    monkeypatch.delenv("POSTGRES_SECRET_ID", raising=False)
    monkeypatch.delenv("CANVAS_API_TOKEN", raising=False)
    monkeypatch.delenv("CANVAS_BASE_URL", raising=False)
    monkeypatch.delenv("CANVAS_API_URL", raising=False)

    canvas_calls: list[dict[str, Any]] = []
    cd2_calls: list[dict[str, Any]] = []
    _patch_pipeline_dependencies(
        monkeypatch,
        id_rows=[],
        canvas_calls=canvas_calls,
        cd2_calls=cd2_calls,
    )

    result = CliRunner().invoke(
        pl.pipeline_cmd,
        [
            "--course-ids-file",
            str(ids_file),
            "--output-dir",
            str(tmp_path / "out"),
        ],
        catch_exceptions=False,
    )
    assert result.exit_code == 0, result.output
    assert canvas_calls == []
    assert all(c["source_name"] == "Bundle (cached)" for c in cd2_calls)


def test_pipeline_refresh_bundle_only_forces_postgres_fetch(
    tmp_path: Path,
    ids_file: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """--refresh=bundle: bundle re-fetched from Postgres; imscc/NQ caches reused."""
    staging = tmp_path / "out" / "_staging"
    for cid in ("12345", "12346"):
        _make_imscc(staging / f"{cid}.imscc", rel_path=f"f_{cid}.txt", body=f"body-{cid}".encode())
        _stage_nq_sidecar(staging, cid)
        _stage_bundle(staging, cid, course_code=f"X{cid}")

    canvas_calls: list[dict[str, Any]] = []
    cd2_calls: list[dict[str, Any]] = []
    result, _out_dir = _run_pipeline(
        tmp_path,
        ids_file,
        monkeypatch,
        extra_args=["--refresh=bundle"],
        canvas_calls=canvas_calls,
        cd2_calls=cd2_calls,
    )
    assert result.exit_code == 0, result.output
    assert canvas_calls == []  # imscc + NQ are cached, no refetch
    assert all(c["source_name"] == "Postgres" for c in cd2_calls)


def test_pipeline_refresh_imscc_nq_only_forces_canvas_fetch(
    tmp_path: Path,
    ids_file: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """--refresh=imscc,nq: Canvas API runs even when caches present; bundle stays cached."""
    staging = tmp_path / "out" / "_staging"
    for cid in ("12345", "12346"):
        _make_imscc(staging / f"{cid}.imscc", rel_path=f"f_{cid}.txt", body=f"body-{cid}".encode())
        _stage_nq_sidecar(staging, cid)
        _stage_bundle(staging, cid, course_code=f"X{cid}")

    canvas_calls: list[dict[str, Any]] = []
    cd2_calls: list[dict[str, Any]] = []
    result, _out_dir = _run_pipeline(
        tmp_path,
        ids_file,
        monkeypatch,
        extra_args=["--refresh=imscc,nq"],
        canvas_calls=canvas_calls,
        cd2_calls=cd2_calls,
        # No Postgres needed when bundle isn't being refreshed.
        include_postgres_url=False,
    )
    assert result.exit_code == 0, result.output
    by_id = {c["course_id"]: c for c in canvas_calls}
    assert set(by_id) == {"12345", "12346"}
    for c in canvas_calls:
        assert c["fetch_imscc"] is True
        assert c["fetch_nq"] is True
    assert all(c["source_name"] == "Bundle (cached)" for c in cd2_calls)


def test_pipeline_refresh_all_refetches_everything(
    tmp_path: Path,
    ids_file: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Bare --refresh expands to all three kinds."""
    staging = tmp_path / "out" / "_staging"
    for cid in ("12345", "12346"):
        _make_imscc(staging / f"{cid}.imscc", rel_path=f"f_{cid}.txt", body=f"body-{cid}".encode())
        _stage_nq_sidecar(staging, cid)
        _stage_bundle(staging, cid, course_code=f"X{cid}")

    canvas_calls: list[dict[str, Any]] = []
    cd2_calls: list[dict[str, Any]] = []
    result, _ = _run_pipeline(
        tmp_path,
        ids_file,
        monkeypatch,
        extra_args=["--refresh"],
        canvas_calls=canvas_calls,
        cd2_calls=cd2_calls,
    )
    assert result.exit_code == 0, result.output
    assert {c["course_id"] for c in canvas_calls} == {"12345", "12346"}
    assert all(c["source_name"] == "Postgres" for c in cd2_calls)


def test_pipeline_refresh_unknown_kind_rejected(
    tmp_path: Path,
    ids_file: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from canvas_export.cli.pipeline import pipeline_cmd

    result = CliRunner().invoke(
        pipeline_cmd,
        [
            "--course-ids-file",
            str(ids_file),
            "--output-dir",
            str(tmp_path / "out"),
            "--refresh=nope",
        ],
        catch_exceptions=False,
    )
    assert result.exit_code != 0
    assert "--refresh" in result.output


# --------------------------------------------------------------------------- #
# Stale bundle handling                                                       #
# --------------------------------------------------------------------------- #


def test_pipeline_stale_bundle_falls_through_to_postgres(
    tmp_path: Path,
    ids_file: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A cached bundle older than BUNDLE_VERSION should be ignored (treated
    as cache-miss), the Postgres fetch re-runs, and the tee overwrites
    the stale file with a current-version bundle."""
    from canvas_export.bundle import BUNDLE_VERSION, bundle_version_of

    staging = tmp_path / "out" / "_staging"
    _write_stale_bundle(staging, "12345")
    _write_stale_bundle(staging, "12346")
    # Pre-stage imscc + NQ so the test exercises only the bundle path.
    for cid in ("12345", "12346"):
        _make_imscc(staging / f"{cid}.imscc", rel_path=f"f_{cid}.txt", body=f"body-{cid}".encode())
        _stage_nq_sidecar(staging, cid)
    assert bundle_version_of(staging, "12345") == BUNDLE_VERSION - 1

    cd2_calls: list[dict[str, Any]] = []
    result, out_dir = _run_pipeline(
        tmp_path,
        ids_file,
        monkeypatch,
        cd2_calls=cd2_calls,
    )
    assert result.exit_code == 0, result.output
    assert all(call["source_name"] == "Postgres" for call in cd2_calls)
    assert bundle_version_of(out_dir / "_staging", "12345") == BUNDLE_VERSION
    assert bundle_version_of(out_dir / "_staging", "12346") == BUNDLE_VERSION


def test_pipeline_stale_bundle_without_postgres_fails_fast(
    tmp_path: Path,
    ids_file: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Stale bundle for any course requires Postgres at startup. Without
    a configured URL the run fails fast with a clear message — no per-
    course processing happens."""
    from canvas_export.cli import pipeline as pl

    staging = tmp_path / "out" / "_staging"
    for cid in ("12345", "12346"):
        _make_imscc(staging / f"{cid}.imscc", rel_path=f"f_{cid}.txt", body=f"body-{cid}".encode())
        _stage_nq_sidecar(staging, cid)
    _write_stale_bundle(staging, "12345")
    _stage_bundle(staging, "12346", course_code="OK")

    monkeypatch.setattr(pl, "make_pool", lambda *a, **kw: pytest.fail("make_pool called"))
    monkeypatch.delenv("POSTGRES_URL", raising=False)
    monkeypatch.delenv("CANVAS_API_TOKEN", raising=False)

    cd2_calls: list[dict[str, Any]] = []
    _patch_pipeline_dependencies(monkeypatch, id_rows=[], cd2_calls=cd2_calls)

    out_dir = tmp_path / "out"
    result = CliRunner().invoke(
        pl.pipeline_cmd,
        [
            "--course-ids-file",
            str(ids_file),
            "--output-dir",
            str(out_dir),
        ],
        catch_exceptions=False,
    )
    assert result.exit_code == 2
    assert cd2_calls == []
    assert "--postgres-url" in result.output


# --------------------------------------------------------------------------- #
# Missing-from-CD2 fallback                                                   #
# --------------------------------------------------------------------------- #


def test_pipeline_falls_back_to_course_id_folder_when_identifier_missing(
    tmp_path: Path,
    ids_file: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result, out_dir = _run_pipeline(
        tmp_path,
        ids_file,
        monkeypatch,
        id_rows=[(12345, "12345 - DEPTV 200 001 2026SS")],
    )
    assert result.exit_code == 0, result.output
    assert (out_dir / "12345 - DEPTV 200 001 2026SS" / "12345.mbz").is_file()
    assert (out_dir / "12346" / "12346.mbz").is_file()
    assert "falling back to plain" in result.output


# --------------------------------------------------------------------------- #
# --regen-output                                                              #
# --------------------------------------------------------------------------- #


def test_pipeline_regen_output_rebuilds_even_when_caches_unchanged(
    tmp_path: Path,
    ids_file: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cold path: no caches yet. Even with everything in place after the
    first run, --regen-output rewrites the output folder. We verify the
    rebuild path by exercising the second run."""
    # First run: cold. Populates staging + output.
    result, out_dir = _run_pipeline(tmp_path, ids_file, monkeypatch)
    assert result.exit_code == 0, result.output

    output_path = out_dir / "12345 - DEPTV 200 001 2026SS" / "12345.mbz"
    assert output_path.is_file()
    first_bytes = output_path.read_bytes()
    output_path.write_bytes(b"sentinel")

    # Second run with --regen-output and the same staging: output rewritten.
    result, _ = _run_pipeline(
        tmp_path,
        ids_file,
        monkeypatch,
        extra_args=["--regen-output"],
    )
    assert result.exit_code == 0, result.output
    assert output_path.read_bytes() == first_bytes
