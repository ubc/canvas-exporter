from __future__ import annotations

import pytest

from canvas_export.course_bundle import CourseBundle
from canvas_export.emitters.html_site import (
    DEFAULT_THEME,
    Theme,
    build_html_site,
    load_theme,
)
from canvas_export.package.writer import ZipWriter


def _tiny_bundle() -> CourseBundle:
    return CourseBundle(course={"id": 1, "name": "Test Course"})


def test_load_builtin_generic_has_neutral_fields():
    t = load_theme("generic")
    assert isinstance(t, Theme)
    assert t.name == "generic"
    assert t.wordmark == ""
    assert "UBC" not in t.css
    assert "British Columbia" not in t.footer


def test_load_builtin_ubc_reinstates_branding():
    t = load_theme("ubc")
    assert t.name == "ubc"
    assert t.wordmark == "The University of British Columbia"
    assert "British Columbia" in t.footer
    assert "UBC" in t.css


def test_default_build_is_generic(tmp_path):
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, _tiny_bundle())
        files = w.files()
        index = w._buffer["index.html"]
        css = w._buffer["style.css"]

    assert "style.css" in files
    assert "index.html" in files
    # No wordmark line and no institution mention in the default output.
    assert "wordmark" not in index
    assert "UBC" not in index
    assert "British Columbia" not in index
    assert "UBC" not in css


def test_ubc_theme_reinstates_branding_in_output(tmp_path):
    with ZipWriter(tmp_path / "out.zip") as w:
        build_html_site(w, _tiny_bundle(), theme=load_theme("ubc"))
        index = w._buffer["index.html"]
        css = w._buffer["style.css"]

    assert '<p class="wordmark">The University of British Columbia</p>' in index
    assert "British Columbia" in index  # footer
    assert "UBC" in css


def test_unknown_theme_raises_value_error():
    with pytest.raises(ValueError, match="unknown theme"):
        load_theme("not-a-real-theme")


def test_load_theme_from_path(tmp_path):
    theme_toml = tmp_path / "custom.toml"
    theme_toml.write_text(
        'wordmark = "Acme University"\n'
        'footer = "Exported from Canvas · Acme"\n',
        encoding="utf-8",
    )
    (tmp_path / "style.css").write_text("body { color: red; }\n", encoding="utf-8")

    t = load_theme(theme_toml)
    assert t.wordmark == "Acme University"
    assert t.footer == "Exported from Canvas · Acme"
    assert "color: red" in t.css


def test_default_theme_constant():
    assert DEFAULT_THEME == "generic"
