"""Mirror the Canvas REST API resource pages into ``docs/canvas_rest_api/``.

Each resource on
<https://developerdocs.instructure.com/services/canvas/resources> is served
as raw markdown when fetched with the ``.md`` suffix. We download them all
in parallel, strip two pieces of boilerplate (the GitBook welcome hint and
the trailing "Agent Instructions" footer), and write one markdown file per
resource using the upstream slug as the filename.

Usage:
    uv run python scripts/fetch_canvas_rest_api_docs.py

Idempotent: existing files are overwritten with the latest fetch.
"""

from __future__ import annotations

import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

BASE = "https://developerdocs.instructure.com/services/canvas/resources"
OUT_DIR = Path(__file__).resolve().parent.parent / "docs" / "canvas_rest_api"

# Resource slug list mirrors the upstream resources index. Keep in alpha
# order; one entry per page. Slugs match the upstream URL exactly so a
# reader can paste `<slug>` into the URL bar.
SLUGS: list[str] = [
    "access_tokens",
    "accessibility_course_scans",
    "accessibility_course_statistics",
    "account_calendars",
    "account_domain_lookups",
    "account_notifications",
    "account_reports",
    "accounts",
    "accounts_-lti",
    "admins",
    "ai_conversations",
    "ai_experiences",
    "analytics",
    "announcement_external_feeds",
    "announcements",
    "api_token_scopes",
    "appointment_groups",
    "assessment_question_banks",
    "asset_processor",
    "assignment_extensions",
    "assignment_groups",
    "assignments",
    "authentication_providers",
    "authentications_log",
    "blackout_dates",
    "block_editor_template",
    "blueprint_courses",
    "bookmarks",
    "brand_configs",
    "calendar_events",
    "canvas_career_experiences",
    "collaborations",
    "comm_messages",
    "communication_channels",
    "conferences",
    "content_exports",
    "content_migrations",
    "content_security_policy_settings",
    "content_shares",
    "conversations",
    "course_audit_log",
    "course_pace",
    "course_quiz_extensions",
    "course_reports",
    "courses",
    "custom_gradebook_columns",
    "developer_key_account_bindings",
    "developer_keys",
    "discovery_pages",
    "discussion_topics",
    "enrollment_terms",
    "enrollments",
    "e_portfolios",
    "e_pub_exports",
    "error_reports",
    "external_tools",
    "favorites",
    "feature_flags",
    "files",
    "grade_change_log",
    "gradebook_history",
    "grading_period_sets",
    "grading_periods",
    "grading_standards",
    "group_categories",
    "groups",
    "history",
    "inst_access_tokens",
    "jw_ts",
    "late_policy",
    "learning_object_dates",
    "line_items",
    "live_assessments",
    "logins",
    "lti_context_controls",
    "lti_launch_definitions",
    "lti_registrations",
    "lti_resource_links",
    "media_objects",
    "moderated_grading",
    "modules",
    "names_and_role",
    "new_quiz_items",
    "new_quizzes",
    "new_quizzes_accommodations",
    "new_quizzes_reports",
    "notice_handlers",
    "notification_preferences",
    "originality_reports",
    "outcome_groups",
    "outcome_imports",
    "outcome_results",
    "outcomes",
    "pages",
    "peer_reviews",
    "planner",
    "poll_sessions",
    "poll_choices",
    "polls",
    "poll_submissions",
    "proficiency_ratings",
    "progress",
    "public_jwk",
    "quiz_assignment_overrides",
    "quiz_extensions",
    "quiz_ip_filters",
    "quiz_question_groups",
    "quiz_questions",
    "quiz_reports",
    "quiz_statistics",
    "quiz_submission_events",
    "quiz_submission_files",
    "quiz_submission_questions",
    "quiz_submission_user_list",
    "quiz_submissions",
    "quizzes",
    "result",
    "roles",
    "rubrics",
    "sandboxes",
    "score",
    "search",
    "sections",
    "services",
    "shared_brand_configs",
    "sis_import_errors",
    "sis_imports",
    "sis_integration",
    "smart_search",
    "submission_comments",
    "submissions",
    "tabs",
    "temporary_enrollment_pairings",
    "user_observees",
    "users",
    "what_if_grades",
]

# Strip the GitBook welcome hint that appears at the top of every page.
HINT_RE = re.compile(
    r"\n?\{% hint style=\"warning\" %\}.*?\{% endhint %\}\n?",
    re.DOTALL,
)

# The page footer adds an "Agent Instructions" block describing the
# `?ask=` query param. Useful in the live site, noise in a vendored copy.
AGENT_FOOTER_RE = re.compile(
    r"\n+---\n+# Agent Instructions:.*\Z",
    re.DOTALL,
)


def clean(body: str) -> str:
    body = HINT_RE.sub("\n", body, count=1)
    body = AGENT_FOOTER_RE.sub("\n", body)
    return body.rstrip() + "\n"


def fetch_one(slug: str) -> tuple[str, str | None, str | None]:
    url = f"{BASE}/{slug}.md"
    try:
        r = requests.get(url, timeout=30)
        r.raise_for_status()
        return slug, clean(r.text), None
    except Exception as e:
        return slug, None, f"{type(e).__name__}: {e}"


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    failures: list[tuple[str, str]] = []
    with ThreadPoolExecutor(max_workers=16) as pool:
        futures = [pool.submit(fetch_one, s) for s in SLUGS]
        for i, fut in enumerate(as_completed(futures), 1):
            slug, body, err = fut.result()
            if err is not None or body is None:
                failures.append((slug, err or "empty body"))
                print(f"[{i}/{len(SLUGS)}] FAIL {slug}: {err}", file=sys.stderr)
                continue
            (OUT_DIR / f"{slug}.md").write_text(body, encoding="utf-8")
            print(f"[{i}/{len(SLUGS)}] ok   {slug}")
    if failures:
        print(f"\n{len(failures)} failures:", file=sys.stderr)
        for slug, err in failures:
            print(f"  {slug}: {err}", file=sys.stderr)
        return 1
    print(f"\nWrote {len(SLUGS)} files to {OUT_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
