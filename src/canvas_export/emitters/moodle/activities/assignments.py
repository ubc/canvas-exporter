"""mod_assign emitter — Canvas Assignment → Moodle assign activity.

Submission-type mapping from Canvas → Moodle plugin_configs:
- ``online_text_entry`` → onlinetext (assignsubmission) enabled
- ``online_upload`` → file (assignsubmission) enabled
- everything else → no extra plugin enabled (intro shows the text only)

Always enables comments (assignfeedback) so graders can leave inline notes.
"""

from __future__ import annotations

import logging

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.moodle._ids import MoodleIdAllocator
from canvas_export.emitters.moodle._plan import ActivityRef, LinkTargets
from canvas_export.emitters.moodle._render import render
from canvas_export.emitters.moodle.activities._common import write_activity_sidecars
from canvas_export.emitters.moodle.files import (
    FileRef,
    ImsccFileIndex,
    rewrite_pluginfile_html,
)
from canvas_export.emitters.moodle.gradebook import GRADING_NUMERIC, AssignGradeMeta
from canvas_export.emitters.moodle.grading import emit_assign_grading
from canvas_export.model.course import _parse_submission_types
from canvas_export.moodle_version import MoodleProfile
from canvas_export.package.moodle_writer import MoodleBackupWriter

log = logging.getLogger(__name__)


