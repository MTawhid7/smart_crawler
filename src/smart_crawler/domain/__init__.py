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

__all__ = [
    "Access",
    "AiSignals",
    "Block",
    "BlockKind",
    "DenyReason",
    "Document",
    "FetchTier",
    "Outlink",
    "PolicyDecision",
    "Redirect",
    "RequestClass",
    "RobotsStatus",
    "RobotsVerdict",
    "Snapshot",
    "StructuredData",
    "document_id",
    "new_id",
]
