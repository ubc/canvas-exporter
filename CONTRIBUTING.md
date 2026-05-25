# Contributing to canvas-exporter

Thanks for your interest in improving `canvas-exporter`. This guide covers the
local setup, the checks that must pass before a change merges, and the few
conventions that keep the exporters predictable.

## Setup

The project targets **Python 3.14** and uses [uv](https://docs.astral.sh/uv/).

```bash
uv sync --extra dev          # install deps + dev tools into .venv
uv run canvas-exporter --help  # verify
```

## The build (run before pushing)

The "build" is a trio of fast checks that should be clean before you push:

```bash
uv run ruff check            # lint
uv run ty check              # type check (Astral's ty, not mypy)
uv run pytest                # tests (in-memory fixtures; no live Postgres)
```

Run a single test with
`uv run pytest tests/unit/test_moodle_emitters.py::test_name`.

### Pre-commit hooks

```bash
uvx pre-commit install                # run ruff + ty on every commit
uvx pre-commit run --all-files        # one-off across the whole repo
```

Hooks run ruff + ty but **not** pytest — run `uv run pytest` yourself or rely
on CI.

## Conventions worth knowing

- **Byte-identical output.** Two runs over the same input must produce
  byte-identical artefacts. The `package/` writers and
  `emitters/moodle/_ids.py` achieve this with pinned mtimes, sorted members,
  and hash-derived integer IDs — preserve those properties when adding
  emitter logic.
- **`queries.py` is the single SQL surface.** Every per-course CD2 query
  lives in `src/canvas_export/queries.py`. If your replica uses different
  table names, that's the only file to edit.
- **No student data in `pipeline`.** Per-student state (submissions,
  enrollments, conversations) and ADHOC assignment overrides are intentionally
  excluded — these exports target courses with no student data yet. (The
  separate `submissions` subcommand is the one that handles student data.)
- **Don't commit secrets or data.** `.env`, `exports/`, `submissions/`,
  `run_logs/`, and `samples/` are gitignored. Keep credentials in `.env`
  (see `.env.example`).

More architecture detail lives in [`CLAUDE.md`](CLAUDE.md) and the reference
docs under [`docs/`](docs/).
