import json
from pathlib import Path

import lxml.html

from smart_crawler.process.paywall import PaywallInfo, find_paywall, strip_paywalled

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "html"


def fixture_jsonld() -> list[dict[str, object]]:
    tree = lxml.html.fromstring((FIXTURES / "article.html").read_bytes())
    scripts = tree.xpath('//script[@type="application/ld+json"]/text()')
    return [json.loads(script) for script in scripts]


def article(free: object, parts: object = None) -> dict[str, object]:
    item: dict[str, object] = {"@type": "NewsArticle", "isAccessibleForFree": free}
    if parts is not None:
        item["hasPart"] = parts
    return item


def test_finds_non_free_part_selector() -> None:
    assert find_paywall(fixture_jsonld()) == PaywallInfo(True, (".paywalled",))


def test_string_false_counts_as_not_free() -> None:
    assert find_paywall([article("False")]).paywalled is True
    assert find_paywall([article("false")]).paywalled is True
    assert find_paywall([article("True")]).paywalled is False
    assert find_paywall([article(True)]).paywalled is False


def test_has_part_list_keeps_only_non_free_selectors() -> None:
    parts = [
        {"@type": "WebPageElement", "isAccessibleForFree": True, "cssSelector": ".teaser"},
        {"@type": "WebPageElement", "isAccessibleForFree": False, "cssSelector": ".locked"},
    ]
    assert find_paywall([article(False, parts)]) == PaywallInfo(True, (".locked",))


def test_graph_nesting_is_searched() -> None:
    graph = {"@context": "https://schema.org", "@graph": [{"@type": "WebSite"}, article(False)]}
    assert find_paywall([graph]).paywalled is True


def test_paywall_without_selectors() -> None:
    assert find_paywall([article(False)]) == PaywallInfo(True, ())


def test_no_paywall() -> None:
    assert find_paywall([]) == PaywallInfo(False, ())
    assert find_paywall([{"@type": "WebPage"}]) == PaywallInfo(False, ())


def test_strip_removes_elements() -> None:
    tree = lxml.html.fromstring((FIXTURES / "article.html").read_bytes())
    assert strip_paywalled(tree, [".paywalled"]) == 1
    assert "Subscriber-only" not in lxml.html.tostring(tree, encoding="unicode")
    assert strip_paywalled(tree, ["[["]) == 0
