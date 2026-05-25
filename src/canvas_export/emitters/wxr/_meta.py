"""Per-item metadata blocks rendered above the body in content:encoded."""

from __future__ import annotations

from html import escape

from canvas_export.emitters.wxr._format import (
    fmt_points,
    format_dt,
    split_csv_or_json,
)
from canvas_export.model.rows import AssignmentRow, QuizRow


def meta_block(items: list[tuple[str, str]]) -> str:
    """Render a metadata header as a UL of label-value pairs (values pre-escaped)."""
    if not items:
        return ""
    rows = "\n".join(
        f"<li><strong>{escape(label)}:</strong> {value}</li>" for label, value in items
    )
    return f'<ul class="canvas-meta">\n{rows}\n</ul>'


def assignment_meta(raw: AssignmentRow) -> str:
    items: list[tuple[str, str]] = []
    if (pts := fmt_points(raw.get("points_possible"))) is not None:
        items.append(("Points", escape(pts)))
    if d := format_dt(raw.get("due_at")):
        items.append(("Due", escape(d)))
    if d := format_dt(raw.get("unlock_at")):
        items.append(("Available from", escape(d)))
    if d := format_dt(raw.get("lock_at")):
        items.append(("Available until", escape(d)))
    if subs := split_csv_or_json(raw.get("submission_types")):
        items.append(("Submission types", escape(", ".join(subs))))
    if exts := split_csv_or_json(raw.get("allowed_extensions")):
        items.append(("Allowed file types", escape(", ".join(exts))))
    attempts = raw.get("allowed_attempts")
    if attempts is not None:
        try:
            n = int(attempts)
            if n == -1:
                items.append(("Attempts allowed", "Unlimited"))
            elif n > 1:
                items.append(("Attempts allowed", str(n)))
        except TypeError, ValueError:
            pass
    if raw.get("peer_reviews"):
        items.append(("Peer reviews", "Yes"))
    if raw.get("anonymous_grading"):
        items.append(("Anonymous grading", "Yes"))
    return meta_block(items)


def discussion_meta(raw: dict) -> str:
    items: list[tuple[str, str]] = []
    if d := format_dt(raw.get("delayed_post_at")):
        items.append(("Posts unlock", escape(d)))
    if d := format_dt(raw.get("lock_at")):
        items.append(("Locks", escape(d)))
    dt = (raw.get("discussion_type") or "").lower()
    if dt == "not_threaded":
        items.append(("Style", "Not threaded"))
    if raw.get("require_initial_post"):
        items.append(("Initial post required", "Yes"))
    if raw.get("pinned"):
        items.append(("Pinned", "Yes"))
    return meta_block(items)


def quiz_meta(raw: QuizRow) -> str:
    items: list[tuple[str, str]] = []
    if (pts := fmt_points(raw.get("points_possible"))) is not None:
        items.append(("Points", escape(pts)))
    qtype = (raw.get("quiz_type") or "").lower()
    if qtype and qtype != "assignment":
        items.append(("Quiz type", escape(qtype.replace("_", " ").title())))
    if tl := raw.get("time_limit"):
        items.append(("Time limit", escape(f"{tl} min")))
    attempts = raw.get("allowed_attempts")
    try:
        n_attempts = int(attempts) if attempts is not None else 1
    except TypeError, ValueError:
        n_attempts = 1
    if n_attempts == -1:
        items.append(("Attempts allowed", "Unlimited"))
    elif n_attempts > 1:
        items.append(("Attempts allowed", str(n_attempts)))
    if n_attempts != 1 and (sp := raw.get("scoring_policy")):
        items.append(("Score kept", escape(str(sp).replace("keep_", "").replace("_", " ").title())))
    if d := format_dt(raw.get("due_at")):
        items.append(("Due", escape(d)))
    if d := format_dt(raw.get("unlock_at")):
        items.append(("Available from", escape(d)))
    if d := format_dt(raw.get("lock_at")):
        items.append(("Available until", escape(d)))
    if code := raw.get("access_code"):
        items.append(("Access code", escape(str(code))))
    if raw.get("shuffle_answers"):
        items.append(("Shuffle answers", "Yes"))
    if raw.get("one_question_at_a_time"):
        items.append(("One question at a time", "Yes"))
    if hide := raw.get("hide_results"):
        items.append(("Hide results", escape(str(hide).replace("_", " "))))
    if raw.get("show_correct_answers") is False:
        items.append(("Show correct answers", "No"))
    return meta_block(items)
