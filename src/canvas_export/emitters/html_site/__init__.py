"""Emit a course as a navigable static HTML ZIP.

Output structure:
  style.css                — site stylesheet (theme-driven)
  index.html               — module TOC with links to all content
  syllabus.html            — course syllabus (if present)
  pages/{slug}.html        — wiki pages
  assignments/{slug}.html  — assignments
  discussions/{slug}.html  — discussions and announcements
  quizzes/{slug}.html      — quizzes with questions rendered as HTML
"""

from canvas_export.emitters.html_site._entry import build_html_site
from canvas_export.emitters.html_site._theme import DEFAULT_THEME, Theme, load_theme

__all__ = ["DEFAULT_THEME", "Theme", "build_html_site", "load_theme"]
