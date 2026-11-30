"""Domain model: the types every other package speaks."""

from smart_crawler.domain.ids import document_id, new_id
from smart_crawler.domain.models import (
    Access,
    AiSignals,
    Block,
    BlockKind,
    DenyReason,
    Document,
    FetchTier,
    Outlink,
    PolicyDecision,
    Redirect,
    RequestClass,
    RobotsStatus,
    RobotsVerdict,
    Snapshot,
    StructuredData,
)
from smart_crawler.domain.urls import InvalidUrl, host_of, normalize_url, origin, robots_url

__all__ = [
    "Access",
    "AiSignals",
    "Block",
    "BlockKind",
    "DenyReason",
    "Document",
    "FetchTier",
    "InvalidUrl",
    "Outlink",
    "PolicyDecision",
    "Redirect",
    "RequestClass",
    "RobotsStatus",
    "RobotsVerdict",
    "Snapshot",
    "StructuredData",
    "document_id",
    "host_of",
    "new_id",
    "normalize_url",
    "origin",
    "robots_url",
]
