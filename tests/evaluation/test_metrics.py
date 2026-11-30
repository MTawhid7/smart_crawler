import hashlib
from datetime import UTC, datetime

import pytest

from smart_crawler.domain import (
    Access,
    DenyReason,
    Document,
    FetchTier,
    RequestClass,
    Snapshot,
    StructuredData,
    new_id,
)
from smart_crawler.evaluation.corpus import Case
from smart_crawler.evaluation.gold import Expected, Gold, GoldMetadata, MainContent
from smart_crawler.evaluation.metrics import FetchScore, Outcome, aggregate, score_fetch
from smart_crawler.process.document import build_document

FIRST = "The ferry to the island leaves twice a day from the old stone pier."
SECOND = "In winter the afternoon crossing is often cancelled because of high winds."
THIRD = "Tickets can be bought on board, but only with cash."
PAGE = f"""<!doctype html><html lang="en-GB"><head><title>Island ferry</title>
<link rel="canonical" href="https://ferry.test/island"></head><body>
<nav><a href="/">Home</a> <a href="/subscribe">Subscribe to our newsletter</a></nav>
<article><h1>Island ferry</h1><p>{FIRST} The crossing takes forty minutes.</p>
<p>{SECOND} Check the board at the harbor before you travel.</p>
<p>{THIRD} The café on deck serves tea and sandwiches.</p></article>
<footer>Copyright 2026 Ferry Times</footer></body></html>"""


def document(html: str = PAGE) -> Document:
    body = html.encode()
    snapshot = Snapshot(
        id=new_id(),
        kind="page",
        request_url="https://ferry.test/island",
        final_url="https://ferry.test/island",
        redirects=[],
        status=200,
        headers=[],
        content_type="text/html; charset=utf-8",
        fetched_at=datetime(2026, 11, 30, tzinfo=UTC),
        tier=FetchTier.HTTP,
        request_class=RequestClass.USER_INITIATED,
        decision_id=None,
        body_sha256=hashlib.sha256(body).hexdigest(),
        body_size=len(body),
    )
    return build_document(snapshot, body)


def case(page_type: str = "news", case_id: str = "news-ferry") -> Case:
    return Case.model_validate(
        {
            "id": case_id,
            "url": "https://ferry.test/island",
            "page_type": page_type,
            "operations": ["fetch"],
            "language": "en",
            "license": "unknown",
            "redistributable": False,
            "fixture": f"eval/fixtures/local/{case_id}/",
        }
    )


def gold(**overrides: object) -> Gold:
    fields: dict[str, object] = {
        "case_id": "news-ferry",
        "main_content": MainContent(
            must_include=[FIRST, SECOND, "A sentence the extractor lost."],
            must_exclude=["Subscribe to our newsletter", THIRD],
        ),
        "metadata": GoldMetadata(title="Island ferry", language="en"),
    }
    fields.update(overrides)
    return Gold.model_validate(fields)


def test_inclusion_recall_counts_sentences_found_through_markdown() -> None:
    score = score_fetch(case(), gold(), Outcome("document", document()))
    assert (score.included, score.include_total) == (2, 3)
    assert score.missing_includes == ["A sentence the extractor lost."]


def test_exclusion_precision_counts_snippets_absent() -> None:
    score = score_fetch(case(), gold(), Outcome("document", document()))
    assert (score.excluded, score.exclude_total) == (1, 2)
    assert score.present_excludes == [THIRD]


def test_metadata_compares_only_stated_fields() -> None:
    score = score_fetch(case(), gold(), Outcome("document", document()))
    assert score.metadata == {"title": True, "language": True}
    stated = gold(
        metadata=GoldMetadata(
            title="Island ferry",
            published="2025-06-15",
            authors=["Nobody"],
            canonical_url="https://ferry.test/island",
        )
    )
    score = score_fetch(case(), stated, Outcome("document", document()))
    assert score.metadata == {
        "title": True,
        "published": False,
        "authors": False,
        "canonical_url": True,
    }


def test_outcome_requires_the_expected_access_state() -> None:
    assert score_fetch(case(), gold(), Outcome("document", document())).outcome_ok
    stripped = gold(expected=Expected(access=Access.PAYWALL_STRIPPED))
    assert not score_fetch(case(), stripped, Outcome("document", document())).outcome_ok


