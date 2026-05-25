"""Page chrome: HTML envelope and generic meta-box renderer.

The stylesheet and the wordmark/footer text fields are supplied by a
:class:`canvas_export.emitters.html_site._theme.Theme`, resolved once per
build from the ``--brand`` flag.
"""

from __future__ import annotations

from html import escape

from canvas_export.emitters.html_site._theme import Theme


def page_html(
    title: str,
    body: str,
    css_path: str,
    *,
    theme: Theme,
    show_breadcrumb: bool = True,
    kind: str | None = None,
    state: str | None = None,
    meta_line: str | None = None,
) -> str:
    """Wrap *body* in a full themed HTML page.

    *title* must already be HTML-escaped.
    *css_path* is relative to the page's location in the ZIP
    (``"style.css"`` for root pages, ``"../style.css"`` for subdirectories).
    *theme* supplies the wordmark line above the title (omitted when empty)
    and the footer text.
    *kind* / *state* are optional: when given, render a type badge + state
    pill under the title (state pill is omitted when the state is the default
    "published" so normal content stays visually quiet).
    *meta_line* is an optional plain-text line (e.g. ``"Posted Mar 3, 2026"``)
    rendered under the badges. It is HTML-escaped here.
    """
    if show_breadcrumb:
        index_href = "../index.html" if css_path.startswith("../") else "index.html"
        breadcrumb = f'\n<p class="breadcrumb"><a href="{index_href}">← Course Contents</a></p>'
    else:
        breadcrumb = ""
    badges = ""
    if kind:
        from canvas_export.emitters.html_site._badges import badges_html

        badges = f'\n<p class="header-badges">{badges_html(kind, state or "published")}</p>'
    meta = f'\n<p class="page-meta">{escape(meta_line)}</p>' if meta_line else ""
    wordmark_html = (
        f'<p class="wordmark">{escape(theme.wordmark)}</p>\n' if theme.wordmark else ""
    )
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '<meta charset="utf-8"/>\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1"/>\n'
        f"<title>{title}</title>\n"
        f'<link rel="stylesheet" href="{css_path}"/>\n'
        "</head>\n"
        "<body>\n"
        '<header class="site-header">\n'
        f"{wordmark_html}"
        f'<h1 class="site-title">{title}</h1>{badges}{meta}{breadcrumb}\n'
        "</header>\n"
        '<main class="site-content">\n'
        f"{body}\n"
        "</main>\n"
        '<footer class="site-footer">'
        f"{escape(theme.footer)}"
        "</footer>\n"
        "</body>\n"
        "</html>\n"
    )


def meta_box(rows: list[tuple[str, str]]) -> str:
    """Render labelled metadata as a styled panel; empty rows are dropped."""
    items = [f"<strong>{escape(label)}:</strong> {escape(value)}" for label, value in rows if value]
    if not items:
        return ""
    return f'<div class="meta-box"><p>{"<br/>".join(items)}</p></div>'
