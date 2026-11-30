"""The Store: policy decisions, snapshots and documents in SQLite, bodies as blobs.

SQLite calls run in a worker thread behind a lock, so the event loop never
blocks on disk. Every write is a single statement in autocommit mode, so a
record is either fully stored or not at all. A snapshot's blob is written
before its row: a crash in between leaves an unreferenced blob, never a row
whose bytes are missing.
"""

from __future__ import annotations

import asyncio
import hashlib
import sqlite3
import threading
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

from smart_crawler.domain import Document, PolicyDecision, RequestClass, Snapshot, host_of
from smart_crawler.storage.blobs import BlobStore
from smart_crawler.storage.schema import MIGRATIONS

T = TypeVar("T")

DATABASE_NAME = "smart_crawler.db"
BLOB_DIR_NAME = "blobs"


def open_database(path: Path) -> sqlite3.Connection:
    """Open (creating if needed) and migrate the SQLite database at path."""
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=5000")
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    for number, script in enumerate(MIGRATIONS[version:], start=version + 1):
        conn.executescript(f"BEGIN;\n{script}\nPRAGMA user_version = {number};\nCOMMIT;")
    return conn


class Store:
    def __init__(self, conn: sqlite3.Connection, blobs: BlobStore) -> None:
        self._conn = conn
        self._blobs = blobs
        self._lock = threading.Lock()

    @classmethod
    def open(cls, data_dir: Path) -> Store:
        data_dir.mkdir(parents=True, exist_ok=True)
        return cls(open_database(data_dir / DATABASE_NAME), BlobStore(data_dir / BLOB_DIR_NAME))

    async def _run(self, work: Callable[[], T]) -> T:
        def locked() -> T:
            with self._lock:
                return work()

        return await asyncio.to_thread(locked)

    def _fetch_json(self, table: str, record_id: str) -> str:
        row = self._conn.execute(f"SELECT json FROM {table} WHERE id = ?", (record_id,)).fetchone()
        if row is None:
            raise KeyError(record_id)
        return str(row[0])

    async def save_decision(self, decision: PolicyDecision) -> None:
        try:
            host: str | None = host_of(decision.url)
        except ValueError:
            host = None

        def work() -> None:
            self._conn.execute(
                "INSERT INTO policy_decisions (id, decided_at, url, allowed, reason, json,"
                " host, decided_ts, requested_class, hop) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    decision.id,
                    decision.decided_at.isoformat(),
                    decision.url,
                    int(decision.allowed),
                    decision.reason.value if decision.reason else None,
                    decision.model_dump_json(),
                    host,
                    decision.decided_at.timestamp(),
                    decision.requested_class.value,
                    int(decision.hop),
                ),
            )

        await self._run(work)

    async def count_user_requests(self, host: str, since_ts: float) -> int:
        """User-initiated requests (not redirect hops) to a host decided after since_ts."""

        def work() -> int:
            row = self._conn.execute(
                "SELECT COUNT(*) FROM policy_decisions WHERE host = ? AND decided_ts > ?"
                " AND requested_class = ? AND hop = 0",
                (host, since_ts, RequestClass.USER_INITIATED.value),
            ).fetchone()
            return int(row[0])

        return await self._run(work)

    async def last_admission(self, host: str) -> float | None:
        """When the latest allowed request to a host started (seconds since the epoch)."""

        def work() -> float | None:
            row = self._conn.execute(
                "SELECT MAX(decided_ts) FROM policy_decisions WHERE host = ? AND allowed = 1",
                (host,),
            ).fetchone()
            return None if row[0] is None else float(row[0])

        return await self._run(work)

    async def get_decision(self, decision_id: str) -> PolicyDecision:
        raw = await self._run(lambda: self._fetch_json("policy_decisions", decision_id))
        return PolicyDecision.model_validate_json(raw)

    async def save_snapshot(self, snapshot: Snapshot, body: bytes) -> None:
        if hashlib.sha256(body).hexdigest() != snapshot.body_sha256:
            raise ValueError(f"body does not match snapshot {snapshot.id}'s body_sha256")

        def work() -> None:
            self._blobs.put(body)
            self._conn.execute(
                "INSERT INTO snapshots (id, kind, final_url, fetched_at, body_sha256,"
                " decision_id, json) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    snapshot.id,
                    snapshot.kind,
                    snapshot.final_url,
                    snapshot.fetched_at.isoformat(),
                    snapshot.body_sha256,
                    snapshot.decision_id,
                    snapshot.model_dump_json(),
                ),
            )

        await self._run(work)

    async def get_snapshot(self, snapshot_id: str) -> Snapshot:
        raw = await self._run(lambda: self._fetch_json("snapshots", snapshot_id))
        return Snapshot.model_validate_json(raw)

    async def read_body(self, snapshot: Snapshot) -> bytes:
        return await self._run(lambda: self._blobs.get(snapshot.body_sha256))

    async def save_document(self, document: Document) -> None:
        def work() -> None:
            self._conn.execute(
                "INSERT INTO documents (id, snapshot_id, canonical_url, processor_version, json)"
                " VALUES (?, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET"
                " canonical_url = excluded.canonical_url, json = excluded.json",
                (
                    document.id,
                    document.snapshot_id,
                    document.canonical_url,
                    document.processor_version,
                    document.model_dump_json(),
                ),
            )

        await self._run(work)

    async def get_document(self, document_id: str) -> Document:
        raw = await self._run(lambda: self._fetch_json("documents", document_id))
        return Document.model_validate_json(raw)

    async def close(self) -> None:
        await self._run(self._conn.close)
