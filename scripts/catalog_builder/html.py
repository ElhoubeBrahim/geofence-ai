"""Minimal HTML table extraction for provider documentation pages."""

import re
from html.parser import HTMLParser


def _clean(parts: list[str]) -> str:
    return re.sub(r"\s+", " ", " ".join(parts)).strip()


class _TableParser(HTMLParser):
    """Collect every <table> with its caption, caption link and the h2-h4 headings above it."""

    def __init__(self) -> None:
        super().__init__()
        self.tables: list[dict] = []
        self.table: dict | None = None
        self.row: list[dict] | None = None
        self.cell: dict | None = None
        self.in_caption = False
        self.caption_text: list[str] = []
        self.headings: dict[str, str] = {}
        self.heading: str | None = None
        self.heading_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "table":
            self.table = {"caption": "", "href": None, "rows": [], "headings": dict(self.headings)}
        elif tag in ("h2", "h3", "h4"):
            self.heading = tag
            self.heading_text = []
        elif self.table is not None and tag == "caption":
            self.in_caption = True
        elif self.table is not None and tag == "tr":
            self.row = []
        elif self.row is not None and tag in ("th", "td"):
            self.cell = {"text": [], "links": []}
        if self.cell is not None:
            # Support icons are often images or aria labels rather than text.
            if tag == "br":
                self.cell["text"].append("\n")
            if values.get("aria-label"):
                self.cell["text"].append(values["aria-label"])
            if tag == "img" and values.get("alt"):
                self.cell["text"].append(values["alt"])
            if tag == "a" and values.get("href"):
                self.cell["links"].append(values["href"])
        if self.in_caption and tag == "a" and values.get("href"):
            self.table["href"] = values["href"]

    def handle_data(self, data: str) -> None:
        if self.cell is not None:
            self.cell["text"].append(data)
        if self.in_caption:
            self.caption_text.append(data)
        if self.heading:
            self.heading_text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in ("th", "td") and self.cell is not None:
            self.cell["text"] = _clean(self.cell["text"])
            self.row.append(self.cell)
            self.cell = None
        elif tag == "tr" and self.row is not None:
            if any(cell["text"] for cell in self.row):
                self.table["rows"].append(self.row)
            self.row = None
        elif tag == "caption" and self.in_caption:
            self.table["caption"] = _clean(self.caption_text)
            self.caption_text = []
            self.in_caption = False
        elif tag == "table" and self.table is not None:
            self.tables.append(self.table)
            self.table = None
        elif tag == self.heading:
            self.headings[tag] = _clean(self.heading_text)
            self.heading = None
            self.heading_text = []


def parse_tables(html: str) -> list[dict]:
    parser = _TableParser()
    parser.feed(html)
    return parser.tables


def row_text(row: list[dict]) -> list[str]:
    return [cell["text"] for cell in row]
