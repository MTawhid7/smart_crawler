"""Identifiers for records Smart Crawler creates."""

from __future__ import annotations

import hashlib
import secrets
import time


def new_id() -> str:
    """Return a 26-hex-character id that sorts by creation time.

    The first 12 characters are the Unix time in milliseconds; the remaining 14
    are random, so ids created in the same millisecond are still unique.
    """
    return f"{time.time_ns() // 1_000_000:012x}{secrets.token_hex(7)}"


def document_id(snapshot_id: str, processor_version: str) -> str:
    """Return the id of the document a processor version derives from a snapshot.

    Deterministic, so re-processing a snapshot with the same processor yields
    the same document instead of a duplicate.
    """
    digest = hashlib.sha256(f"{snapshot_id}\n{processor_version}".encode()).hexdigest()
    return digest[:32]
