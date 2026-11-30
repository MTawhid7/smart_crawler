"""The reference text gold is checked against, and the key text is matched on.

Gold quotes must not come from the pipeline being measured: if they did,
inclusion recall would be perfect by construction. The reference text is
therefore the page's full visible text, from this module's own walk over the
raw HTML. It shares only character decoding with the pipeline, so that both
read the same characters.
"""

from __future__ import annotations

import re
import unicodedata

import lxml.etree
import lxml.html

from smart_crawler.process.decode import decode_html

_BOUNDARY = "\x00"
_BLOCK = frozenset(
    [
        "address",
        "article",
        "aside",
        "blockquote",
        "body",
        "br",
        "caption",
        "center",
        "dd",
        "details",
        "dialog",
        "dir",
        "div",
        "dl",
        "dt",
        "fieldset",
        "figcaption",
        "figure",
        "footer",
        "form",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "header",
        "hgroup",
        "hr",
        "html",
        "legend",
        "li",
        "main",
        "menu",
        "nav",
        "ol",
        "option",
        "p",
        "pre",
        "section",
        "summary",
        "table",
        "tbody",
        "td",
        "tfoot",
        "th",
        "thead",
        "tr",
        "ul",
    ]
)
_SKIP = frozenset(
    ["head", "script", "style", "noscript", "template", "svg", "math", "iframe", "object"]
)
_XML_DECLARATION = re.compile(r"^\s*<\?xml[^>]*\?>")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"\u201c\u2018(\[])")

# match_key
_IMAGE = re.compile(r"!\[([^\]]*)\]\((?:[^()]|\([^()]*\))*\)")
_LINK = re.compile(r"\[([^\]]*)\]\((?:[^()]|\([^()]*\))*\)")
_ESCAPE = re.compile(r"\\([\\`*_{}\[\]()#+\-.!|>~])")
_CITATION = re.compile(r"\[(?:\d{1,3}|[a-z]|note \d{1,3})\]")
_DROP = str.maketrans("", "", "*_`#|>\u00ad\u200b\u200c\u200d\u2060\ufeff")
_WORD = re.compile(r"\w+")
# Quotes at least this long (without whitespace) are matched with all whitespace removed;
# shorter ones word by word, so that "login" cannot match inside "blog in".
LONG_QUOTE = 16


def reference_paragraphs(body: bytes, content_type: str | None) -> list[str]:
    """The page's visible text, one entry per run of text between block boundaries."""
    text, _ = decode_html(body, content_type)
    text = _XML_DECLARATION.sub("", text.replace(_BOUNDARY, " "), count=1)
    if not text.strip():
        return []
    try:
        root = lxml.html.document_fromstring(text)
    except (lxml.etree.ParserError, ValueError):
        return []
    parts: list[str] = []
    stack: list[tuple[lxml.etree._Element, bool]] = [(root, False)]
    while stack:  # iterative, so a hostile nesting depth cannot exhaust the call stack
        element, closing = stack.pop()
        tag = element.tag.lower() if isinstance(element.tag, str) else None
        if closing:
            if tag in _BLOCK:
                parts.append(_BOUNDARY)
            if element.tail:
                parts.append(element.tail)
            continue
        if tag is None or tag in _SKIP:  # comments, processing instructions, invisible elements
            if element.tail:
                parts.append(element.tail)
            continue
        if tag in _BLOCK:
            parts.append(_BOUNDARY)
        if element.text:
            parts.append(element.text)
        stack.append((element, True))
        stack.extend((child, False) for child in reversed(element))
    paragraphs = (
        " ".join(unicodedata.normalize("NFC", run).split())
        for run in "".join(parts).split(_BOUNDARY)
    )
    return [paragraph for paragraph in paragraphs if paragraph]


def sentences(paragraph: str) -> list[str]:
    """Split English prose into sentences (English first, ADR 0012)."""
    return [part for part in _SENTENCE_END.split(paragraph) if part]


def match_key(text: str) -> str:
    """Text reduced to what matching compares: no Markdown syntax, no invisible characters.

    Applied to both sides of a comparison. Numeric citation markers such as
    [12] are dropped too: whether a page's footnote markers survive is a
    formatting question, not a loss of content.
    """
    text = unicodedata.normalize("NFC", text)
    text = _IMAGE.sub(r"\1", text)
    text = _LINK.sub(r"\1", text)
    text = _ESCAPE.sub(r"\1", text)
    text = _CITATION.sub("", text)
    text = text.translate(_DROP)
    return " ".join(text.split())


def compact_key(text: str) -> str:
    """match_key without any whitespace.

    Adjacent inline elements are joined as written by the reference walk
    ("Newsnew") and spaced by the pipeline's renderer ("News new"); only
    whitespace differs, so comparisons ignore it.
    """
    return "".join(match_key(text).split())


class Haystack:
    """Text prepared once for many containment checks."""

    def __init__(self, text: str) -> None:
        key = match_key(text)
        self.compact = "".join(key.split())
        self.words = " " + " ".join(_WORD.findall(key)) + " "


def found_in(haystack: Haystack, quote: str) -> bool:
    """Whether a quote occurs in the text, ignoring whitespace and Markdown syntax."""
    compact = compact_key(quote)
    if not compact:
        return False
    words = _WORD.findall(match_key(quote))
    if len(compact) >= LONG_QUOTE or not words:
        return compact in haystack.compact
    return " " + " ".join(words) + " " in haystack.words
