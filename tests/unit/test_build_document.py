import hashlib
from datetime import UTC, datetime
from pathlib import Path

from smart_crawler.domain import (
    Access,
    BlockKind,
    FetchTier,
    RequestClass,
    Snapshot,
    document_id,
    new_id,
)
from smart_crawler.process.document import PROCESSOR_VERSION, build_document

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "html"
ARTICLE = (FIXTURES / "article.html").read_bytes()


def make_snapshot(
    status: int = 200,
    headers: list[tuple[str, str]] | None = None,
    body: bytes = ARTICLE,
    content_type: str | None = "text/html; charset=utf-8",
    truncated: bool = False,
) -> Snapshot:
    return Snapshot(
        id=new_id(),
        kind="page",
        request_url="https://site.test/jupiter",
        final_url="https://site.test/jupiter",
        redirects=[],
        status=status,
        headers=headers or [],
        content_type=content_type,
        fetched_at=datetime(2026, 11, 30, 12, 0, tzinfo=UTC),
        tier=FetchTier.HTTP,
        request_class=RequestClass.USER_INITIATED,
        decision_id=None,
        body_sha256=hashlib.sha256(body).hexdigest(),
        body_size=len(body),
        truncated=truncated,
    )


def test_html_article_document() -> None:
    snapshot = make_snapshot()
    doc = build_document(snapshot, ARTICLE)
    assert PROCESSOR_VERSION == "html-v1"
    assert doc.access is Access.PAYWALL_STRIPPED
    assert doc.id == document_id(snapshot.id, "html-v1")
    assert doc.body_sha256 == snapshot.body_sha256
    assert doc.url == snapshot.final_url
    assert doc.fetched_at == snapshot.fetched_at
    assert doc.title == "Jupiter facts"


def test_challenge_is_blocked_without_text() -> None:
    body = (FIXTURES / "challenge.html").read_bytes()
    doc = build_document(make_snapshot(status=403, body=body), body)
    assert doc.access is Access.BLOCKED
    assert doc.markdown == ""
    assert "blocked: cloudflare challenge (not bypassed)" in doc.warnings


def test_payment_required_is_blocked() -> None:
    body = b"<html><body>Payment required</body></html>"
    doc = build_document(make_snapshot(status=402, body=body), body)
    assert doc.access is Access.BLOCKED
    assert any("payment required" in warning for warning in doc.warnings)


def test_http_error_has_no_text() -> None:
    body = b"<html><body><article><p>Page not found, sorry.</p></article></body></html>"
    doc = build_document(make_snapshot(status=404, body=body), body)
    assert doc.access is Access.HTTP_ERROR
    assert doc.markdown == ""


def test_content_usage_header_withholds_text() -> None:
    doc = build_document(make_snapshot(headers=[("content-usage", "ai-use=n")]), ARTICLE)
    assert doc.access is Access.AI_USE_WITHHELD
    assert doc.markdown == ""
    assert "withheld: Content-Usage ai-use=n" in doc.warnings


def test_plain_text_document() -> None:
    body = b"Para one.\n\nPara two."
    doc = build_document(make_snapshot(body=body, content_type="text/plain"), body)
    assert doc.access is Access.OPEN
    assert doc.markdown == "Para one.\n\nPara two."
    assert [b.kind for b in doc.blocks] == [BlockKind.PARAGRAPH, BlockKind.PARAGRAPH]
    assert [doc.markdown[b.start : b.end] for b in doc.blocks] == ["Para one.", "Para two."]


def test_unsupported_type() -> None:
    body = b"\x00\x01binary"
    doc = build_document(make_snapshot(body=body, content_type="application/octet-stream"), body)
    assert doc.access is Access.UNSUPPORTED
    assert doc.markdown == ""
    assert "unsupported content type: application/octet-stream" in doc.warnings


def test_missing_content_type_sniffs_html() -> None:
    body = b"  <!doctype html><html><body><article><h1>Hello</h1></article></body></html>"
    doc = build_document(make_snapshot(body=body, content_type=None), body)
    assert doc.access is Access.OPEN
    assert "Hello" in doc.markdown


def test_processing_is_deterministic() -> None:
    snapshot = make_snapshot()
    assert build_document(snapshot, ARTICLE) == build_document(snapshot, ARTICLE)


def test_truncated_snapshot_is_flagged() -> None:
    doc = build_document(make_snapshot(truncated=True), ARTICLE)
    assert "truncated" in doc.warnings
