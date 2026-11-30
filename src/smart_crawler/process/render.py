"""Main-content extraction (trafilatura) and our own Markdown rendering.

trafilatura finds the main content and returns it as XML (head, p, list,
table, code, quote, ...). We render that XML to Markdown ourselves rather
than using trafilatura's Markdown output, because we need:

- exact block spans (each block's character offsets in the Markdown);
- no inline emphasis markers, so verbatim quotes match the text;
- whitespace kept inside code blocks.
"""

from __future__ import annotations

import warnings

import lxml.etree

from smart_crawler.domain import Block, BlockKind

with warnings.catch_warnings():
    # trafilatura imports urllib3's optional SOCKS support, which warns when PySocks
    # is absent. We never use a proxy (the network guard forbids it), so the
    # warning is noise.
    warnings.filterwarnings("ignore", message="SOCKS support in urllib3")
    import trafilatura

_LINE_BREAK = "\x00"


def extract_main_xml(html: str, url: str) -> str | None:
    """Return trafilatura's XML for the page's main content, or None if it finds none."""
    result: str | None = trafilatura.extract(
        html,
        url=url,
        output_format="xml",
        include_tables=True,
        include_links=False,
        include_comments=False,
        include_formatting=True,
        include_images=False,
        with_metadata=False,
    )
    return result


def _inline(element: lxml.etree._Element, skip: frozenset[str] = frozenset()) -> str:
    """Return an element's text, whitespace collapsed, <lb/> kept as a line break."""
    parts: list[str] = []

    def walk(node: lxml.etree._Element) -> None:
        if node.text:
            parts.append(node.text)
        for child in node:
            if child.tag == "lb":
                parts.append(_LINE_BREAK)
            elif isinstance(child.tag, str) and child.tag not in skip:
                walk(child)
            if child.tail:
                parts.append(child.tail)

    walk(element)
    lines = (" ".join(line.split()) for line in "".join(parts).split(_LINE_BREAK))
    return "\n".join(line for line in lines if line)


def _render_list(element: lxml.etree._Element, depth: int) -> list[str]:
    ordered = (element.get("rend") or "").startswith("ol")
    lines: list[str] = []
    number = 0
    for item in element:
        if item.tag != "item":
            continue
        number += 1
        marker = f"{number}. " if ordered else "- "
        text = _inline(item, skip=frozenset({"list"})).replace("\n", " ")
        lines.append("  " * depth + marker + text)
        for nested in item:
            if nested.tag == "list":
                lines.extend(_render_list(nested, depth + 1))
    return lines


def _render_table(element: lxml.etree._Element) -> str | None:
    rows = [
        [_inline(cell).replace("\n", " ").replace("|", "\\|") for cell in row if cell.tag == "cell"]
        for row in element
        if row.tag == "row"
    ]
    rows = [row for row in rows if row]
    if not rows:
        return None
    width = max(len(row) for row in rows)
    padded = [row + [""] * (width - len(row)) for row in rows]
    lines = ["| " + " | ".join(padded[0]) + " |", "| " + " | ".join(["---"] * width) + " |"]
    lines.extend("| " + " | ".join(row) + " |" for row in padded[1:])
    return "\n".join(lines)


def _render_code(element: lxml.etree._Element) -> str | None:
    code = "".join(element.itertext()).strip("\n").rstrip()
    if not code:
        return None
    longest_run = max((len(run) for run in code.split("\n") if set(run) == {"`"}), default=0)
    fence = "`" * max(3, longest_run + 1)
    return f"{fence}\n{code}\n{fence}"


def _render_block(element: lxml.etree._Element) -> tuple[BlockKind, str, int | None] | None:
    tag = element.tag
    if tag == "head":
        rend = element.get("rend") or ""
        level = int(rend[1]) if len(rend) == 2 and rend[0] == "h" and rend[1].isdigit() else 2
        text = _inline(element).replace("\n", " ")
        return (BlockKind.HEADING, "#" * level + " " + text, level) if text else None
    if tag == "list":
        lines = _render_list(element, 0)
        return (BlockKind.LIST, "\n".join(lines), None) if lines else None
    if tag == "table":
        table = _render_table(element)
        return (BlockKind.TABLE, table, None) if table else None
    if tag == "code":
        code = _render_code(element)
        return (BlockKind.CODE, code, None) if code else None
    if tag == "quote":
        text = _inline(element)
        quoted = "\n".join("> " + line for line in text.split("\n"))
        return (BlockKind.QUOTE, quoted, None) if text else None
    if tag == "graphic":
        return None
    text = _inline(element)
    return (BlockKind.PARAGRAPH, text, None) if text else None


def render_main_content(xml: str) -> tuple[str, list[Block]]:
    """Render trafilatura XML to Markdown and the span of every block in it."""
    root = lxml.etree.fromstring(xml.encode("utf-8"))
    main = root.find("main")
    container = main if main is not None else root
    pieces = [
        piece
        for child in container
        if isinstance(child.tag, str) and (piece := _render_block(child)) is not None
    ]
    blocks: list[Block] = []
    offset = 0
    for kind, text, level in pieces:
        blocks.append(Block(kind=kind, start=offset, end=offset + len(text), level=level))
        offset += len(text) + 2
    return "\n\n".join(text for _, text, _ in pieces), blocks
