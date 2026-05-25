# Canvas REST API — resource reference

One markdown file per resource in the [Canvas REST API](https://developerdocs.instructure.com/services/canvas/resources). Vendored locally so a task can load just the resource it needs instead of fetching the multi-MB live page.

The Canvas REST API is what `canvas-exporter pipeline`'s Phase 1 drives (via the `canvas_api/` package). The CD2 / DAP schema (read-only Postgres replica) is documented separately under [`docs/canvas_data_api/`](../canvas_data_api/) — that's the *data warehouse* view of the same Canvas. This folder is the *live HTTP API* view: endpoints you can call, params you can send, JSON shapes you get back.

## Folder contents

- `README.md` — this file.
- `<resource>.md` — one schema/endpoint reference per resource (136 total). Filename mirrors the upstream URL slug (e.g. `content_exports.md` → <https://developerdocs.instructure.com/services/canvas/resources/content_exports>).

## Per-resource file format

Each `<resource>.md` contains, in order:

1. `# <Resource>` title.
2. A `## <Resource> API` section with a one-paragraph description.
3. **Object shape:** a JS code block annotated with `// comments` showing every field on the canonical object the API returns (e.g. `ContentExport`, `Course`, `Assignment`).
4. **One section per endpoint**, with:
   - **`HTTP_METHOD /api/v1/...`** — the route. Some endpoints list multiple parallel routes (course-scoped, group-scoped, user-scoped) — they all do the same thing scoped to a different parent.
   - **Scope:** `url:METHOD|/path` — the OAuth 2 token scope that authorises this endpoint.
   - A link to the controller method on GitHub (`canvas-lms/blob/master/...`).
   - **Request Parameters** table — name, type, description. Required params are flagged `Required`.
   - The return shape (a link back to the object section, often `[Resource]` or `[Resource]+`).

## Conventions across the API

- **Base URL** is `https://<canvas_host>/api/v1/...`. `<canvas_host>` is your tenant (e.g. `canvas.example.com`); pass it via `--canvas-base-url` / `CANVAS_API_URL` (or the legacy `CANVAS_BASE_URL`) for our CLI.
- **Auth:** Bearer token in `Authorization: Bearer <token>`. Tokens are minted at `Account → Settings → New Access Token` and inherit the issuing user's permissions. Use `CANVAS_API_TOKEN`; never commit one.
- **Pagination:** list endpoints page at 10 by default and cap at 100 (`?per_page=100`). The next page is in the `Link` header (`rel="next"`), not in the body — follow it until absent. The `canvasapi` Python lib handles this for you.
- **`include[]`:** many `GET` endpoints accept repeated `include[]=` params to inline related data (e.g. `include[]=submission`, `include[]=overrides`). Cheaper than a second round-trip; check the per-endpoint table for accepted values.
- **SIS ids:** any URL segment that takes a Canvas numeric id will also accept `sis_<kind>_id:<value>` — e.g. `/api/v1/courses/sis_course_id:ABC-101` instead of `/api/v1/courses/12345`. Useful when integrating with SIS-side identifiers.
- **Masquerading:** an admin token can act on behalf of another user with `?as_user_id=<id>`. Audited server-side. We don't use this; just be aware it exists when reading docs.
- **Long-running jobs** (content exports, content migrations, sis imports, course copies, etc.) return a `progress_url` pointing at the [Progress](progress.md) resource. Poll `GET /api/v1/progress/:id` until `workflow_state` is `completed` or `failed`. Our CLI's poll loop in `src/canvas_export/canvas_api/content_export.py` follows this shape.
- **Soft-delete:** like the DAP namespace, most resources have a `workflow_state` field with a `deleted` value. Endpoints generally hide deleted rows by default; some accept `?include[]=deleted` or `?state[]=deleted` to surface them.
- **Rate limiting:** Canvas applies a per-user throttle bucket (cost varies by endpoint). Hitting it returns `403` with a body mentioning rate limiting and an `X-Rate-Limit-Remaining` header. Back off and retry.

## Source

Generated from the upstream Canvas REST API resource pages as of 2026-05-10:

- Resource index: <https://developerdocs.instructure.com/services/canvas/resources>
- Each resource is served as raw markdown at `<index_url>/<slug>.md`.

To refresh, re-run the fetch script (parallel HTTP, ~10 s end-to-end):

```bash
python scripts/fetch_canvas_rest_api_docs.py
```

The script strips the GitBook welcome hint at the top and the trailing "Agent Instructions" footer, then writes one file per slug in `SLUGS`. If Canvas adds or removes resources, edit `SLUGS` to match the current resource index before re-running.
