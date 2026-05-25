# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Common commands

```bash
uv sync --extra dev         # install deps + dev tools into .venv
uv run ruff check           # lint
uv run ty check             # type check (Astral's ty, not mypy)
uv run pytest               # tests
uv run pytest tests/unit/test_moodle_emitters.py::test_name   # single test
uv run pytest -m xsd        # XSD-validation tests (skipped if XSDs not vendored)
```

The "build" before pushing is the trio: `ruff check`, `ty check`, `pytest`. Pre-commit hooks (`uvx pre-commit install`) run ruff + ty but **not** pytest.

## Architecture

The CLI has two sibling subcommands: **`pipeline`** (course-content offline backups; the bulk of this codebase) and **`submissions`** (student-data REST export; see [`submissions` subcommand](#submissions-subcommand) at the bottom). They share `.env` autoload, the parallel course runner (`cli/_runners.py::run_courses`), signal-driven cooperative shutdown, and the optional `--audit-log` writer; everything else is disjoint.

### `pipeline` subcommand

Each worker in the thread pool runs one course end-to-end through Canvas API → CD2 bundle → emit — there is no phase-major split where every worker has to wait at a barrier. Each per-course step auto-skips when its staging artefact is already on disk, so the same command serves as fetcher, exporter, or replay tool.

Per-course steps (`orchestrator.export_course_full`):

1. **Canvas API step** (`canvas_api/`): calls Canvas's Content Exports endpoint, polls, downloads the `.imscc` Canvas builds server-side, and writes a New Quizzes sidecar from `/api/quiz/v1/`. We don't construct the cartridge ourselves on this path. Outputs land in `<staging>/`. Auto-skipped per course when `<staging>/<cid>.imscc` + `<staging>/<cid>-new-quizzes.json.gz` are both present; force a refetch with `--refresh=imscc,nq` (or bare `--refresh`).
2. **CD2 bundle step**: reads the cached `<staging>/<cid>.json.gz` when present and current; otherwise pulls raw rows from a Canvas Data 2 Postgres replica and tees the result back to cache. Postgres is contacted only when the cache is missing/stale or `--refresh=bundle` is set. The Postgres connection is borrowed from the shared pool only for the fetch and released before emit so a slow `.mbz` build doesn't hold a conn.
3. **Emit step**: runs format-specific emitters (`mbz`/`html`/`wxr`) whose outputs land **directly** in `<output-dir>/<course_identifier>/`. When `fileszip` is in `--format`, the matching imscc's `web_resources/` is repacked into `<cid>-files.zip` inside the same per-course pass (`files_zip.pack_web_resources` raw-copies each member's compressed bytes — no decompress/recompress). Each per-course folder is published via a tmp-dir + atomic rename so a killed worker leaves no half-populated public folder. Emit is auto-skipped when every requested-format output exists and is no older than the newest staging file for that course; `--regen-output` forces a rebuild.

A slow Canvas export only blocks its own course — other workers stream through their bundle/emit work in parallel. The pre-flight identifier resolution (one Postgres query when pg creds are configured, else a staged-bundle read) builds the `folder_map` before workers start so the per-course idempotency check knows the output directory up front.

Staging only ever holds intermediates: `<cid>.imscc`, `<cid>-new-quizzes.json.gz`, `<cid>.json.gz` (bundle cache). Emitter outputs (`.mbz` / `-html.zip` / `.xml.zip` / `-files.zip`) only exist under `<output-dir>/<course_identifier>/`. Staging is never auto-cleaned.

For fast offline iteration on emitter bugs, pre-stage everything and rerun with `--regen-output`. With every cache present and no `--refresh`, the pipeline never reads `POSTGRES_URL`, `CANVAS_API_TOKEN`, or AWS Secrets Manager — credentials are not required.

### CD2 data flow

```
queries.py  ──►  postgres/client.py  ──►  CourseBundle  ──►  emitters/*  ──►  package/*  ──►  zip on disk
                       │                       ▲
                       └─ bundle/ (gzipped     │
                          JSON replay layer) ──┘
```

- **`queries.py`** is the *single* SQL surface. Every per-course query lives here, all parameterised with `%(course_id)s`. If CD2/DAP table names differ in your replica (`modules` vs. `context_modules`), this is the only file to edit.
- **`course_bundle.py`** — `CourseBundle` is a flat dataclass of raw row dicts (one dict per CD2 row). Fetchers produce it; emitters consume it. Add new fields at the end with defaults so existing fixtures keep working.
- **`bundle/`** — gzipped JSON serialization of a `CourseBundle` (`<course_id>.json.gz`). Non-JSON-native scalars (`datetime`, `Decimal`, `bytes`, `UUID`) are wrapped in a `{"__t__": "<tag>", "v": "..."}` sentinel so the round-trip is lossless. JSON-encoded blob fields (e.g. `quiz_questions.question_data`) are kept as raw strings — never re-parse at write time, since that would hide encoding bugs the bundle is meant to surface.
- **`emitters/`** — one subpackage per output format (`moodle/` for `.mbz`, `html_site/` for the static site, `wxr/` for WordPress). The Moodle emitter targets `MOODLE_405_STABLE` build constants. **Production runs Moodle 4.5.11** ([release](https://github.com/moodle/moodle/releases/tag/v4.5.11)) — for restore-side bug checks, pin to the `v4.5.11` tag, not the `MOODLE_405_STABLE` branch (which moves with each point release). Example: `gh api 'repos/moodle/moodle/contents/<path>?ref=v4.5.11' --jq .content | base64 -d`.
- **`package/`** — deterministic zip / tar writers (`MoodleBackupWriter`, `ZipWriter`) used by all emitters. Pinned mtimes and sorted members; this is what makes byte-identical re-runs possible.
- **`orchestrator.py`** — the *only* place per-course `try/except` lives. `export_course_full` is the single per-course entry point; one course's failure must never kill the run. Emits `CourseResult` with status `OK | PARTIAL | FAILED | SKIP_EXISTS | DRY_RUN | NOT_FOUND` and a `failures: list[FailureDetail]` tagged by phase (`canvas_api` / `fetch` / `emit` / `worker`). Failures persist diagnostics under `exports/FAILED/` and to the `--audit-log` JSONL if set.
- **`shutdown.py`** — first SIGINT/SIGTERM sets a shared event so workers finish in-flight courses; a second falls through to default handler for an immediate exit. Tests reset state via monkeypatch.

### Canvas API path

`canvas_api/content_export.py` drives Canvas's Content Exports endpoint (poll loop, status transitions). The `--canvas-lti-wait-timeout` is a per-state cap layered under `--canvas-poll-timeout` so one stuck LTI tool can't hold a worker for the full poll budget. When the export hangs in `waiting_for_external_tool`, the cartridge build is retried once with Quiz LTI (New Quizzes) excluded so it still completes; the resulting cartridge is marked `PARTIAL` when the NQ sidecar fetch also fails to backfill the dropped NQs. Both the retry and the sidecar fetch are always on (no CLI knobs).

### New Quizzes (Quiz LTI / Quizzes.Next) sidecar

New Quizzes are a separate Canvas product from Classic Quizzes — their question content lives outside CD2/DAP and the IMSCC export only carries an LTI launch shell. The only source of NQ items is Canvas's `/api/quiz/v1/` REST API, fetched by `canvas_api/new_quizzes.py` as a sub-step of the Canvas API step. Auto-skipped when the sidecar file is present; force a refetch with `--refresh=nq` (or `--refresh`). Results land in a per-course sidecar `<staging>/<course_id>-new-quizzes.json.gz` next to the `.imscc` (same gzipped-JSON sentinel-wrapper shape as `bundle/io.py`).

Downstream in the emit step, `orchestrator.emit_from_bundle` reads the sidecar if present (the staging directory is passed as `imscc_dir`) and populates four `CourseBundle.new_quiz*` fields. The Moodle emitter then renders each NQ as a real `mod_quiz` activity: the shadow assignment Canvas auto-creates for the gradebook is suppressed via `emitters/shadow.py` (NQ-FK signal — `submission_types=external_tool` alone is NOT enough because any external tool produces the same shape); the planner emits a `quiz` `ActivityRef` with `canvas_kind="new_quiz"`; `activities/quizzes.py` dispatches on `canvas_kind`; questions are translated to the same `QuestionData`/`Answer` intermediate Classic Quizzes use by `emitters/moodle/qbank/new_quiz_mapping.py` and rendered via the existing per-qtype helpers in `qbank/mapping.py` — no template duplication.

Canvas quirk worth remembering: the `/api/quiz/v1/` response's `id` field IS the assignment id (the endpoint URL is `…/quizzes/:assignment_id`); the separate `assignment_id` key is commonly returned as `null`. Shadow-map building falls back to `id` when `assignment_id` is missing.

## Reference docs (`docs/`)

Two folders, very different relevance.

### Primary: `docs/canvas_data_api/`

The Canvas namespace of Instructure DAP — the schema behind the CD2 Postgres replica `queries.py` reads from. One file per table (~95). **Consult when reasoning about row shapes, column semantics, enum values, or writing/modifying SQL** — not just when a file imports `CourseBundle`. Most cd2-path tasks need a peek at one or two `<table>.md` files; few need the whole folder.

- `README.md` — type notation, soft-delete (`workflow_state != 'deleted'`), polymorphic-owner pattern (always filter `context_id` together with `context_type`), enum `__dap_unspecified__` sentinel.
- `query_patterns.md` — postgres scoping shapes, `{db}` schema interpolation safety, JSON casting (DAP delivers JSON as text; cast to `jsonb`), indexing notes.

### On-demand only: `docs/moodle_schema/`

Vendored Moodle 4.5.11 `install.xml` files for the activity modules we emit (`mod/<modname>_install.xml`), the question types we render (`question_types/<qtype>_install.xml`), and a curated extract of relevant core tables (`core_tables.md`). Pinned to git tag `v4.5.11`, not `MOODLE_405_STABLE`. **Consult only when touching `src/canvas_export/emitters/moodle/`** and you need to know whether a Moodle column is bounded (e.g., "is `forum.name` 255 or wider?"). Postgres restores hard-fail on overflow; the `max_chars` Jinja filter in `_render.py` is the boundary. README inside the folder documents refresh and current overflow-risk status.

⚠️ **`install.xml` is the DB schema, not the `.mbz` backup format.** It answers "is this column wide enough?" and nothing else. The authority for **`.mbz` element names and tree structure** is upstream Moodle's per-plugin backup code, none of which is vendored.

We have **exhaustive digests at `docs/moodle_schema/backup/`** — one md per backup-XML-producing plugin in core Moodle 4.5.11. Covers all 24 activity modules (`mod_*.md`), all 18 question types incl. 3 special cases (`qtype_*.md` + `questions_xml.md`), both advanced grading forms (`gradingform_*.md` + `grading_xml.md`), every subplugin that ships a backup file — assignsubmission (file, onlinetext), assignfeedback (comments, editpdf, file), quizaccess (seb), qbank (comment, customfields) — both core blocks with backup stepslibs (html, rss_client), and all course-/activity-scope shared XML files (course, section, module, files, inforef, roles, gradebook, grades, grading, questions, scales, outcomes, groups, block, moodle_backup, completion, calendar, filters, badges, competencies).

**Read `docs/moodle_schema/backup/README.md` first** — it catalogues all the source aliases that cause silent restore failures (`quiz.attempts` → `<attempts_number>`, `quiz_grades.grade` → `<gradeval>`, `quiz_attempts.attempt` → `<attemptnum>`, `rating.rating` → `<value>` in forum/data/glossary, `glossary_alias.alias` → `<alias_text>`, `chat_messages.message` → `<message_text>`, `chat_messages.issystem` → `<system>`, `lesson_answers.answer` → `<answer_text>` (with underscore, *not* the same as questions.xml's `<answertext>`), `question_answers.answer` → `<answertext>`, `question_dataset_items.itemnumber` → `<number>`, `course_sections.section` → `<number>`, `course_sections.availability` → `<availabilityjson>`); the upstream-typo element names you must mirror byte-for-byte (`<timemcreated>` for book chapters, `<analys>` in survey, `<refrencedobjective>` in scorm, `<headlesss>` in bigbluebuttonbn); and the element-name traps (`gradingform_rubric` uses `<criteria>`/`<criterion>` *without* the `rubric_` prefix; `gradingform_guide` uses run-together `<guidecriteria>`/`<guidecriterion>` *without* the underscore).

DB-side complement: `docs/moodle_schema/{mod,question_types,gradingform,subplugins}/` vendor the relevant `install.xml` files; `docs/moodle_schema/core_tables.md` extracts the core tables we touch (including the recently added `grading_*`, `question_references`, `question_set_references`, `question_hints`).

When the digest looks stale or you need a detail not captured, fetch upstream at tag `v4.5.11` (commands in both `docs/moodle_schema/README.md` and `docs/moodle_schema/backup/README.md`). Upstream PHP wins; update the digest in place.

### On-demand only: `docs/canvas_rest_api/`

The live Canvas HTTP API — only used by `src/canvas_export/canvas_api/`. 136 resource files. **Do not load proactively.** Reach for it only when:

- you're modifying code in `canvas_api/` and need to look up the actual endpoint shape, or
- a task asks about a Canvas REST endpoint, OAuth scope, or response field by name.

The big files are huge (`courses.md` ≈ 230 KB / ~55K tokens; `assignments.md`, `users.md`, `discussion_topics.md` are 80–125 KB). Don't `Read` these whole — grep for the endpoint or method name first, then `Read` with `offset`/`limit` around the hit.

`docs/canvas_rest_api/README.md` covers cross-cutting conventions (pagination, `progress_url` polling, rate-limit shape) and is small — fine to load when working in `canvas_api/`.

To refresh: each folder's README documents its own regeneration process.

## External references

When the vendored docs don't cover something:

- **Canvas community forums** (real-world quirks, undocumented behavior): <https://community.instructure.com/en/categories/canvas>
- **Moodle docs + forums** (backup XML format, restore semantics, qtype/grading internals): <https://moodle.org/public/search#gsc.tab=0>

## Conventions worth knowing

- Two runs over the same input must produce byte-identical artefacts. The `package/` writers and `emitters/moodle/_ids.py` are how that's achieved (pinned mtimes, sorted members, hash-derived integer IDs); preserve those properties when adding emitter logic.
- ADHOC assignment overrides and any per-student state (submissions, enrollments, conversations) are intentionally excluded — these exports target courses with no student data yet.
- Canvas quiz types without a 1:1 Moodle equivalent are mapped rather than dropped. **Classic Quizzes:** `fill_in_multiple_blanks` and `multiple_dropdowns` become Moodle `multianswer` (CLOZE) with one subquestion per `[blank_id]` token (every block weight is the integer `1` — Moodle's CLOZE regex rejects decimals/negatives); `file_upload` becomes a Moodle `essay` configured for file submission; `calculated_question` maps to Moodle `qtype_calculated` — Canvas's `formulas` + `variables` + pre-materialised `answer_data` variants translate to a single answer-formula row plus one `dataset_definition` per wildcard with numbered `dataset_items` (downgrades to description only when those source fields are missing, surfacing `quiz_downgrade_calculated_no_variants`). Canvas Classic uses `[a]` for wildcards in question text and bare `a` in formulas; both rewrite to `{a}` for Moodle. **New Quizzes:** `rich-fill-blank` maps to `shortanswer` for a single open-entry blank, or `multianswer` (CLOZE) with SHORTANSWER children (open-entry blanks) and MULTICHOICE children (dropdown blanks using each blank's per-blank `choices` array; wordbank blanks using the shared `word_bank_choices` pool — Moodle has no "use each word once" enforcement so the no-reuse constraint is lost); `file-upload` maps to `essay` with attachments enabled (same shape as the Classic mapping); `categorization` maps to `match` — each distractor becomes a subquestion with its correct-category label on the right side, so Moodle's dropdown dedupes to one row per category and the per-item knowledge test is preserved (loses the drag-into-bucket UX and the all-or-nothing score semantic since Moodle `match` scores per pair). Categorization "decoy" distractors not assigned to any category get a synthetic `(none of these)` target so the student must explicitly pick it for them; `ordering` maps to `qtype_ordering` (in Moodle 4.5+ core) — one `<answer>` per item with `fraction` encoding the 1-based correct position; `gradingtype=-1` (GRADING_ALL_OR_NOTHING) matches NQ's `DeepEquals`. Author-supplied `top_label`/`bottom_label` are appended to the stem since qtype_ordering has no scale-label slot. `BankEntry` random pulls map to `qtype=random` with a `<question_set_reference>` on the slot pointing at the bank's question_category (`questionscontextid = course context`, `filtercondition` JSON encodes `category.values=[bank_cat_id]` and `includesubcategories=false`); the question record is named `Random (<bank title>)` and carries NO `<plugin_qtype_*_question>` subtree, matching Moodle's own backups (`backup_qtype_random_plugin` doesn't exist, so `backup_structure_step` skips it — see `docs/moodle_schema/backup/qtype_random.md`). Random pulls without a resolvable `bank_id` fall back to a description placeholder and record `quiz_downgrade_nq_bank_entry_random_no_bank`. `formula` maps to Moodle `qtype_calculated` — `scoring_data.value.formula` + `variables` + `generated_solutions` translate the same way as Classic `calculated_question`; tolerance comes from the `numeric` block (`margin_type=percent` → relative tolerance scaled by 100, else nominal). `hot-spot` still downgrades to `description`. NQ `choice` with `scoring_algorithm=VaryPointsByAnswer` is treated as single-select with per-option weights from `scoring_data.values` (Moodle normalises so the top-points choice = 1.0 and lower-points choices get proportional fractions). NQ `multi-answer` with `scoring_algorithm=AllOrNothing` pins each wrong option's fraction to -1.0 so any single wrong selection caps the score at 0 — Moodle's closest approximation; strict all-or-nothing also requires no partial credit on a subset-of-correct response, which Moodle multichoice can't enforce (records `quiz_downgrade_nq_all_or_nothing_to_partial`). Stimulus items (case-based reading passages shared by multiple questions) also render as `description` but concatenate the three rich-text fields Canvas exposes on a `StimulusItem` (`title`, `instructions`, `body` — see `docs/canvas_rest_api/new_quiz_items.md`) so none are dropped, with `max_mark=0` and no contribution to the quiz's `sum_grades`. Quiz length and ordering are preserved in all cases. Do not silently drop unsupported types.
- File embedding in `.mbz` happens automatically in `pipeline`: the emit step receives `imscc_dir=<staging>`, so whenever the Canvas API step (or a prior run) has staged a `<cid>.imscc`, the Moodle emitter embeds `web_resources/` blobs as `mod_resource` content and rewrites inline Canvas file URLs in pages, assignments, forums, quizzes, questions, and the course summary to `@@PLUGINFILE@@`. Without an `.imscc` in staging for a given course, that course's `.mbz` is metadata-only (`files.xml` is an empty stub, HTML bodies retain Canvas absolute URLs); the `<course_id>-files.zip` simply isn't emitted (no imscc to pack). When `fileszip` is in `--format` and the imscc is present, the same per-course worker repacks `web_resources/` into `<output>/<slug>/<cid>-files.zip` via `files_zip.pack_web_resources`, which raw-copies each `web_resources/` zip member's already-compressed bytes verbatim (Canvas DEFLATEs them and the content is already-compressed media, so a decompress/recompress pass would be ~all cost, no benefit). HTML output never embeds blobs regardless. To force the metadata-only `.mbz`, delete the per-course `<staging>/<cid>.imscc` before the run.
- WXR `<img>` and `<a>` elements pointing at Canvas file URLs (`/courses/{cid}/files/{fid}`) are preserved intact (no `<em>` substitution) and annotated with three cd2-derived attributes for downstream import: `data-imscc-path` (rel-path inside `web_resources/`, derived from `attachments.filename`, matches the imscc zip entry by construction), `data-canvas-folder` (verbatim `folders.full_name`), and `data-canvas-filename` (verbatim `attachments.display_name`). The annotation needs no imscc at export time — the rel-path is computed from cd2 alone. Shared resolver lives in `src/canvas_export/canvas_files.py`; Moodle's `--imscc-dir` path imports from there too.
- `tests/` relaxes a few `ty` rules (lxml `find().findtext()` chains, intentional bad-key/bad-value injections in bundle-IO tests). See `[[tool.ty.overrides]]` in `pyproject.toml` before adding broad ignores.

## `submissions` subcommand

`canvas-exporter submissions` is a separate top-level command that lives next to `pipeline`. It pulls student-side data (submissions, grades, comments, rubric assessments, classic-quiz responses, discussions, peer reviews, group membership) from the Canvas REST API and writes per-course CSVs + binary attachments — the inverse of `pipeline`'s no-student-data course-content backups. It does **not** read Postgres / CD2; it does **not** use `canvasapi` (uses a hand-rolled REST client with rate-limit gating and parallel pagination); it does **not** share an output root with `pipeline`.

Code lives under `src/canvas_export/submissions/` plus `src/canvas_export/canvas_api/rest_client.py` (the REST client is under `canvas_api/` so it's reachable from other code in the future):

- `cli/submissions.py` — the Click command. Parses flags, builds `SubmissionsConfig`, hands a per-course closure to `cli/_runners.py::run_courses`. Writes its own canvas-dl-shaped `summary.json` and `run_logs/course_runs.csv` AND emits a `CourseResult` per course so the shared `--audit-log` JSONL works the same way as `pipeline`.
- `submissions/orchestrator.py::export_course_submissions` — the per-course entry point. Sequentially runs the per-content-type exporters under `submissions/exporters/` (`groups`, `peer_reviews`, `assignments`, `discussions`, `quizzes`, `new_quizzes`, `gradebook`), drains the per-course `FileDownloader` pool, and returns a stats dict.
- `submissions/exporters/*` — one file per content type. Each takes a `CanvasClient`, `SubmissionsConfig`, the course dict, the per-course root, and (where applicable) the shared `FileDownloader`/`Manifest`/`CourseCsvs`. Ported verbatim from the standalone `canvas-assignment-submission-download` project.
- `submissions/{csvs,downloader,manifest,paths,nq_launch,_csv_filters,readme_template}.py` — the same support modules from the source project.
- `canvas_api/rest_client.py` — the `CanvasClient` class (rate-limit gating via `X-Rate-Limit-Remaining`, parallel `Link`-header pagination fan-out, DocViewer JWT resolver for SpeedGrader annotated PDFs).

Submission code is ported verbatim and consumes untyped Canvas REST JSON via `dict.get()` chains; `pyproject.toml` relaxes a few `ty` rules for `src/canvas_export/submissions/**` and `src/canvas_export/canvas_api/rest_client.py` to match how the existing project relaxes `tests/` and `scripts/`. Do not add broad ignores elsewhere — confine relaxations to those directories.

Concurrency model differs from `pipeline`: there's no staging dir, no CD2 connection pool. Each course gets its own thread (`--course-parallelism`, default 4) and its own per-course `FileDownloader` thread pool for attachments (`--download-workers`, default 16). The two flags are intentionally named differently from `pipeline`'s `--workers` (= concurrent courses) so the disjoint vocabularies don't collide.

Folder naming differs from `pipeline`: `submissions` writes `<out-dir>/<safe_name>_<course_id>/` by default (or `<out-dir>/<course_identifier>/` when `--course-mapping` supplies an identifier), NOT the `pipeline`'s CD2-derived `<output-dir>/<identifier_folder_name>/`. The two pipelines deliberately don't share an output root.

`submissions` does NOT contact Postgres, Secrets Manager, or `canvasapi`; the only credential it needs is `CANVAS_API_URL` + `CANVAS_API_TOKEN` (with `CANVAS_API_KEY` accepted as a legacy alias). New Quizzes per-question student responses come from a headless LTI 1.3 launch (`submissions/nq_launch.py`) that mints a `quiz-api` JWT — Canvas tokens are not accepted at that host. PyJWT is required for that path (declared in `pyproject.toml`).

