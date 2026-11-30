from pathlib import Path

from smart_crawler.domain import Access, DenyReason
from smart_crawler.evaluation.gold import (
    Expected,
    Gold,
    GoldMetadata,
    MainContent,
    check_gold,
    load_gold,
    save_gold,
)

PARAGRAPHS = [
    "Home",
    "Privacy policy",
    "The first sentence. The second sentence is here.",
    "A middle paragraph with a fact.",
    "The last sentence of the story.",
]


def gold(**overrides: object) -> Gold:
    fields: dict[str, object] = {
        "case_id": "news-x",
        "main_content": MainContent(
            must_include=[
                "The first sentence.",
                "A middle paragraph with a fact.",
                "The last sentence of the story.",
            ],
            must_exclude=["Home", "Privacy policy"],
        ),
        "metadata": GoldMetadata(title="Story", language="en"),
    }
    fields.update(overrides)
    return Gold.model_validate(fields)


def test_valid_gold_has_no_problems() -> None:
    assert check_gold(gold(), PARAGRAPHS) == []


def test_check_gold_reports_missing_quotes_and_bad_counts() -> None:
    bad = gold(
        main_content=MainContent(
            must_include=["The first sentence.", "A sentence the page never says."],
            must_exclude=["Home"],
        )
    )
    problems = check_gold(bad, PARAGRAPHS)
    assert "must_include not found: 'A sentence the page never says.'" in problems
    assert any("2 must_include" in p for p in problems)
    assert not any("must_exclude;" in p for p in problems)  # a page may have little boilerplate


def test_more_than_five_excludes_is_a_problem() -> None:
    crowded = gold(
        main_content=MainContent(
            must_include=[
                "The first sentence.",
                "A middle paragraph with a fact.",
                "The last sentence of the story.",
            ],
            must_exclude=[
                "Home",
                "Privacy policy",
                "Home",
                "Privacy policy",
                "Home",
                "Privacy policy",
            ],
        )
    )
    assert any("6 must_exclude" in p for p in check_gold(crowded, PARAGRAPHS))


def test_quotes_may_not_span_paragraphs() -> None:
    spanning = gold(
        main_content=MainContent(
            must_include=[
                "The first sentence.",
                "A middle paragraph with a fact.",
                "fact. The last",
            ],
            must_exclude=["Home", "Privacy policy"],
        )
    )
    assert check_gold(spanning, PARAGRAPHS) == ["must_include not found: 'fact. The last'"]


def test_exclude_inside_an_include_is_a_problem() -> None:
    clash = gold(
        main_content=MainContent(
            must_include=[
                "The first sentence.",
                "A middle paragraph with a fact.",
                "The last sentence of the story.",
            ],
            must_exclude=["Home", "middle paragraph"],
        )
    )
    assert any("occurs inside must_include" in p for p in check_gold(clash, PARAGRAPHS))


def test_denied_case_needs_no_main_content() -> None:
    denied = gold(
        main_content=MainContent(must_include=[], must_exclude=[]),
        expected=Expected(outcome="denied", access=None, deny_reason=DenyReason.AI_SIGNAL),
    )
    assert check_gold(denied, PARAGRAPHS) == []


def test_forbidden_text_must_exist_in_the_page() -> None:
    paywalled = gold(
        expected=Expected(access=Access.PAYWALL_STRIPPED, forbidden=["NOT-ON-PAGE"]),
    )
    assert check_gold(paywalled, PARAGRAPHS) == ["forbidden not found: 'NOT-ON-PAGE'"]


def test_gold_round_trips(tmp_path: Path) -> None:
    original = gold(expected=Expected(access=Access.PAYWALL_STRIPPED, forbidden=["x"]))
    path = tmp_path / "news-x.yaml"
    save_gold(path, original)
    assert load_gold(path) == original
    assert "status: draft" in path.read_text()


def test_a_quote_too_short_to_be_distinctive_is_a_problem() -> None:
    numbered = ["1. The first sentence."]
    vague = gold(
        main_content=MainContent(
            must_include=["1.", "The first sentence.", "A middle paragraph with a fact."],
            must_exclude=["Home", "Privacy policy"],
        )
    )
    assert check_gold(vague, numbered + PARAGRAPHS) == [
        "must_include '1.' is too short to identify anything"
    ]
