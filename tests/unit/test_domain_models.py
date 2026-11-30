import re
import time
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from smart_crawler.domain import (
    Access,
    AiSignals,
    Block,
    BlockKind,
    Document,
    FetchTier,
    Outlink,
    RequestClass,
    Snapshot,
    StructuredData,
    document_id,
    new_id,
)

SHA = "a" * 64


def make_document(
    markdown: str = "# Title\n\nBody text.", blocks: list[Block] | None = None
) -> Document:
    return Document(
        id="d" * 32,
        snapshot_id="s" * 26,
        body_sha256=SHA,
        url="https://site.test/page",
        canonical_url="https://site.test/page",
        fetched_at=datetime(2026, 11, 30, 12, 0, tzinfo=UTC),
        content_type="text/html; charset=utf-8",
        access=Access.OPEN,
        title="Title",
        authors=["Ada Writer"],
        published="2024-03-01",
        modified=None,
        language="en",
        language_source="text",
        markdown=markdown,
        blocks=blocks
        if blocks is not None
        else [
            Block(kind=BlockKind.HEADING, start=0, end=7, level=1),
            Block(kind=BlockKind.PARAGRAPH, start=9, end=19),
        ],
        outlinks=[Outlink(url="https://site.test/other", text="Other", rel=["nofollow"])],
        structured_data=StructuredData(jsonld=[{"@type": "Article", "headline": "Title"}]),
        warnings=[],
        processor_version="html-v1",
    )


def test_new_id_is_time_ordered_hex() -> None:
    first = new_id()
    time.sleep(0.002)
    second = new_id()
    assert first < second
    assert re.fullmatch(r"[0-9a-f]{26}", first)
    assert re.fullmatch(r"[0-9a-f]{26}", second)


def test_document_id_is_deterministic() -> None:
    assert document_id("snap1", "html-v1") == document_id("snap1", "html-v1")
    assert document_id("snap1", "html-v1") != document_id("snap1", "html-v2")
    assert re.fullmatch(r"[0-9a-f]{32}", document_id("snap1", "html-v1"))


def test_snapshot_rejects_bad_sha() -> None:
    with pytest.raises(ValidationError):
        Snapshot(
            id=new_id(),
            kind="page",
            request_url="https://site.test/",
            final_url="https://site.test/",
            redirects=[],
            status=200,
            headers=[],
            content_type=None,
            fetched_at=datetime.now(UTC),
            tier=FetchTier.HTTP,
            request_class=RequestClass.USER_INITIATED,
            decision_id=None,
            body_sha256="abc",
            body_size=0,
        )


def test_document_json_round_trip() -> None:
    doc = make_document()
    assert Document.model_validate_json(doc.model_dump_json()) == doc


def test_blocks_must_lie_inside_markdown() -> None:
    with pytest.raises(ValidationError):
        make_document(markdown="abc", blocks=[Block(kind=BlockKind.PARAGRAPH, start=0, end=4)])


def test_blocks_must_not_overlap() -> None:
    with pytest.raises(ValidationError):
        make_document(
            markdown="0123456789",
            blocks=[
                Block(kind=BlockKind.PARAGRAPH, start=0, end=5),
                Block(kind=BlockKind.PARAGRAPH, start=3, end=8),
            ],
        )


def test_models_are_frozen() -> None:
    doc = make_document()
    with pytest.raises(ValidationError):
        doc.title = "x"  # type: ignore[misc]


def test_ai_signals_denies_ai_input() -> None:
    assert AiSignals(content_signal={"ai-input": False}).denies_ai_input() is True
    assert AiSignals(content_usage={"ai-use": False}).denies_ai_input() is True
    assert AiSignals(content_signal={"ai-train": False}).denies_ai_input() is False
