# Example operator runbook

This is a worked-example operator runbook (originally built around an
institutional deployment). It references infrastructure — a VPN, an
SSO/SAML AWS profile, an AWS Secrets Manager secret id — by placeholder.
Substitute your own institution's equivalents.

The tool runs three phases per course in a single command: pull a
Canvas `.imscc`, pull the matching CD2 (Postgres) data, and combine
them into a per-course folder of artefacts you can hand to the
receiving LMS team.

## One-time setup

```bash
git clone <your-repo-url>
cd canvas-exporter
uv sync --extra dev
```

Create `.env` in the repo root with these five variables:

```
CANVAS_API_TOKEN=<paste-your-token-here>
CANVAS_BASE_URL=https://<your-institution>.instructure.com
AWS_PROFILE=<your-aws-profile>
AWS_REGION=<your-aws-region>
POSTGRES_SECRET_ID=<your-secrets-manager-secret-id>
```

- The Canvas token comes from **Account → Settings → New Access Token**
  in Canvas. The token must have read access to every course you'll
  migrate.
- The CLI auto-loads `.env` on every run, so you don't need to put any
  of these on the command line.

You also need `saml2aws` set up for your AWS profile (talk to your
platform team if it isn't already).

## Each migration session

1. **Connect to your institution's VPN** if the Postgres replica is
   network-restricted. Without it the Canvas API half of the pipeline
   will work fine, but every CD2 fetch will hang or fail.
2. **Refresh AWS credentials** (they expire roughly every hour):

   ```bash
   saml2aws login --profile <your-aws-profile>
   ```

## Turn the Excel sheet into a course-ids file

1. In Excel, keep just the column with the Canvas course IDs. Header
   row should be `course_id` (lowercase, exactly).
2. **File → Save As → CSV (Comma delimited)**, save as
   `course_ids.csv` in the repo root.

The file should look like:

```
course_id
123456
234567
345678
```

Bare one-per-line files (no header) and `#` comments are also accepted.
Duplicates are ignored with a warning.

## Run the migration

```bash
uv run canvas-exporter pipeline \
  --course-ids-file course_ids.csv \
  --brand ubc \
  --workers 30 \
  --audit-log audit.log
```

`--workers 30` runs thirty courses in parallel; this is safe against
Canvas, and `--workers 50` is also fine if you want to push it. The
run prints progress as each course finishes.

`--brand ubc` selects the UBC visual identity for the HTML site
output. Drop it (or pass `--brand generic`) for the neutral default.

You can interrupt with **Ctrl-C**: in-flight courses finish, then the
run stops cleanly. A second Ctrl-C kills it immediately.

## What you get

Output lands in `exports/`, one folder per course:

```
exports/
  123456/
    123456.mbz          # Moodle backup
    123456-html.zip     # static HTML site
    123456.xml.zip      # WordPress WXR
    123456-files.zip    # Canvas file blobs
  234567/
    ...
  _staging/             # intermediate artefacts (kept by default)
```

Each course's folder is what you hand to the receiving LMS team. The
`.mbz` is self-contained (file blobs *and* New Quizzes content are
embedded), so it's the primary artefact for a Moodle import.

A summary table prints at the end with one row per course and a
status: `OK`, `SKIP_EXISTS`, `PARTIAL`, `FAILED`, or `NOT_FOUND`.

### How New Quizzes are handled

Canvas's IMSCC export doesn't carry New Quiz (Quiz LTI / Quizzes.Next)
question content — it can only emit a launch shell. The pipeline
handles this in two automatic, default-on layers:

1. **The IMSCC build** can hang in `waiting_for_external_tool` when
   Canvas tries to bake in New Quizzes. After
   `--canvas-lti-wait-timeout` seconds (default `30`), the pipeline
   gives up and **retries the IMSCC once with New Quizzes excluded**
   so the rest of the course (pages, files, modules, classic quizzes,
   discussions, etc.) still makes it through.
2. **A separate REST fetch** against Canvas's `/api/quiz/v1/` API
   pulls the actual New Quiz questions and writes them to a sidecar
   file in `_staging/` (`<course_id>-new-quizzes.json.gz`). The CD2
   phase reads that sidecar and folds the questions into the `.mbz`
   as real `mod_quiz` activities.

The two layers are independent: even when the IMSCC retry has to drop
New Quizzes, the REST fetch usually still succeeds, and the `.mbz`
ends up complete. The sidecar is intermediate — only the `.mbz`
matters for the hand-off.

**PARTIAL** is not a failure. It means one of the two New Quizzes
layers didn't fully succeed:

- IMSCC was retried without New Quizzes (LTI wait timeout) — the
  REST fetch likely backfilled them, so the `.mbz` is probably fine.
  Spot-check the receiving Moodle import.
- The REST fetch failed (rate limits, permissions). The `.mbz` will
  not contain New Quiz content. Re-run the command — it usually
  clears.

When in doubt, flag PARTIAL courses to the receiving team so they
know to verify quizzes specifically.

## If something fails

**Re-run the exact same command.** Courses that already finished are
skipped; only the failed ones retry. Many transient failures
(network, Canvas timeouts) clear on a second pass.

If a course still fails after a re-run, send these to engineering:

- `exports/FAILED/<course_id>/diagnostic.json`
- `audit.log` (the file from `--audit-log`)
- The course ID and the date you ran it

## Reference

For every available flag, run:

```bash
uv run canvas-exporter pipeline --help
```

Architecture notes are in [README.md](../../README.md).
