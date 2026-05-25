"""Drive build_moodle_backup against an .imscc with a synthetic cd2 bundle.

Lets us produce a real .mbz from an IMSCC alone (no Postgres / DAP needed)
so the file-embedding spike can be smoke-tested end-to-end on a real Moodle
restore. The script:

  1. Opens ``<imscc>``, lists every ``web_resources/*`` blob.
  2. Synthesizes a minimal :class:`CourseBundle`: one Canvas folder per
     directory level, one Attachment per blob, and one module + Attachment-
     typed module_item per blob so the planner emits a mod_resource
     activity for each one.
  3. Calls ``build_moodle_backup(..., imscc_path=...)``, which embeds
     ``files/<ab>/<sha1>`` and wires the activities to ``files.xml``.

Usage::

    uv run python scripts/imscc_to_mbz_smoke.py exports/176160.imscc \
        --out exports/176160-smoke.mbz

The resulting .mbz can be uploaded to a Moodle 4.5 instance via Site
admin → Courses → Restore course to verify file content shows up.
"""

from __future__ import annotations

import argparse
import logging
import sys
import zipfile
from pathlib import Path

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.moodle import build_moodle_backup
from canvas_export.package.moodle_writer import MoodleBackupWriter

log = logging.getLogger("imscc_to_mbz_smoke")

_WEB_RES = "web_resources/"
_ROOT_FOLDER_ID = 1  # synthetic; matches the "course files" root name.


def _stable_id(prefix: str, key: str) -> int:
    """A small positive int derived from ``key``. Avoids 0 (Moodle treats it as null)."""
    import hashlib

    digest = hashlib.md5(f"{prefix}:{key}".encode()).hexdigest()
    return int(digest[:8], 16) or 1


def _list_web_resources(imscc_path: Path) -> list[str]:
    """Sorted list of unique non-directory ``web_resources/*`` arc-paths."""
    paths: set[str] = set()
    with zipfile.ZipFile(imscc_path, "r") as zf:
        for info in zf.infolist():
            if info.is_dir() or not info.filename.startswith(_WEB_RES):
                continue
            rel = info.filename[len(_WEB_RES) :]
            if rel:
                paths.add(rel)
    return sorted(paths)


def _build_folders(rel_paths: list[str]) -> tuple[list[dict], dict[str, int]]:
    """Walk every rel-path's directory chain to materialise Canvas folders.

    Returns the folder dicts and a ``dir_path -> folder_id`` index. The
    empty key ``""`` maps to the root "course files" folder.
    """
    folders: list[dict] = [
        {
            "id": _ROOT_FOLDER_ID,
            "name": "course files",
            "parent_folder_id": None,
            "full_name": "course files",
            "workflow_state": "active",
            "position": 1,
        }
    ]
    dir_to_id: dict[str, int] = {"": _ROOT_FOLDER_ID}

    for rel in rel_paths:
        if "/" not in rel:
            continue
        parent_dir = ""
        for part in rel.split("/")[:-1]:
            current_dir = f"{parent_dir}/{part}" if parent_dir else part
            if current_dir not in dir_to_id:
                full_name = f"course files/{current_dir}"
                fid = _stable_id("folder", full_name)
                dir_to_id[current_dir] = fid
                folders.append(
                    {
                        "id": fid,
                        "name": part,
                        "parent_folder_id": dir_to_id[parent_dir],
                        "full_name": full_name,
                        "workflow_state": "active",
                        "position": 1,
                    }
                )
            parent_dir = current_dir
    return folders, dir_to_id


def _build_attachments_and_items(
    rel_paths: list[str],
    dir_to_id: dict[str, int],
    module_id: int,
) -> tuple[list[dict], list[dict]]:
    attachments: list[dict] = []
    module_items: list[dict] = []
    for position, rel in enumerate(rel_paths, start=1):
        directory, filename = ("", rel) if "/" not in rel else rel.rsplit("/", 1)
        att_id = _stable_id("attachment", rel)
        attachments.append(
            {
                "id": att_id,
                "display_name": filename,
                "filename": filename,
                "folder_id": dir_to_id[directory],
                "file_state": "available",
                "workflow_state": "available",
                "locked": False,
                "hidden": False,
                "created_at": "2026-01-01T00:00:00Z",
                "updated_at": "2026-01-01T00:00:00Z",
                "size": 0,
                "content_type": "application/octet-stream",
            }
        )
        module_items.append(
            {
                "id": _stable_id("module_item", rel),
                "context_module_id": module_id,
                "content_type": "Attachment",
                "content_id": att_id,
                "title": filename,
                "position": position,
                "indent": 0,
                "url": None,
                "new_tab": False,
                "workflow_state": "active",
                "completion_requirement": None,
            }
        )
    return attachments, module_items


def build_synthetic_bundle(imscc_path: Path, course_id: int) -> CourseBundle:
    rel_paths = _list_web_resources(imscc_path)
    if not rel_paths:
        raise SystemExit(f"no web_resources/ entries in {imscc_path}")

    folders, dir_to_id = _build_folders(rel_paths)
    module_id = _stable_id("module", str(course_id))
    attachments, module_items = _build_attachments_and_items(rel_paths, dir_to_id, module_id)

    return CourseBundle(
        course={
            "id": course_id,
            "name": f"IMSCC smoke test {course_id}",
            "course_code": f"SMOKE-{course_id}",
            "syllabus_body": None,
            "workflow_state": "available",
            "start_at": None,
            "conclude_at": None,
        },
        pages=[],
        assignments=[],
        assignment_groups=[],
        quizzes=[],
        quiz_questions=[],
        quiz_groups=[],
        discussions=[],
        modules=[
            {
                "id": module_id,
                "name": "Files",
                "position": 1,
                "unlock_at": None,
                "require_sequential_progress": False,
                "prerequisite_module_ids": "[]",
                "workflow_state": "active",
                "completion_requirements": "[]",
            }
        ],
        module_items=module_items,
        attachments=attachments,
        folders=folders,
        rubrics=[],
        rubric_associations=[],
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("imscc", type=Path, help="path to the .imscc cartridge")
    parser.add_argument("--out", type=Path, help="output .mbz path", default=None)
    parser.add_argument("--course-id", type=int, default=None)
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )

    if not args.imscc.is_file():
        parser.error(f"{args.imscc} is not a file")

    course_id = args.course_id or int(args.imscc.stem) if args.imscc.stem.isdigit() else 999999
    out = args.out or args.imscc.with_suffix(".smoke.mbz")

    bundle = build_synthetic_bundle(args.imscc, course_id)
    log.info(
        "synthesized bundle: %d folders, %d attachments, %d module items",
        len(bundle.folders),
        len(bundle.attachments),
        len(bundle.module_items),
    )

    with MoodleBackupWriter(out) as w:
        build_moodle_backup(w, bundle, filename=out.name, imscc_path=args.imscc)
    log.info("wrote %s (%d bytes)", out, out.stat().st_size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
