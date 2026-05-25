"""Section emission — one ``sections/section_<id>/`` directory per section.

The ``<sequence>`` element carries the comma-separated list of cmids that
appear in this section, in display order. That sequence is what tells
Moodle which activity sits where in the section.

A section's ``<summary>`` HTML can carry inline file references that resolve
under the section filearea (``component="course"``, ``filearea="section"``,
``itemid=<sectionid>``). When a section has summary file refs, each file's
id must be advertised in that section's ``inforef.xml`` so Moodle pulls the
binary into the restored section.
"""

from __future__ import annotations

from canvas_export.emitters.moodle._plan import BackupPlan
from canvas_export.emitters.moodle._render import render
from canvas_export.emitters.moodle.files import FileRef
from canvas_export.package.moodle_writer import MoodleBackupWriter


def emit_sections(
    writer: MoodleBackupWriter,
    plan: BackupPlan,
    *,
    section_file_refs: dict[int, list[FileRef]] | None = None,
) -> None:
    section_file_refs = section_file_refs or {}
    for section in plan.sections:
        sequence = ",".join(str(c) for c in plan.section_sequence.get(section.sectionid, []))
        base = f"sections/section_{section.sectionid}"
        writer.write_text(
            f"{base}/section.xml",
            render("sections/section.xml.j2", section=section, sequence=sequence),
        )
        file_ids = [r.file_id for r in section_file_refs.get(section.sectionid, [])]
        writer.write_text(
            f"{base}/inforef.xml",
            render("sections/section_inforef.xml.j2", file_ids=file_ids),
        )
