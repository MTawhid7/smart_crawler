"""Hostile and malformed page content: processing must never crash or leak.

Each case comes from the Phase 1A final review's probes.
"""

import hashlib
import json
from datetime import UTC, datetime

import pytest

from smart_crawler.domain import Access, FetchTier, RequestClass, Snapshot, new_id
from smart_crawler.process.document import build_document
from smart_crawler.process.html import process_html

ENGLISH = (
    "The probe crossed the orbit of the outer moon late on Tuesday evening, and the "
    "mission team confirmed that every instrument on board was working as expected. "
    "Engineers will spend the next few weeks calibrating the cameras before the first "
    "close approach, which is planned for the early spring of next year."
)
SECRET = "SECRET-PAYWALLED-ANALYSIS"


def page(body: str, head: str = "") -> bytes:
    return f"<!doctype html><html><head>{head}</head><body>{body}</body></html>".encode()


def jsonld(data: object) -> str:
    return f'<script type="application/ld+json">{json.dumps(data)}</script>'


def build(body: bytes, content_type: str = "text/html; charset=utf-8"):  # type: ignore[no-untyped-def]
    snapshot = Snapshot(
        id=new_id(),
        kind="page",
        request_url="https://site.test/p",
        final_url="https://site.test/p",
        redirects=[],
        status=200,
        headers=[],
        content_type=content_type,
        fetched_at=datetime(2026, 11, 30, tzinfo=UTC),
        tier=FetchTier.HTTP,
        request_class=RequestClass.USER_INITIATED,
        decision_id=None,
        body_sha256=hashlib.sha256(body).hexdigest(),
        body_size=len(body),
    )
    return build_document(snapshot, body)


# --- encodings --------------------------------------------------------------

CP1252_TEXT = ENGLISH.encode() + b" He said \x93quoted\x94 and paid \x805."


@pytest.mark.parametrize("label", ["iso-8859-1", "latin1", "us-ascii", "ascii"])
def test_legacy_labels_decode_as_windows_1252(label: str) -> None:
    body = b"<html><body><article><p>" + CP1252_TEXT + b"</p></article></body></html>"
    result = process_html(
        body, url="https://site.test/p", content_type=f"text/html; charset={label}"
    )
    assert "“quoted”" in result.markdown
    assert "€5" in result.markdown


def test_meta_utf16_on_an_ascii_page_is_utf8() -> None:
    body = page("<article><p>" + ENGLISH + "</p></article>", head='<meta charset="utf-16">')
    result = process_html(body, url="https://site.test/p", content_type="text/html")
    assert "The probe crossed the orbit" in result.markdown


@pytest.mark.parametrize(
    "label", ["base64", "hex", "zlib", "uu", "rot13", "undefined", "idna", "punycode"]
)
def test_non_text_charset_labels_are_ignored(label: str) -> None:
    body = page("<article><p>" + ENGLISH + "</p></article>", head=f'<meta charset="{label}">')
    for content_type in (f"text/html; charset={label}", "text/html"):
        result = process_html(body, url="https://site.test/p", content_type=content_type)
        assert "The probe crossed the orbit" in result.markdown


# --- JSON-LD ------------------------------------------------------------------


@pytest.mark.parametrize("depth", [300, 1500])
def test_deeply_nested_jsonld_is_dropped(depth: int) -> None:
    nested = '{"a": ' * depth + "1" + "}" * depth
    head = f'<script type="application/ld+json">{nested}</script>' + jsonld(
        {"@type": "Article", "headline": "Ok"}
    )
    doc = build(page("<article><p>" + ENGLISH + "</p></article>", head=head))
    assert "jsonld-too-deep" in doc.warnings
    assert doc.structured_data.jsonld == [{"@type": "Article", "headline": "Ok"}]
    doc.model_dump_json()  # serializable


def test_lone_surrogate_in_jsonld_is_replaced() -> None:
    head = '<script type="application/ld+json">{"@type": "Article", "headline": "bad \\ud800 x"}</script>'
    doc = build(page("<article><p>" + ENGLISH + "</p></article>", head=head))
    assert doc.structured_data.jsonld[0]["headline"] == "bad � x"
    doc.model_dump_json()


# --- malformed URLs in page content -------------------------------------------