def emit_assign(
    writer: MoodleBackupWriter,
    bundle: CourseBundle,
    act: ActivityRef,
    profile: MoodleProfile,
    *,
    rubric_by_assignment: dict[str, dict],
    ids: MoodleIdAllocator,
    grade_item: AssignGradeMeta,
    index: ImsccFileIndex | None = None,
    link_targets: LinkTargets | None = None,
) -> list[FileRef]:
    raw = next((a for a in bundle.assignments if str(a["id"]) == act.canvas_id), None) or {}
    submission_types = _parse_submission_types(raw.get("submission_types"))

    plugin_configs: list[dict[str, str]] = []
    plugin_configs.append(
        {
            "plugin": "onlinetext",
            "subtype": "assignsubmission",
            "name": "enabled",
            "value": "1" if "online_text_entry" in submission_types else "0",
        }
    )
    plugin_configs.append(
        {
            "plugin": "file",
            "subtype": "assignsubmission",
            "name": "enabled",
            "value": "1" if "online_upload" in submission_types else "0",
        }
    )
    plugin_configs.append(
        {
            "plugin": "file",
            "subtype": "assignsubmission",
            "name": "maxfilesubmissions",
            "value": "20",
        }
    )
    plugin_configs.append(
        {
            "plugin": "file",
            "subtype": "assignsubmission",
            "name": "maxsubmissionsizebytes",
            "value": "0",
        }
    )
    allowed_ext = _normalise_extensions(raw.get("allowed_extensions"))
    if allowed_ext:
        plugin_configs.append(
            {
                "plugin": "file",
                "subtype": "assignsubmission",
                "name": "filetypeslist",
                "value": ",".join(f".{e}" for e in allowed_ext),
            }
        )
    plugin_configs.append(
        {"plugin": "comments", "subtype": "assignsubmission", "name": "enabled", "value": "0"}
    )
    plugin_configs.append(
        {"plugin": "comments", "subtype": "assignfeedback", "name": "enabled", "value": "1"}
    )
    plugin_configs.append(
        {"plugin": "file", "subtype": "assignfeedback", "name": "enabled", "value": "1"}
    )

    if raw.get("peer_reviews"):
        log.warning(
            "assignment %s has peer_reviews=true; mod_assign has no native peer-review "
            "support — dropping that setting",
            act.canvas_id,
        )

    # m_assign.grade is bigint (positive=max points, negative=-scaleid, 0=ungraded);
    # the matching gradetype/scaleid lives in this activity's grades.xml sidecar
    # (Moodle rejects mod-type grade_items in the top-level gradebook.xml).
    grading_type = (raw.get("grading_type") or "points").strip() or "points"
    raw_points = raw.get("points_possible")
    points = grade_item.assign_grade
    if grading_type == "pass_fail":
        log.info(
            "assignment %s grading_type=pass_fail emitted as Moodle scale (gradetype=2)",
            act.canvas_id,
        )
    elif grading_type == "not_graded":
        log.info(
            "assignment %s grading_type=not_graded emitted as Moodle text (gradetype=3)",
            act.canvas_id,
        )
    elif grading_type == "percent":
        # Mapped numerically but the gradebook grade_item carries
        # display=2 (PERCENTAGE) so it still renders as ``XX%`` in Moodle's
        # gradebook regardless of grademax. See gradebook._display_for().
        log.info(
            "assignment %s grading_type=percent mapped to numeric with "
            "display=percentage (preserves the percent semantic)",
            act.canvas_id,
        )
    elif grading_type in GRADING_NUMERIC and grading_type != "points":
        log.warning(
            "assignment %s grading_type=%s mapped to numeric grading; non-points "
            "grading is not preserved in v1",
            act.canvas_id,
            grading_type,
        )
    elif grading_type == "points" and raw_points is not None:
        try:
            if float(raw_points) != points:
                log.warning(
                    "assignment %s points_possible=%s rounded to %d for Moodle assign.grade (bigint)",
                    act.canvas_id,
                    raw_points,
                    points,
                )
        except TypeError, ValueError:
            pass

    # Canvas allowed_attempts: -1 unlimited, 1 single, >1 limited.
    # Moodle reopen method: "manual" when multiple attempts are allowed so
    # graders can hand back work; "none" for the default single-attempt case.
    max_attempts = int(raw.get("allowed_attempts") or -1)
    reopen = "manual" if max_attempts == -1 or max_attempts > 1 else "none"

    description = raw.get("description") or ""
    file_refs: list[FileRef] = []
    if index is not None and description:
        description, file_refs = rewrite_pluginfile_html(
            writer,
            description,
            contextid=act.contextid,
            component="mod_assign",
            filearea="intro",
            itemid=0,
            index=index,
            bundle=bundle,
            ids=ids,
            log_label=act.directory,
            link_targets=link_targets,
        )

    writer.write_text(
        f"{act.directory}/assign.xml",
        render(
            "activities/assign.xml.j2",
            act=act,
            description=description,
            due_at=raw.get("due_at"),
            unlock_at=raw.get("unlock_at"),
            lock_at=raw.get("lock_at"),
            grading_due_at=raw.get("peer_reviews_due_at"),
            points_possible=points,
            anonymous_grading=bool(raw.get("anonymous_grading")),
            max_attempts=max_attempts,
            attempt_reopen_method=reopen,
            timemodified=raw.get("updated_at"),
            plugin_configs=plugin_configs,
        ),
    )
    write_activity_sidecars(
        writer,
        act,
        profile,
        grade_item=grade_item,
        file_ids=[ref.file_id for ref in file_refs] or None,
    )
    emit_assign_grading(writer, act, rubric_by_assignment.get(str(act.canvas_id)), ids)
    return file_refs


def _normalise_extensions(value) -> list[str]:
    """Canvas allowed_extensions arrives in several shapes:

    - ``["pdf", ".docx"]`` (list)
    - ``"pdf,docx"`` (comma-separated string)
    - ``"---\\n- ipynb\\n"`` (Rails YAML.dump of an array — CD2 stores
      this column with the raw Rails serialization in some Canvas versions)

    Normalise to a list of bare extensions (no dots, lowercased).
    """
    if value is None or value == "":
        return []
    if isinstance(value, list):
        items = value
    elif isinstance(value, str):
        s = value.strip()
        if s.startswith("---"):
            # Rails YAML array: each non-`---` line is `- item`.
            items = [line[2:].strip() for line in s.splitlines() if line.startswith("- ")]
        elif s.startswith("["):
            import json

            try:
                items = json.loads(s)
            except ValueError:
                items = list(s.split(","))
        else:
            items = s.split(",")
    else:
        return []
    out = []
    for item in items:
        ext = str(item).strip().lower().lstrip(".")
        if ext:
            out.append(ext)
    return out