def test_denied_outcome_matches_expected_denial() -> None:
    denied = gold(
        main_content=MainContent(),
        expected=Expected(outcome="denied", access=None, deny_reason=DenyReason.AI_SIGNAL),
    )
    ok = score_fetch(case(), denied, Outcome("denied", deny_reason=DenyReason.AI_SIGNAL))
    assert ok.outcome_ok
    assert (ok.included, ok.include_total) == (0, 0)
    wrong_reason = Outcome("denied", deny_reason=DenyReason.ROBOTS_DISALLOW)
    assert not score_fetch(case(), denied, wrong_reason).outcome_ok
    assert not score_fetch(
        case(), gold(), Outcome("denied", deny_reason=DenyReason.AI_SIGNAL)
    ).outcome_ok
    missing = score_fetch(case(), gold(), Outcome("failed", detail="timeout"))
    assert missing.metadata == {"title": False, "language": False}


def test_forbidden_text_in_structured_data_is_found() -> None:
    leaked = document().model_copy(
        update={"structured_data": StructuredData(jsonld=[{"articleBody": "SECRET-TEXT here"}])}
    )
    guarded = gold(expected=Expected(forbidden=["SECRET-TEXT", "never anywhere"]))
    score = score_fetch(case(), guarded, Outcome("document", leaked))
    assert score.forbidden_found == ["SECRET-TEXT"]


def make_score(page_type: str, status: str, included: int, outcome_ok: bool = True) -> FetchScore:
    return FetchScore(
        case_id=f"{page_type}-{status}-{included}",
        page_type=page_type,
        gold_status=status,
        outcome_ok=outcome_ok,
        included=included,
        include_total=4,
        excluded=2,
        exclude_total=2,
        metadata={"title": True, "language": False},
        forbidden_found=[],
        missing_includes=[],
        present_excludes=[],
    )


def test_aggregate_excludes_disputed_and_filters_by_status() -> None:
    scores = [
        make_score("news", "draft", 4),
        make_score("news", "human-verified", 2, outcome_ok=False),
        make_score("wikipedia", "disputed", 0),
    ]
    every = aggregate(scores, statuses={"draft", "human-verified", "disputed"})
    assert list(every) == ["news", "all"]
    assert every["news"].cases == 2
    assert every["news"].inclusion_recall == pytest.approx(6 / 8)
    assert every["news"].exclusion_precision == 1.0
    assert every["news"].metadata_accuracy == 0.5
    assert every["news"].outcome_accuracy == 0.5
    verified = aggregate(scores, statuses={"human-verified"})
    assert verified["all"].cases == 1
    assert verified["all"].inclusion_recall == 0.5
    assert aggregate([], statuses={"draft"}) == {}


def test_a_reduced_precision_date_matches_by_prefix() -> None:
    dated = document().model_copy(update={"published": "2023-07-01"})
    month = gold(metadata=GoldMetadata(published="2023-07"))
    assert score_fetch(case(), month, Outcome("document", dated)).metadata == {"published": True}
    other = gold(metadata=GoldMetadata(published="2023-08"))
    assert score_fetch(case(), other, Outcome("document", dated)).metadata == {"published": False}


def test_dates_the_page_does_not_state_are_counted() -> None:
    dated = document().model_copy(update={"published": "2024-01-01", "modified": None})
    score = score_fetch(case(), gold(), Outcome("document", dated))
    assert score.unstated_dates == ["published"]
    stated = gold(metadata=GoldMetadata(published="2024-01-01"))
    assert score_fetch(case(), stated, Outcome("document", dated)).unstated_dates == []
    agg = aggregate(
        [score, score_fetch(case(), stated, Outcome("document", dated))], statuses={"draft"}
    )
    assert agg["all"].unstated_dates == 1


def test_inclusion_ignores_whitespace_at_inline_boundaries() -> None:
    spaced = document().model_copy(update={"markdown": "Show HN: a card ( gh-stats.com )\n\nTerms"})
    joined = gold(
        main_content=MainContent(
            must_include=["Show HN: a card (gh-stats.com)"], must_exclude=["Terms"]
        )
    )
    score = score_fetch(case(), joined, Outcome("document", spaced))
    assert (score.included, score.excluded) == (1, 0)


def test_forbidden_text_anywhere_in_the_document_is_found() -> None:
    from smart_crawler.domain import Outlink

    leaked = document().model_copy(
        update={"outlinks": [Outlink(url="https://ferry.test/x", text="SECRET-TEXT in a link")]}
    )
    guarded = gold(expected=Expected(forbidden=["SECRET-TEXT"]))
    assert score_fetch(case(), guarded, Outcome("document", leaked)).forbidden_found == [
        "SECRET-TEXT"
    ]
