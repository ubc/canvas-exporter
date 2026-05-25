"""Moodle backup target-version profiles.

A `MoodleProfile` carries every version string baked into the backup XML —
core moodle_version/release, backup_version/release, and per-plugin module
and qtype versions. Emitters and templates pull these from the active
profile rather than hardcoding.

Constants here come from the Moodle source tree at tag MOODLE_405_STABLE:
- Core: backup/backup.class.php (`VERSION`, `RELEASE`)
- Per mod: mod/<name>/version.php (`$plugin->version`)
- Per qtype: question/type/<qtype>/version.php (`$plugin->version`)

For the 4.5 release every standard mod/qtype shipped at the same build
date (2024100700), so the profile uses a single constant for all of them.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

# Moodle 4.5 ("Build: 20241007") version constants from MOODLE_405_STABLE.
_MOODLE_45_BUILD = "2024100700"
_MOODLE_45_RELEASE = "4.5+ (Build: 20241007)"


@dataclass(frozen=True)
class MoodleProfile:
    version: str
    moodle_version: str
    moodle_release: str
    backup_version: str
    backup_release: str
    mod_versions: Mapping[str, str]
    qtype_versions: Mapping[str, str]


_MOODLE_4_5 = MoodleProfile(
    version="4.5",
    moodle_version=_MOODLE_45_BUILD,
    moodle_release=_MOODLE_45_RELEASE,
    backup_version=_MOODLE_45_BUILD,
    backup_release="4.5",
    mod_versions={
        "page": _MOODLE_45_BUILD,
        "assign": _MOODLE_45_BUILD,
        "forum": _MOODLE_45_BUILD,
        "url": _MOODLE_45_BUILD,
        "resource": _MOODLE_45_BUILD,
        "folder": _MOODLE_45_BUILD,
        "quiz": _MOODLE_45_BUILD,
        "label": _MOODLE_45_BUILD,
    },
    qtype_versions={
        "multichoice": _MOODLE_45_BUILD,
        "truefalse": _MOODLE_45_BUILD,
        "shortanswer": _MOODLE_45_BUILD,
        "essay": _MOODLE_45_BUILD,
        "numerical": _MOODLE_45_BUILD,
        "match": _MOODLE_45_BUILD,
        "description": _MOODLE_45_BUILD,
    },
)


PROFILES: dict[str, MoodleProfile] = {_MOODLE_4_5.version: _MOODLE_4_5}
DEFAULT_VERSION = "4.5"
SUPPORTED_VERSIONS: tuple[str, ...] = tuple(PROFILES)


def get_profile(version: str) -> MoodleProfile:
    try:
        return PROFILES[version]
    except KeyError:
        raise ValueError(
            f"unsupported Moodle version: {version!r}; supported: {sorted(PROFILES)}"
        ) from None
