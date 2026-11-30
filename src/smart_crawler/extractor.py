"""Lightweight, zero-dependency HTML-to-Markdown converter for clean LLM input."""

import re
from html.parser import HTMLParser

_IGNORED_TAGS = {"script", "style", "noscript", "svg", "nav", "footer", "aside"}
_BLOCK_TAGS = {"p", "div", "section", "article", "blockquote", "pre", "br", "hr"}
_HEADING_LEVELS = {"h1": "#", "h2": "##", "h3": "###", "h4": "####", "h5": "#####", "h6": "######"}


class _MarkdownHTMLParser(HTMLParser):
    """Converts HTML into clean Markdown while stripping navigation/footer noise."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._ignore_depth = 0
        self._in_list_item = False
        self._in_table_row = False
        self._row_cells: list[str] = []
        self._current_cell: list[str] = []
        self._in_cell = False
        self._is_header_row = False
        self._table_has_separator = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag in _IGNORED_TAGS:
            self._ignore_depth += 1
            return
        if self._ignore_depth > 0:
            return

        if tag in _HEADING_LEVELS:
            self._parts.append(f"\n\n{_HEADING_LEVELS[tag]} ")
        elif tag == "li":
            self._in_list_item = True
            self._parts.append("\n- ")
        elif tag == "table":
            self._table_has_separator = False
            self._parts.append("\n")
        elif tag == "tr":
            self._in_table_row = True
            self._row_cells = []
            self._is_header_row = False
        elif tag in {"th", "td"} and self._in_table_row:
            self._in_cell = True
            self._current_cell = []
            if tag == "th":
                self._is_header_row = True
        elif tag == "br":
            self._parts.append("\n")
        elif tag in _BLOCK_TAGS:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in _IGNORED_TAGS:
            self._ignore_depth = max(0, self._ignore_depth - 1)
            return
        if self._ignore_depth > 0:
            return

        if tag in _HEADING_LEVELS or tag in _BLOCK_TAGS:
            self._parts.append("\n")
        elif tag == "li":
            self._in_list_item = False
        elif tag in {"th", "td"} and self._in_cell:
            cell_text = " ".join("".join(self._current_cell).split())
            self._row_cells.append(cell_text)
            self._in_cell = False
            self._current_cell = []
        elif tag == "tr" and self._in_table_row:
            if any(self._row_cells):
                self._parts.append("\n| " + " | ".join(self._row_cells) + " |")
                if self._is_header_row and not self._table_has_separator:
                    sep = " | ".join("---" for _ in self._row_cells)
                    self._parts.append(f"\n| {sep} |")
                    self._table_has_separator = True
            self._in_table_row = False
            self._row_cells = []
        elif tag == "table":
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._ignore_depth > 0:
            return
        if self._in_cell:
            self._current_cell.append(data)
            return
        cleaned = re.sub(r"[ \t\r\n]+", " ", data)
        if cleaned.strip():
            self._parts.append(cleaned)

    def get_markdown(self) -> str:
        raw = "".join(self._parts)
        lines = [line.strip() for line in raw.splitlines()]
        collapsed = "\n".join(lines)
        return re.sub(r"\n{3,}", "\n\n", collapsed).strip()


def html_to_markdown(html: str, max_chars: int = 24_000) -> str:
    """Convert an HTML fragment into clean, LLM-friendly Markdown."""
    parser = _MarkdownHTMLParser()
    parser.feed(html)
    parser.close()
    md = parser.get_markdown()
    return md[:max_chars]
