"""End-to-end test for the .mbz Moodle backup writer.

Asserts the full backup builds cleanly from the fixture bundle, the
gzipped tar is well-formed, every required top-level file is present,
every emitted activity dir has its required sidecars, the manifest
lists every emitted activity/section, and two builds produce
byte-identical output.
"""

from __future__ import annotations

import tarfile

from lxml import etree

from canvas_export.emitters.moodle import build_moodle_backup
from canvas_export.package.moodle_writer import MoodleBackupWriter

_TOP_LEVEL = {
    "moodle_backup.xml",
    "course/course.xml",
    "course/inforef.xml",
    "course/enrolments.xml",
    "course/roles.xml",
    "course/filters.xml",
    "course/calendar.xml",
    "course/comments.xml",
    "files.xml",
    "questions.xml",
    "gradebook.xml",
    "outcomes.xml",
    "scales.xml",
    "roles.xml",
    "groups.xml",
    "users.xml",
    "completion.xml",
}

_ACTIVITY_SIDECARS = (
    "module.xml",
    "inforef.xml",
    "grades.xml",
    "roles.xml",
    "filters.xml",
    "calendar.xml",
    "comments.xml",
    "completion.xml",
)


def _open_mbz(path) -> tuple[list[str], dict[str, bytes]]:
    """Return (sorted names, name->contents) from an .mbz."""
    with tarfile.open(path, "r:gz") as tf:
        names = tf.getnames()
        contents = {n: tf.extractfile(n).read() for n in names if tf.getmember(n).isfile()}
    return sorted(names), contents


def test_builds_valid_mbz(tmp_path, fixture_bundle):
    target = tmp_path / "101.mbz"
    with MoodleBackupWriter(target) as w:
        build_moodle_backup(w, fixture_bundle)

    assert target.exists() and target.stat().st_size > 0

    names, contents = _open_mbz(target)
    nameset = set(names)

    missing_top = _TOP_LEVEL - nameset
    assert not missing_top, f"missing top-level files: {missing_top}"

    activity_dirs = {n.split("/", 2)[1] for n in names if n.startswith("activities/")}
    assert activity_dirs, "expected at least one activities/<modname>_<cmid>/ dir"

    for d in activity_dirs:
        modname = d.split("_")[0]
        assert f"activities/{d}/{modname}.xml" in nameset, f"missing {modname}.xml for {d}"
        for side in _ACTIVITY_SIDECARS:
            assert f"activities/{d}/{side}" in nameset, f"missing {side} for {d}"
        if modname == "assign":
            assert f"activities/{d}/grading.xml" in nameset, f"missing grading.xml for {d}"

    backup_root = etree.fromstring(contents["moodle_backup.xml"])
    listed = {a.findtext("directory") for a in backup_root.findall(".//activities/activity")}
    assert {f"activities/{d}" for d in activity_dirs} == listed, (
        "moodle_backup.xml <activities> must list every emitted activity dir"
    )

    sections_listed = {s.findtext("directory") for s in backup_root.findall(".//sections/section")}
    section_dirs = {n.split("/", 2)[1] for n in names if n.startswith("sections/")}
    assert {f"sections/{d}" for d in section_dirs} == sections_listed


def test_mbz_byte_stable_across_runs(tmp_path, fixture_bundle):
    a = tmp_path / "a.mbz"
    b = tmp_path / "b.mbz"
    for t in (a, b):
        with MoodleBackupWriter(t) as w:
            build_moodle_backup(w, fixture_bundle, filename="101.mbz")
    assert a.read_bytes() == b.read_bytes()


def test_mbz_first_entry_is_manifest(tmp_path, fixture_bundle):
    target = tmp_path / "101.mbz"
    with MoodleBackupWriter(target) as w:
        build_moodle_backup(w, fixture_bundle)
    with tarfile.open(target, "r:gz") as tf:
        first = tf.next()
        assert first is not None
        assert first.name == "moodle_backup.xml"


def test_mbz_gzip_header_has_zero_mtime(tmp_path, fixture_bundle):
    """The gzip header's mtime must be 0 (deterministic)."""
    target = tmp_path / "101.mbz"
    with MoodleBackupWriter(target) as w:
        build_moodle_backup(w, fixture_bundle)
    with open(target, "rb") as f:
        # Gzip header is 10 bytes: magic(2) cm(1) flg(1) mtime(4) xfl(1) os(1)
        header = f.read(10)
    assert header[0:2] == b"\x1f\x8b"
    mtime = int.from_bytes(header[4:8], "little")
    assert mtime == 0, f"gzip mtime header must be 0 for byte stability, got {mtime}"


def test_activity_xml_well_formed(tmp_path, fixture_bundle):
    target = tmp_path / "101.mbz"
    with MoodleBackupWriter(target) as w:
        build_moodle_backup(w, fixture_bundle)
    _, contents = _open_mbz(target)
    for name, body in contents.items():
        if name.endswith(".xml"):
            try:
                etree.fromstring(body)
            except etree.XMLSyntaxError as exc:
                raise AssertionError(f"malformed XML at {name}: {exc}") from exc