def test_malformed_hosts_in_page_urls_do_not_crash() -> None:
    head = '<base href="http://[x]/"><link rel="canonical" href="http://[::1/">'
    body = (
        '<article><p><a href="http://[x]/">bad</a> <a href="/ok">ok</a> '
        + ENGLISH
        + "</p></article>"
    )
    doc = build(page(body, head=head))
    assert doc.canonical_url is None
    assert [link.url for link in doc.outlinks] == ["https://site.test/ok"]


# --- the paywall rule -----------------------------------------------------------


def paywalled_article(**extra: object) -> dict[str, object]:
    return {"@type": "NewsArticle", "headline": "Story", "isAccessibleForFree": False, **extra}


def test_paywalled_article_body_never_reaches_markdown_or_structured_data() -> None:
    data = paywalled_article(
        articleBody=f"{SECRET} " * 200,
        hasPart={
            "@type": "WebPageElement",
            "isAccessibleForFree": False,
            "cssSelector": ".paywalled",
        },
    )
    body = page(
        "<article><p>A short free teaser of the story.</p>"
        f'<div class="paywalled"><p>{SECRET}</p></div></article>',
        head=jsonld(data),
    )
    doc = build(body)
    assert doc.access is Access.PAYWALL_STRIPPED
    assert SECRET not in doc.markdown
    assert SECRET not in doc.structured_data.model_dump_json()


def test_withheld_document_carries_no_paywalled_text() -> None:
    body = page(
        f'<article itemscope itemtype="https://schema.org/NewsArticle">'
        f'<div itemprop="articleBody"><p>{SECRET}</p></div></article>',
        head=jsonld(paywalled_article(articleBody=SECRET, text=SECRET)),
    )
    doc = build(body)
    assert doc.access is Access.PAYWALL_WITHHELD
    assert doc.markdown == ""
    assert SECRET not in doc.structured_data.model_dump_json()


@pytest.mark.parametrize(
    "selector", ["[[", ".paywalled::before", ".paywalled:hover", "div:nth-child(foo)"]
)
def test_unusable_paywall_selector_withholds(selector: str) -> None:
    data = paywalled_article(
        hasPart={"@type": "WebPageElement", "isAccessibleForFree": False, "cssSelector": selector}
    )
    body = page(
        f'<article><p>{ENGLISH}</p><div class="paywalled"><p>{SECRET}</p></div></article>',
        head=jsonld(data),
    )
    doc = build(body)
    assert doc.access is Access.PAYWALL_WITHHELD
    assert SECRET not in doc.markdown


def test_microdata_paywall_declaration_is_honored() -> None:
    body = page(
        '<article itemscope itemtype="https://schema.org/NewsArticle">'
        '<meta itemprop="isAccessibleForFree" content="False">'
        f"<p>{ENGLISH}</p><p>{SECRET}</p></article>"
    )
    doc = build(body)
    assert doc.access is Access.PAYWALL_WITHHELD
    assert SECRET not in doc.markdown


@pytest.mark.parametrize("value", ["https://schema.org/False", "http://schema.org/False"])
def test_schema_org_url_false_counts_as_not_free(value: str) -> None:
    body = page(
        f"<article><p>{ENGLISH}</p><p>{SECRET}</p></article>",
        head=jsonld({"@type": "NewsArticle", "isAccessibleForFree": value}),
    )
    doc = build(body)
    assert doc.access is Access.PAYWALL_WITHHELD
    assert SECRET not in doc.markdown


def test_paywalled_link_text_never_reaches_outlinks() -> None:
    data = paywalled_article(
        hasPart={
            "@type": "WebPageElement",
            "isAccessibleForFree": False,
            "cssSelector": ".paywalled",
        }
    )
    body = page(
        f'<article><p>{ENGLISH}</p><p><a href="/free">a free link</a></p>'
        f'<div class="paywalled"><p><a href="/full">{SECRET} full report</a></p></div></article>',
        head=jsonld(data),
    )
    doc = build(body)
    assert doc.access is Access.PAYWALL_STRIPPED
    assert SECRET not in doc.model_dump_json()
    assert [link.text for link in doc.outlinks] == ["a free link"]


def test_withheld_document_keeps_no_link_text() -> None:
    body = page(
        f'<article><p>{ENGLISH}</p><p><a href="/full">{SECRET} full report</a></p></article>',
        head=jsonld(paywalled_article()),
    )
    doc = build(body)
    assert doc.access is Access.PAYWALL_WITHHELD
    assert SECRET not in doc.model_dump_json()
    assert [link.url for link in doc.outlinks] == ["https://site.test/full"]
    assert all(link.text == "" for link in doc.outlinks)
