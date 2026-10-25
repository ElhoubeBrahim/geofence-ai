"""Minimal Markdown table extraction for provider documentation pages.

Microsoft Learn (``?accept=text/markdown``) and the AWS user guide (``.md`` pages) publish the same
content as their HTML pages. Tables come back in the shape of ``html.parse_tables`` so the provider
builders can read either format.
"""

import html
import re

HEADING = re.compile(r"^(#{2,4})\s+(.*?)\s*#*\s*$")
SEPARATOR = re.compile(r"^\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")
# A paragraph that is bold from start to end, such as "**[Nova Reel](card.md) — `id`**".
CAPTION = re.compile(r"^\*\*(?!\*)(.+?)\*\*\s*$")
IMAGE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
LINK = re.compile(r"\[([^\]]*)\]\(([^)\s]+)[^)]*\)")
BREAK = re.compile(r"<br\s*/?>", re.I)
ESCAPE = re.compile(r"\\([\\`*_{}\[\]()#+\-.!|<>~])")


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _inline(text: str) -> tuple[str, list[str]]:
    """Plain text and link targets of a Markdown fragment."""
    links = [match.group(2) for match in LINK.finditer(IMAGE.sub("", text))]
    # Support icons are images; their alt text ("supported", "not-supported") carries the value.
    text = IMAGE.sub(lambda match: f" {match.group(1)} ", text)
    text = LINK.sub(lambda match: match.group(1), text)
    text = BREAK.sub("\n", text)
    # Inline code is spaced as html.py spaces <code> elements ("Geo ( bedrock-runtime )"), so the
    # evidence text matches what the HTML pages produced.
    text = re.sub(r"`([^`]*)`", r" \1 ", text)
    text = text.replace("**", "").replace("__", "")
    text = ESCAPE.sub(r"\1", text)
    return _clean(html.unescape(text)), links


def _cells(line: str) -> list[str]:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|") and not line.endswith("\\|"):
        line = line[:-1]
    return [cell.replace("\\|", "|") for cell in re.split(r"(?<!\\)\|", line)]


def parse_tables(markdown: str) -> list[dict]:
    """Collect every pipe table with the bold caption line and h2-h4 headings above it."""
    tables: list[dict] = []
    headings: dict[str, str] = {}
    caption: tuple[str, str | None] = ("", None)
    table: dict | None = None
    for line in markdown.splitlines():
        stripped = line.strip()
        if table is not None and not stripped.startswith("|"):
            tables.append(table)
            table = None
            caption = ("", None)
        if heading := HEADING.match(stripped):
            headings[f"h{len(heading.group(1))}"] = _inline(heading.group(2))[0]
            caption = ("", None)
        elif stripped.startswith("|"):
            if SEPARATOR.match(stripped):
                continue
            if table is None:
                text, href = caption
                table = {"caption": text, "href": href, "rows": [], "headings": dict(headings)}
            row = []
            for cell in _cells(stripped):
                text, links = _inline(cell)
                row.append({"text": text, "links": links})
            if any(cell["text"] for cell in row):
                table["rows"].append(row)
        elif match := CAPTION.match(stripped):
            text, links = _inline(match.group(1))
            caption = (text, links[0] if links else None)
        elif stripped:
            caption = ("", None)
    if table is not None:
        tables.append(table)
    return tables
