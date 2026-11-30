"""The evaluation corpus: one Case per page, listed in eval/corpus/manifest.yaml."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

PageType = Literal[
    "news",
    "documentation",
    "spa",
    "listing",
    "product",
    "forum",
    "wikipedia",
    "government",
    "pdf",
    "long-form",
    "robots",
    "challenge",
    "paywall",
    "non-english",
]
Operation = Literal["fetch", "extract", "research", "ingest", "watch"]

# The corpus table in docs/evaluation/corpus.md.
COMPOSITION: dict[PageType, int] = {
    "news": 5,
    "documentation": 5,
    "spa": 4,
    "listing": 5,
    "product": 4,
    "forum": 3,
    "wikipedia": 4,
    "government": 4,
    "pdf": 4,
    "long-form": 3,
    "robots": 2,
    "challenge": 1,
    "paywall": 2,
    "non-english": 2,
}

PUBLIC_FIXTURES = "eval/fixtures/public"
LOCAL_FIXTURES = "eval/fixtures/local"


class Case(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    url: str
    page_type: PageType
    operations: list[Operation]
    language: str
    license: str  # an SPDX id, "public-domain" or "unknown"
    redistributable: bool
    synthetic: bool = False
    fixture: str
    recorded_at: datetime | None = None
    gold: str | None = None
    attribution: str = ""
    notes: str = ""

    @model_validator(mode="after")
    def _fixture_matches_licensing(self) -> Case:
        base = PUBLIC_FIXTURES if self.redistributable else LOCAL_FIXTURES
        expected = f"{base}/{self.id}/"
        if self.fixture != expected:
            raise ValueError(f"case {self.id}: fixture must be {expected!r}, not {self.fixture!r}")
        return self


def load_manifest(path: Path) -> list[Case]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    return [Case.model_validate(item) for item in data]


def save_manifest(path: Path, cases: list[Case]) -> None:
    """Rewrite the whole manifest. Comments are not kept: notes belong in a case's `notes`."""
    data = [case.model_dump(mode="json") for case in cases]
    text = yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=100)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
