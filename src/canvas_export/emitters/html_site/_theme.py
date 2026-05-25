"""HTML site theming: stylesheet + a couple of text fields, loaded per build.

A theme bundles the CSS, the wordmark line above the course title (omitted
when empty), and the footer string. Themes ship under ``themes/<name>/`` as a
``theme.toml`` (text fields) plus ``style.css`` (raw stylesheet). The CLI
resolves ``--brand <name|path>`` to a :class:`Theme` once per run and threads
it through to every ``page_html`` call.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path

DEFAULT_THEME = "generic"
_BUILTIN_NAMES = ("generic", "ubc")


@dataclass(frozen=True)
class Theme:
    name: str
    wordmark: str
    footer: str
    css: str


def load_theme(name_or_path: str | Path) -> Theme:
    """Resolve a built-in theme name or a path to a custom ``theme.toml``.

    Built-in names live under ``themes/<name>/{theme.toml,style.css}``.
    A path argument must point at a TOML file; ``style.css`` is read from
    its sibling (or from ``css`` set inline in the TOML).
    """
    if isinstance(name_or_path, str) and name_or_path in _BUILTIN_NAMES:
        return _load_builtin(name_or_path)
    p = Path(name_or_path)
    if p.is_file() and p.suffix.lower() == ".toml":
        return _load_from_path(p)
    raise ValueError(
        f"unknown theme {name_or_path!r}: expected one of {_BUILTIN_NAMES} "
        f"or a path to a theme.toml file"
    )


def _load_builtin(name: str) -> Theme:
    base = files("canvas_export.emitters.html_site.themes").joinpath(name)
    toml_text = base.joinpath("theme.toml").read_text(encoding="utf-8")
    fields = tomllib.loads(toml_text)
    css = base.joinpath("style.css").read_text(encoding="utf-8")
    return Theme(
        name=name,
        wordmark=str(fields.get("wordmark", "")),
        footer=str(fields.get("footer", "Exported from Canvas")),
        css=css,
    )


def _load_from_path(toml_path: Path) -> Theme:
    fields = tomllib.loads(toml_path.read_text(encoding="utf-8"))
    css_field = fields.get("css")
    if isinstance(css_field, str) and css_field:
        css = css_field
    else:
        css_path = toml_path.parent / "style.css"
        css = css_path.read_text(encoding="utf-8")
    return Theme(
        name=fields.get("name") or toml_path.stem,
        wordmark=str(fields.get("wordmark", "")),
        footer=str(fields.get("footer", "Exported from Canvas")),
        css=css,
    )
