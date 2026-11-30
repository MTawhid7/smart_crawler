"""Gold data for one corpus case, and the verbatim checker (annotation guidelines)."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from smart_crawler.domain import Access, DenyReason
from smart_crawler.evaluation.text import Haystack, compact_key, found_in

GoldStatus = Literal["draft", "human-verified", "disputed"]
INCLUDE_RANGE = (3, 8)
MIN_QUOTE_CHARS = 4  # "1." matches anywhere; "Io" is a substring of many words
EXCLUDE_RANGE = (0, 5)  # guidelines ask for 2-5; a page with little boilerplate may have fewer
_CONTENT_ACCESS = {Access.OPEN, Access.PAYWALL_STRIPPED}


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class MainContent(_Model):
    must_include: list[str] = Field(default_factory=list)
    must_exclude: list[str] = Field(default_factory=list)


class GoldMetadata(_Model):
    """Only what the page states; a field the page does not state stays empty."""

    title: str | None = None
    published: str | None = None
    modified: str | None = None
    authors: list[str] = Field(default_factory=list)
    language: str | None = None
    canonical_url: str | None = None


class Expected(_Model):
    outcome: Literal["document", "denied", "failed"] = "document"
    access: Access | None = Access.OPEN
    deny_reason: DenyReason | None = None
    forbidden: list[str] = Field(default_factory=list)  # text that must never be extracted


class Review(_Model):
    """One review status per case; a disputed item is described in the note."""

    status: GoldStatus = "draft"
    reviewer: str | None = None
    reviewed_at: date | None = None
    note: str = ""


class Gold(_Model):
    case_id: str
    main_content: MainContent = Field(default_factory=MainContent)
    metadata: GoldMetadata = Field(default_factory=GoldMetadata)
    expected: Expected = Field(default_factory=Expected)
    review: Review = Field(default_factory=Review)


def load_gold(path: Path) -> Gold:
    return Gold.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def save_gold(path: Path, gold: Gold) -> None:
    data = gold.model_dump(mode="json")
    text = yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=100)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def check_gold(gold: Gold, paragraphs: list[str]) -> list[str]:
    """Problems with a gold file against its page's reference paragraphs (empty = valid)."""
    haystacks = [Haystack(paragraph) for paragraph in paragraphs]

    def found(quote: str) -> bool:  # within one paragraph
        return any(found_in(haystack, quote) for haystack in haystacks)

    content = gold.main_content
    problems = [f"must_include not found: {q!r}" for q in content.must_include if not found(q)]
    problems += [f"must_exclude not found: {q!r}" for q in content.must_exclude if not found(q)]
    problems += [f"forbidden not found: {q!r}" for q in gold.expected.forbidden if not found(q)]
    if gold.expected.outcome == "document" and gold.expected.access in _CONTENT_ACCESS:
        low, high = INCLUDE_RANGE
        if not low <= len(content.must_include) <= high:
            problems.append(f"{len(content.must_include)} must_include; need {low}-{high}")
        low, high = EXCLUDE_RANGE
        if not low <= len(content.must_exclude) <= high:
            problems.append(f"{len(content.must_exclude)} must_exclude; need {low}-{high}")
    for kind, quotes in (
        ("must_include", content.must_include),
        ("must_exclude", content.must_exclude),
    ):
        for quote in quotes:
            if len(compact_key(quote)) < MIN_QUOTE_CHARS:
                problems.append(f"{kind} {quote!r} is too short to identify anything")
    for exclude in content.must_exclude:
        for include in content.must_include:
            if found_in(Haystack(include), exclude):
                problems.append(f"must_exclude {exclude!r} occurs inside must_include {include!r}")
    return problems
