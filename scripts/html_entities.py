"""Identify escaped HTML left in extracted plain text."""

from html.entities import html5
import re


FILTERED_HTML_ENTITY = "filtered_html_entity"
ENTITY = re.compile(r"&(#[0-9]+;|#[xX][0-9a-fA-F]+;|[A-Za-z][A-Za-z0-9]+;)")


def has_html_entity(text):
    return any(match[1].startswith("#") or match[1] in html5 for match in ENTITY.finditer(text))
