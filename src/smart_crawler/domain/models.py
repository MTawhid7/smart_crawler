"""The provenance-first domain model (ADR 0005, design §5.4).

A Snapshot records one fetch exactly as it happened; a PolicyDecision records
why a request was or was not made; a Document is what processing derived from
a snapshot. Every model is immutable.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class RequestClass(StrEnum):
    USER_INITIATED = "user-initiated"
    AUTONOMOUS = "autonomous"


class FetchTier(StrEnum):
    HTTP = "http"


class Access(StrEnum):
    OPEN = "open"
    PAYWALL_STRIPPED = "paywall-stripped"
    PAYWALL_WITHHELD = "paywall-withheld"
    AI_USE_WITHHELD = "ai-use-withheld"
    BLOCKED = "blocked"
    HTTP_ERROR = "http-error"
    UNSUPPORTED = "unsupported"


class BlockKind(StrEnum):
    HEADING = "heading"
    PARAGRAPH = "paragraph"
    LIST = "list"
    TABLE = "table"
    CODE = "code"
    QUOTE = "quote"


class RobotsStatus(StrEnum):
    PARSED = "parsed"
    UNAVAILABLE = "unavailable"
    UNREACHABLE = "unreachable"


class DenyReason(StrEnum):
    ROBOTS_DISALLOW = "robots-disallow"
    ROBOTS_UNREACHABLE = "robots-unreachable"
    AI_SIGNAL = "ai-signal"
    CRAWL_DELAY_TOO_LONG = "crawl-delay-too-long"
    UNSAFE_TARGET = "unsafe-target"


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class AiSignals(_Model):
    """AI-usage preferences seen for a URL (ADR 0008; True = allowed, False = not)."""

    content_signal: dict[str, bool] = Field(default_factory=dict)
    content_usage: dict[str, bool] = Field(default_factory=dict)
    sources: list[str] = Field(default_factory=list)

    def denies_ai_input(self) -> bool:
        return (
            self.content_signal.get("ai-input") is False
            or self.content_usage.get("ai-use") is False
        )


class RobotsVerdict(_Model):
    robots_url: str
    status: RobotsStatus
    snapshot_id: str | None
    applied: bool  # robots rules were applied (autonomous requests only)
    allowed: bool
    crawl_delay: float | None


class PolicyDecision(_Model):
    """Why a request was or was not made.

    decided_at is when a denied request was refused, or when an allowed one was
    admitted (after its rate-limit wait): the start of the request.
    """

    id: str
    decided_at: datetime
    url: str
    requested_class: RequestClass
    effective_class: RequestClass
    allowed: bool
    reason: DenyReason | None
    detail: str = ""
    robots: RobotsVerdict | None
    signals: AiSignals
    hop: bool = False  # a redirect hop, continuing an earlier request


class Redirect(_Model):
    url: str
    status: int


class Snapshot(_Model):
    id: str
    kind: Literal["page", "robots"]
    request_url: str
    final_url: str
    redirects: list[Redirect]
    status: int
    headers: list[tuple[str, str]]
    content_type: str | None
    fetched_at: datetime
    tier: FetchTier
    request_class: RequestClass
    decision_id: str | None
    body_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    body_size: int
    truncated: bool = False


class Block(_Model):
    """A span of a document's Markdown: markdown[start:end] is the block."""

    kind: BlockKind
    start: int
    end: int
    level: int | None = None


class Outlink(_Model):
    url: str
    text: str
    rel: list[str] = Field(default_factory=list)


class StructuredData(_Model):
    jsonld: list[dict[str, Any]] = Field(default_factory=list)
    microdata: list[dict[str, Any]] = Field(default_factory=list)
    opengraph: list[dict[str, Any]] = Field(default_factory=list)


class Document(_Model):
    id: str
    snapshot_id: str
    body_sha256: str
    url: str
    canonical_url: str | None
    fetched_at: datetime
    content_type: str | None
    access: Access
    title: str | None
    authors: list[str]
    published: str | None
    modified: str | None
    language: str | None
    language_source: Literal["text", "html-lang"] | None
    markdown: str
    blocks: list[Block]
    outlinks: list[Outlink]
    structured_data: StructuredData
    warnings: list[str]
    processor_version: str

    @model_validator(mode="after")
    def _blocks_are_ordered_spans(self) -> Document:
        previous_end = 0
        for block in self.blocks:
            if not 0 <= block.start < block.end <= len(self.markdown):
                raise ValueError(
                    f"block {block.start}:{block.end} lies outside the markdown "
                    f"(length {len(self.markdown)})"
                )
            if block.start < previous_end:
                raise ValueError(f"block {block.start}:{block.end} overlaps the previous block")
            previous_end = block.end
        return self
