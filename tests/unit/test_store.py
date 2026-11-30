import hashlib
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest

from smart_crawler.domain import (
    Access,
    AiSignals,
    Document,
    FetchTier,
    PolicyDecision,
    RequestClass,
    Snapshot,
    StructuredData,
    document_id,
    new_id,
)
from smart_crawler.storage import MIGRATIONS, Store

BODY = b"<html><body><p>Hello</p></body></html>"
NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)


def make_decision() -> PolicyDecision:
    return PolicyDecision(
        id=new_id(),
        decided_at=NOW,
        url="https://site.test/",
        requested_class=RequestClass.USER_INITIATED,
        effective_class=RequestClass.USER_INITIATED,
        allowed=True,
        reason=None,
        robots=None,
        signals=AiSignals(),
    )


def make_snapshot(decision_id: str | None, body: bytes = BODY) -> Snapshot:
    return Snapshot(
        id=new_id(),
        kind="page",
        request_url="https://site.test/",
        final_url="https://site.test/",
        redirects=[],
        status=200,
        headers=[("content-type", "text/html")],
        content_type="text/html",
        fetched_at=NOW,
        tier=FetchTier.HTTP,
        request_class=RequestClass.USER_INITIATED,
        decision_id=decision_id,
        body_sha256=hashlib.sha256(body).hexdigest(),
        body_size=len(body),
    )


def make_document(snapshot: Snapshot) -> Document:
    return Document(
        id=document_id(snapshot.id, "html-v1"),
        snapshot_id=snapshot.id,
        body_sha256=snapshot.body_sha256,
        url=snapshot.final_url,
        canonical_url=None,
        fetched_at=snapshot.fetched_at,
        content_type=snapshot.content_type,
        access=Access.OPEN,
        title="Hello",
        authors=[],
        published=None,
        modified=None,
        language=None,
        language_source=None,
        markdown="Hello",
        blocks=[],
        outlinks=[],
        structured_data=StructuredData(),
        warnings=[],
        processor_version="html-v1",
    )


async def test_open_sets_wal_and_migrates(tmp_path: Path) -> None:
    store = Store.open(tmp_path)
    await store.close()
    conn = sqlite3.connect(tmp_path / "smart_crawler.db")
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert conn.execute("PRAGMA user_version").fetchone()[0] == len(MIGRATIONS)
    conn.close()


async def test_open_twice_is_idempotent(tmp_path: Path) -> None:
    await Store.open(tmp_path).close()
    store = Store.open(tmp_path)
    await store.close()


async def test_decision_snapshot_document_round_trip(tmp_path: Path) -> None:
    store = Store.open(tmp_path)
    decision = make_decision()
    snapshot = make_snapshot(decision.id)
    document = make_document(snapshot)
    await store.save_decision(decision)
    await store.save_snapshot(snapshot, BODY)
    await store.save_document(document)
    assert await store.get_decision(decision.id) == decision
    assert await store.get_snapshot(snapshot.id) == snapshot
    assert await store.read_body(snapshot) == BODY
    assert await store.get_document(document.id) == document
    await store.close()


async def test_snapshot_with_wrong_hash_is_rejected(tmp_path: Path) -> None:
    store = Store.open(tmp_path)
    snapshot = make_snapshot(None)
    with pytest.raises(ValueError):
        await store.save_snapshot(snapshot, b"different bytes")
    with pytest.raises(KeyError):
        await store.get_snapshot(snapshot.id)
    await store.close()


async def test_snapshot_requires_known_decision(tmp_path: Path) -> None:
    store = Store.open(tmp_path)
    with pytest.raises(sqlite3.IntegrityError):
        await store.save_snapshot(make_snapshot("unknown-decision"), BODY)
    await store.close()


async def test_saved_data_is_visible_to_a_second_store(tmp_path: Path) -> None:
    first = Store.open(tmp_path)
    decision = make_decision()
    snapshot = make_snapshot(decision.id)
    await first.save_decision(decision)
    await first.save_snapshot(snapshot, BODY)
    second = Store.open(tmp_path)  # the first is still open, as after a crash
    assert await second.get_snapshot(snapshot.id) == snapshot
    assert await second.read_body(snapshot) == BODY
    await second.close()
    await first.close()


async def test_save_document_twice_keeps_one_row(tmp_path: Path) -> None:
    store = Store.open(tmp_path)
    snapshot = make_snapshot(None)
    await store.save_snapshot(snapshot, BODY)
    document = make_document(snapshot)
    await store.save_document(document)
    await store.save_document(document)
    await store.close()
    conn = sqlite3.connect(tmp_path / "smart_crawler.db")
    assert conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 1
    conn.close()
