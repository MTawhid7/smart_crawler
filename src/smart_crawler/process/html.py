"""process_html: an HTML response's bytes to Markdown, metadata, structured data and links."""

from __future__ import annotations

import re
from dataclasses import dataclass

import lxml.etree
import lxml.html

from smart_crawler.domain import Access, Block, Outlink, StructuredData
from smart_crawler.process.decode import decode_html
from smart_crawler.process.language import LanguageSource, detect_language
from smart_crawler.process.links import extract_outlinks
from smart_crawler.process.metadata import PageMetadata, extract_metadata
from smart_crawler.process.paywall import (
    find_paywall,
    redact_text_fields,
    remove_embedded_jsonld,
    selectors_usable,
    strip_paywalled,
)
from smart_crawler.process.render import extract_main_xml, render_main_content
from smart_crawler.process.structured import extract_structured

_XML_DECLARATION = re.compile(r"^\s*<\?xml[^>]*\?>")


@dataclass(frozen=True)
class ProcessedHtml:
    markdown: str
    blocks: list[Block]
    access: Access
    metadata: PageMetadata
    structured: StructuredData
    outlinks: list[Outlink]
    language: str | None
    language_source: LanguageSource | None
    warnings: tuple[str, ...]


def _parse(text: str) -> lxml.html.HtmlElement:
    """Parse a full document; never fails (an unparseable page becomes an empty one)."""
    cleaned = _XML_DECLARATION.sub("", text, count=1)
    try:
        return lxml.html.document_fromstring(cleaned) if cleaned.strip() else _empty()
    except (lxml.etree.ParserError, ValueError):
        return _empty()


def _empty() -> lxml.html.HtmlElement:
    return lxml.html.document_fromstring("<html><body></body></html>")


def process_html(body: bytes, *, url: str, content_type: str | None) -> ProcessedHtml:
    text, _encoding = decode_html(body, content_type)
    warnings: list[str] = []
    # trafilatura cleans the tree it works on, so it gets its own copy of the page.
    tree = _parse(text)
    structured, structured_warnings = extract_structured(tree, text, url)
    warnings.extend(structured_warnings)
    outlinks = extract_outlinks(tree, url)
    metadata = extract_metadata(tree, text, url, structured)
    html_lang = tree.get("lang")

    paywall = find_paywall([*structured.jsonld, *structured.microdata])
    markdown = ""
    blocks: list[Block] = []
    if paywall.paywalled:
        # The paywall rule (ADR 0008) fails closed: paywalled text must not survive
        # in structured data either, and if the declared paywalled sections cannot
        # be located exactly, no text is extracted at all.
        structured = StructuredData(
            jsonld=redact_text_fields(structured.jsonld),
            microdata=redact_text_fields(structured.microdata),
            opengraph=structured.opengraph,
        )
    if paywall.paywalled and not (paywall.selectors and selectors_usable(paywall.selectors)):
        access = Access.PAYWALL_WITHHELD
        # The paywalled parts cannot be located, so no anchor text may leave the page
        # either; the link targets are kept for navigation.
        outlinks = [link.model_copy(update={"text": ""}) for link in outlinks]
    else:
        source = text
        access = Access.OPEN
        if paywall.paywalled:
            stripped = _parse(text)
            strip_paywalled(stripped, paywall.selectors)
            remove_embedded_jsonld(stripped)
            outlinks = extract_outlinks(stripped, url)  # links inside paywalled parts go too
            source = lxml.html.tostring(stripped, encoding="unicode")
            access = Access.PAYWALL_STRIPPED
        xml = extract_main_xml(source, url)
        if xml is not None:
            markdown, blocks = render_main_content(xml)
        if not markdown:
            warnings.append("no-main-content")

    language, language_source = detect_language(markdown, html_lang)
    return ProcessedHtml(
        markdown=markdown,
        blocks=blocks,
        access=access,
        metadata=metadata,
        structured=structured,
        outlinks=outlinks,
        language=language,
        language_source=language_source,
        warnings=tuple(warnings),
    )
