"""build_document: a stored snapshot to a Document.

Checks run in a fixed order, and the first that applies decides the outcome:

1. 402 Payment Required (pay-per-crawl): blocked, never paid around.
2. A bot-protection challenge: blocked, never solved.
3. Any other HTTP error status: no text.
4. A Content-Usage header saying ai-use=n: text withheld (ADR 0016).
5. HTML (declared, or sniffed when undeclared): processed.
6. Plain text: paragraphs.
7. Anything else: unsupported for now (PDFs arrive in milestone 1C).

Provenance fields (URL, fetch time, body hash, content type) always come
from the snapshot, never from the page.
"""

from __future__ import annotations

import re

from smart_crawler.domain import (
    Access,
    Block,
    BlockKind,
    Document,
    Snapshot,
    StructuredData,
    document_id,
)
from smart_crawler.policy.signals import parse_content_usage
from smart_crawler.process.challenge import detect_challenge
from smart_crawler.process.decode import decode_html
from smart_crawler.process.html import process_html

PROCESSOR_VERSION = "html-v1"
BODY_HEAD_BYTES = 64 * 1024
_HTML_TYPES = {"text/html", "application/xhtml+xml"}
_BLANK_LINES = re.compile(r"\n[ \t]*\n+")


def _media_type(content_type: str | None) -> str | None:
    if not content_type:
        return None
    return content_type.split(";", 1)[0].strip().lower() or None


def _denies_ai_use(snapshot: Snapshot) -> bool:
    return any(
        parse_content_usage(value).get("ai-use") is False
        for name, value in snapshot.headers
        if name.lower() == "content-usage"
    )


def _paragraphs(text: str) -> tuple[str, list[Block]]:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    paragraphs = [p.strip() for p in _BLANK_LINES.split(normalized) if p.strip()]
    blocks: list[Block] = []
    offset = 0
    for paragraph in paragraphs:
        blocks.append(Block(kind=BlockKind.PARAGRAPH, start=offset, end=offset + len(paragraph)))
        offset += len(paragraph) + 2
    return "\n\n".join(paragraphs), blocks


def build_document(snapshot: Snapshot, body: bytes) -> Document:
    warnings: list[str] = ["truncated"] if snapshot.truncated else []

    def document(access: Access, **content: object) -> Document:
        fields: dict[str, object] = {
            "title": None,
            "authors": [],
            "published": None,
            "modified": None,
            "canonical_url": None,
            "language": None,
            "language_source": None,
            "markdown": "",
            "blocks": [],
            "outlinks": [],
            "structured_data": StructuredData(),
            "warnings": warnings,
        }
        fields.update(content)
        return Document.model_validate(
            {
                "id": document_id(snapshot.id, PROCESSOR_VERSION),
                "snapshot_id": snapshot.id,
                "body_sha256": snapshot.body_sha256,
                "url": snapshot.final_url,
                "fetched_at": snapshot.fetched_at,
                "content_type": snapshot.content_type,
                "processor_version": PROCESSOR_VERSION,
                "access": access,
                **fields,
            }
        )

    if snapshot.status == 402:
        warnings.append("blocked: payment required (pay-per-crawl); not bypassed")
        return document(Access.BLOCKED)
    head = body[:BODY_HEAD_BYTES].decode("utf-8", errors="replace")
    vendor = detect_challenge(snapshot.status, snapshot.headers, head)
    if vendor is not None:
        warnings.append(f"blocked: {vendor} challenge (not bypassed)")
        return document(Access.BLOCKED)
    if snapshot.status >= 400:
        warnings.append(f"http status {snapshot.status}")
        return document(Access.HTTP_ERROR)
    if _denies_ai_use(snapshot):
        warnings.append("withheld: Content-Usage ai-use=n")
        return document(Access.AI_USE_WITHHELD)

    media = _media_type(snapshot.content_type)
    if media in _HTML_TYPES or (media is None and body.lstrip()[:1] == b"<"):
        processed = process_html(body, url=snapshot.final_url, content_type=snapshot.content_type)
        warnings.extend(processed.warnings)
        meta = processed.metadata
        return document(
            processed.access,
            title=meta.title,
            authors=list(meta.authors),
            published=meta.published,
            modified=meta.modified,
            canonical_url=meta.canonical_url,
            language=processed.language,
            language_source=processed.language_source,
            markdown=processed.markdown,
            blocks=processed.blocks,
            outlinks=processed.outlinks,
            structured_data=processed.structured,
        )
    if media == "text/plain":
        text, _encoding = decode_html(body, snapshot.content_type)
        markdown, blocks = _paragraphs(text)
        return document(Access.OPEN, markdown=markdown, blocks=blocks)
    warnings.append(f"unsupported content type: {media or 'unknown'}")
    return document(Access.UNSUPPORTED)
