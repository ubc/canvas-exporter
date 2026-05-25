"""lxml helpers for WXR namespaces and category elements."""

from __future__ import annotations

import re

from lxml import etree

# WXR 1.2 namespace URIs
WP = "http://wordpress.org/export/1.2/"
CONTENT = "http://purl.org/rss/1.0/modules/content/"
EXCERPT = "http://wordpress.org/export/1.2/excerpt/"
DC = "http://purl.org/dc/elements/1.1/"
WFW = "http://wellformedweb.org/CommentAPI/"

NSMAP: dict[str, str] = {
    "excerpt": EXCERPT,
    "content": CONTENT,
    "wfw": WFW,
    "dc": DC,
    "wp": WP,
}

# XML 1.0 forbids most C0 controls and the surrogate range. Canvas titles and
# HTML bodies occasionally carry stray NULs / control chars, and lxml rejects
# them with "All strings must be XML compatible". Strip the forbidden code
# points at the boundary so a single bad row can't fail a whole course export.
_XML10_INVALID = re.compile(
    r"[^\x09\x0A\x0D\x20-퟿-�\U00010000-\U0010FFFF]"
)


def _xml_safe(text: str) -> str:
    return _XML10_INVALID.sub("", text)


def sub(parent: etree._Element, tag: str, text: str = "") -> etree._Element:
    el = etree.SubElement(parent, tag)
    el.text = _xml_safe(text)
    return el


def cdata(parent: etree._Element, tag: str, text: str) -> etree._Element:
    el = etree.SubElement(parent, tag)
    el.text = etree.CDATA(_xml_safe(text))
    return el


def wp(
    parent: etree._Element, local: str, text: str = "", *, cdata: bool = False
) -> etree._Element:
    tag = f"{{{WP}}}{local}"
    return _cdata(parent, tag, text) if cdata else sub(parent, tag, text)


# Aliased to avoid the cdata-arg / cdata-helper name collision inside wp().
_cdata = cdata


def channel_cat(
    channel: etree._Element,
    term_id: int,
    nicename: str,
    name: str,
    parent: str = "",
) -> None:
    cat = etree.SubElement(channel, f"{{{WP}}}category")
    wp(cat, "term_id", str(term_id))
    wp(cat, "category_nicename", nicename, cdata=True)
    wp(cat, "category_parent", parent, cdata=True)
    wp(cat, "cat_name", name, cdata=True)


def item_cat(item: etree._Element, nicename: str, name: str) -> None:
    el = etree.SubElement(item, "category", domain="category", nicename=nicename)
    el.text = etree.CDATA(name)
