"""Scoring `fetch` output against gold (methodology: metrics per operation)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from smart_crawler.domain import DenyReason, Document, InvalidUrl, normalize_url
from smart_crawler.evaluation.corpus import Case
from smart_crawler.evaluation.gold import Gold, GoldMetadata
from smart_crawler.evaluation.text import Haystack, compact_key, found_in


@dataclass(frozen=True)
class Outcome:
    """What one fetch produced: a document, a policy denial, or a failure."""

    result: Literal["document", "denied", "failed"]
    document: Document | None = None
    deny_reason: DenyReason | None = None
    detail: str = ""


@dataclass(frozen=True)
class FetchScore:
    case_id: str
    page_type: str
    gold_status: str
    outcome_ok: bool
    included: int
    include_total: int
    excluded: int  # must_exclude snippets absent from the output
    exclude_total: int
    metadata: dict[str, bool]
    forbidden_found: list[str]
    missing_includes: list[str] = field(default_factory=list)
    present_excludes: list[str] = field(default_factory=list)
    # Dates the pipeline set although the page states none (gold leaves them empty).
    unstated_dates: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Aggregate:
    cases: int
    inclusion_recall: float | None  # micro-averaged over sentences
    exclusion_precision: float | None  # micro-averaged over snippets
    metadata_accuracy: float | None  # micro-averaged over stated fields
    outcome_accuracy: float
    unstated_dates: int = 0  # cases with at least one date the page does not state


def _url_key(url: str) -> str:
    try:
        return normalize_url(url)
    except InvalidUrl:
        return url.strip()


def _metadata(gold: GoldMetadata, document: Document | None) -> dict[str, bool]:
    results: dict[str, bool] = {}
    if gold.title is not None:
        results["title"] = bool(
            document and document.title and compact_key(document.title) == compact_key(gold.title)
        )
    for name in ("published", "modified"):
        stated: str | None = getattr(gold, name)
        if stated is not None:
            value: str | None = getattr(document, name) if document else None
            day = stated[:10]  # a reduced-precision date (2023-07) matches by prefix
            results[name] = value is not None and value[: len(day)] == day
    if gold.authors:
        found = {a.casefold().strip() for a in document.authors} if document else set()
        results["authors"] = found == {a.casefold().strip() for a in gold.authors}
    if gold.language is not None:
        language = (document.language or "") if document else ""
        results["language"] = bool(language) and (
            language.split("-")[0].casefold() == gold.language.split("-")[0].casefold()
        )
    if gold.canonical_url is not None:
        canonical = document.canonical_url if document else None
        results["canonical_url"] = bool(canonical) and _url_key(canonical or "") == _url_key(
            gold.canonical_url
        )
    return results


def _strings(document: Document) -> list[str]:
    found: list[str] = []
    stack: list[object] = [document.model_dump(mode="json")]
    while stack:
        item = stack.pop()
        if isinstance(item, str):
            found.append(item)
        elif isinstance(item, dict):
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)
    return found


def score_fetch(case: Case, gold: Gold, outcome: Outcome) -> FetchScore:
    expected = gold.expected
    document = outcome.document if outcome.result == "document" else None
    outcome_ok = outcome.result == expected.outcome
    if outcome_ok and expected.outcome == "document":
        outcome_ok = document is not None and document.access == expected.access
    if outcome_ok and expected.outcome == "denied" and expected.deny_reason is not None:
        outcome_ok = outcome.deny_reason == expected.deny_reason

    text = Haystack(document.markdown if document else "")
    # Forbidden text is searched in every string the document carries (markdown, title,
    # outlinks, structured data, ...): the paywall rule covers all of them.
    everything = [Haystack(value) for value in _strings(document)] if document else []
    includes = gold.main_content.must_include
    excludes = gold.main_content.must_exclude
    missing = [q for q in includes if not found_in(text, q)]
    present = [q for q in excludes if found_in(text, q)]
    forbidden = [q for q in expected.forbidden if any(found_in(h, q) for h in everything)]
    return FetchScore(
        case_id=case.id,
        page_type=case.page_type,
        gold_status=gold.review.status,
        outcome_ok=outcome_ok,
        included=len(includes) - len(missing),
        include_total=len(includes),
        excluded=len(excludes) - len(present),
        exclude_total=len(excludes),
        metadata=_metadata(gold.metadata, document),
        forbidden_found=forbidden,
        missing_includes=missing,
        present_excludes=present,
        unstated_dates=[
            name
            for name in ("published", "modified")
            if document is not None
            and getattr(gold.metadata, name) is None
            and getattr(document, name)
        ],
    )


def _ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def _aggregate(scores: list[FetchScore]) -> Aggregate:
    fields = [ok for score in scores for ok in score.metadata.values()]
    return Aggregate(
        cases=len(scores),
        inclusion_recall=_ratio(
            sum(s.included for s in scores), sum(s.include_total for s in scores)
        ),
        exclusion_precision=_ratio(
            sum(s.excluded for s in scores), sum(s.exclude_total for s in scores)
        ),
        metadata_accuracy=_ratio(sum(fields), len(fields)),
        outcome_accuracy=sum(s.outcome_ok for s in scores) / len(scores),
        unstated_dates=sum(bool(s.unstated_dates) for s in scores),
    )


def aggregate(scores: list[FetchScore], *, statuses: set[str]) -> dict[str, Aggregate]:
    """Aggregates per page type and over "all"; disputed gold never counts."""
    kept = [s for s in scores if s.gold_status in statuses and s.gold_status != "disputed"]
    if not kept:
        return {}
    groups: dict[str, list[FetchScore]] = {}
    for score in kept:
        groups.setdefault(score.page_type, []).append(score)
    result = {page_type: _aggregate(groups[page_type]) for page_type in sorted(groups)}
    result["all"] = _aggregate(kept)
    return result
