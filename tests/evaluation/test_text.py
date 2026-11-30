import ast
from pathlib import Path

import pytest

from smart_crawler.evaluation.text import match_key, reference_paragraphs, sentences


def html(body: str, head: str = "") -> bytes:
    return f"<!doctype html><html><head>{head}</head><body>{body}</body></html>".encode()


def test_reference_text_splits_blocks_not_inline() -> None:
    body = html(
        "<p>One <a href='/x'>two</a>\n   three.</p><p>Four.</p><ul><li>Five</li><li>Six</li></ul>"
    )
    assert reference_paragraphs(body, "text/html; charset=utf-8") == [
        "One two three.",
        "Four.",
        "Five",
        "Six",
    ]


def test_reference_text_drops_scripts_styles_and_head() -> None:
    body = html(
        "<script>var hidden = 1;</script><style>p{}</style><noscript>Enable JS</noscript>"
        "<p>Visible text.</p><template><p>Template</p></template>",
        head="<title>Head title</title>",
    )
    assert reference_paragraphs(body, "text/html") == ["Visible text."]


def test_reference_text_keeps_tails_after_skipped_elements() -> None:
    body = html("<p>Before<script>x()</script> after.</p>")
    assert reference_paragraphs(body, "text/html") == ["Before after."]


def test_reference_text_handles_an_xml_declaration_and_legacy_charset() -> None:
    body = b'<?xml version="1.0" encoding="windows-1252"?><html><body><p>Caf\xe9 \x93quoted\x94.</p></body></html>'
    assert reference_paragraphs(body, "text/html; charset=windows-1252") == ["Café “quoted”."]


def smart_crawler_imports(source: str) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.add(node.module or "")
    return {name for name in names if name.startswith("smart_crawler")}


def test_import_guard_sees_a_pipeline_import() -> None:
    source = "from smart_crawler.process.html import process_html\nimport smart_crawler.process"
    assert smart_crawler_imports(source) == {"smart_crawler.process.html", "smart_crawler.process"}


def test_reference_text_does_not_use_the_pipeline() -> None:
    """Only character decoding is shared with the pipeline being measured."""
    import smart_crawler.evaluation.text as text

    source = Path(text.__file__).read_text()
    assert smart_crawler_imports(source) <= {"smart_crawler.process.decode"}


def test_match_key_ignores_markdown_syntax() -> None:
    assert match_key("See [the **Fetch** API](https://x/a_(b)) \\- now.") == match_key(
        "See the Fetch API - now."
    )
    assert match_key("| cell \\| one | two |") == match_key("cell | one two")
    assert match_key("## Heading") == "Heading"
    assert match_key("![alt text](img.png) done") == "alt text done"


def test_match_key_normalizes_unicode_and_invisible_characters() -> None:
    assert match_key("Cafe\u0301\u00a0soft\u00adhy\u200bphen") == "Caf\u00e9 softhyphen"


def test_match_key_ignores_numeric_citation_markers() -> None:
    assert match_key("Jupiter is the fifth planet[2] from the Sun.[a]") == match_key(
        "Jupiter is the fifth planet from the Sun."
    )


def test_sentences_split_english_prose() -> None:
    assert sentences('It rained. Then it stopped! Was it over? "Yes," she said. 3 days later.') == [
        "It rained.",
        "Then it stopped!",
        "Was it over?",
        '"Yes," she said.',
        "3 days later.",
    ]
    assert sentences("No terminal punctuation here") == ["No terminal punctuation here"]


# --- containment (final review, Critical 1) ------------------------------------------

from smart_crawler.evaluation.text import Haystack, found_in  # noqa: E402


@pytest.mark.parametrize(
    ("page_text", "quote"),
    [
        # adjacent inline elements: the reference walk joins them, the Markdown spaces them
        (
            "I built an LLM ( weights-as-code.pages.dev )",
            "I built an LLM (weights-as-code.pages.dev)",
        ),
        ("Hacker News new | past | comments | ask", "Hacker Newsnew | past | comments | ask"),
        (
            "Warning!This is a demo website for scraping",
            "Warning! This is a demo website for scraping",
        ),
    ],
)
def test_containment_ignores_whitespace_at_inline_boundaries(page_text: str, quote: str) -> None:
    assert found_in(Haystack(page_text), quote)


def test_short_quotes_keep_word_boundaries() -> None:
    assert not found_in(Haystack("I wrote my blog in the park"), "login")
    assert found_in(Haystack("Login | Sign up"), "Login")
    assert found_in(Haystack("Price: £53.74 each"), "£53.74")
    assert not found_in(Haystack("Price: £153.74 each"), "£53.74")
