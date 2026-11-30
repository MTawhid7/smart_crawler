from pathlib import Path

import lxml.html

from smart_crawler.domain import Access, Outlink
from smart_crawler.process.html import process_html
from smart_crawler.process.language import detect_language
from smart_crawler.process.links import extract_outlinks

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "html"

ENGLISH = (
    "The probe crossed the orbit of the outer moon late on Tuesday evening, and the "
    "mission team confirmed that every instrument on board was working as expected. "
    "Engineers will spend the next few weeks calibrating the cameras before the first "
    "close approach, which is planned for the early spring of next year."
)


def page(body: str, head: str = "", lang: str | None = None) -> bytes:
    lang_attr = f' lang="{lang}"' if lang else ""
    return f"<!doctype html><html{lang_attr}><head>{head}</head><body>{body}</body></html>".encode()


def test_article_fixture_end_to_end() -> None:
    result = process_html(
        (FIXTURES / "article.html").read_bytes(),
        url="https://site.test/jupiter",
        content_type="text/html; charset=utf-8",
    )
    assert result.markdown.startswith("# Jupiter facts")
    assert "Jupiter is the fifth planet from the Sun" in result.markdown
    for boilerplate in ("All rights reserved", "About us", "Subscriber-only"):
        assert boilerplate not in result.markdown
    assert result.access is Access.PAYWALL_STRIPPED
    assert result.metadata.title == "Jupiter facts"
    assert result.metadata.authors == ("Ada Writer",)
    assert result.metadata.published == "2024-03-01"
    assert result.metadata.modified == "2024-05-02"
    assert result.metadata.canonical_url == "https://site.test/jupiter"
    assert result.structured.jsonld[0]["@type"] == "NewsArticle"
    assert result.structured.microdata[0]["name"] == "Telescope X"
    assert result.language == "en"
    assert Outlink(url="https://site.test/galilean", text="Galilean moons", rel=[]) in (
        result.outlinks
    )


def test_windows_1252_meta_charset() -> None:
    body = (
        b'<html><head><meta charset="windows-1252"><title>Caf\xe9 news</title></head>'
        b"<body><article><p>" + ENGLISH.encode() + b" We met at the caf\xe9.</p>"
        b"</article></body></html>"
    )
    result = process_html(body, url="https://site.test/cafe", content_type="text/html")
    assert result.metadata.title == "Café news"
    assert "café." in result.markdown


def test_bom_wins_over_header() -> None:
    body = b"\xef\xbb\xbf" + page("<article><p>" + ENGLISH + " A naïve reader.</p></article>")
    result = process_html(
        body, url="https://site.test/bom", content_type="text/html; charset=iso-8859-1"
    )
    assert "naïve" in result.markdown


def test_malformed_jsonld_is_ignored() -> None:
    head = (
        '<script type="application/ld+json">{"@type": "Article",, }</script>'
        '<script type="application/ld+json">{"@type": "Article", "headline": "Ok"}</script>'
    )
    result = process_html(
        page("<article><p>" + ENGLISH + "</p></article>", head=head),
        url="https://site.test/x",
        content_type="text/html",
    )
    assert len(result.structured.jsonld) == 1
    assert "jsonld-parse-error" in result.warnings


def test_outlinks_resolved_normalized_and_filtered() -> None:
    tree = lxml.html.fromstring((FIXTURES / "links.html").read_bytes())
    links = extract_outlinks(tree, "https://site.test/links")
    assert [link.url for link in links] == [
        "https://site.test/docs/guide.html",
        "https://site.test/a",
        "https://other.test/X",
    ]
    assert links[0].text == "user guide"
    assert links[2].rel == ["nofollow", "sponsored"]


def test_language_prefers_text_over_html_lang() -> None:
    assert detect_language(ENGLISH, "de") == ("en", "text")
    assert detect_language("Bonjour.", "fr-CA") == ("fr", "html-lang")
    assert detect_language("Hello.", None) == (None, None)


def test_page_without_main_content() -> None:
    result = process_html(
        b"<html><body></body></html>", url="https://site.test/", content_type=None
    )
    assert result.markdown == ""
    assert result.blocks == []
    assert "no-main-content" in result.warnings


def test_paywall_without_selectors_withholds_text() -> None:
    head = (
        "<title>Members only</title>"
        '<script type="application/ld+json">'
        '{"@type": "NewsArticle", "isAccessibleForFree": false}</script>'
    )
    result = process_html(
        page("<article><p>" + ENGLISH + "</p></article>", head=head),
        url="https://site.test/locked",
        content_type="text/html",
    )
    assert result.access is Access.PAYWALL_WITHHELD
    assert result.markdown == ""
    assert result.metadata.title == "Members only"
