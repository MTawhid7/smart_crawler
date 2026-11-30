"""The independent provenance checker (methodology: "a bug in the verifier cannot certify itself").

It re-derives every link of a document's provenance chain from the raw SQLite
rows and blob files, with its own code: only the standard library, nothing
from Smart Crawler's storage or domain packages and no pydantic models. What it
shares with the Store is the on-disk layout, which is the thing being checked.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

DATABASE = "smart_crawler.db"
BLOBS = "blobs"


def _row(conn: sqlite3.Connection, table: str, row_id: str) -> dict[str, Any] | None:
    found = conn.execute(f"SELECT json FROM {table} WHERE id = ?", (row_id,)).fetchone()
    return json.loads(found[0]) if found else None


def _when(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _check_blob(data_dir: Path, sha256: str) -> str | None:
    path = data_dir / BLOBS / sha256[:2] / sha256[2:4] / f"{sha256}.gz"
    if not path.is_file():
        return f"blob {sha256} is missing"
    try:
        content = gzip.decompress(path.read_bytes())
    except (OSError, EOFError) as exc:
        return f"blob {sha256} cannot be read: {exc}"
    if hashlib.sha256(content).hexdigest() != sha256:
        return f"blob {sha256} does not hash to its name"
    return None


def _check_document(conn: sqlite3.Connection, data_dir: Path, document_id: str) -> list[str]:
    document = _row(conn, "documents", document_id)
    if document is None:
        return ["no document row"]
    problems: list[str] = []
    snapshot_id = document.get("snapshot_id", "")
    expected_id = hashlib.sha256(
        f"{snapshot_id}\n{document.get('processor_version', '')}".encode()
    ).hexdigest()[:32]
    if document.get("id") != document_id or document_id != expected_id:
        problems.append("document id does not derive from its snapshot and processor version")
    snapshot = _row(conn, "snapshots", snapshot_id)
    if snapshot is None:
        return [*problems, f"snapshot {snapshot_id} is missing"]
    sha256 = snapshot.get("body_sha256", "")
    if document.get("body_sha256") != sha256:
        problems.append("document and snapshot name different bodies")
    blob_problem = _check_blob(data_dir, sha256)
    if blob_problem:
        problems.append(blob_problem)
    if document.get("url") != snapshot.get("final_url"):
        problems.append("document URL is not the snapshot's final URL")
    decision_id = snapshot.get("decision_id")
    decision = _row(conn, "policy_decisions", decision_id) if decision_id else None
    if decision is None or not decision.get("allowed"):
        problems.append(
            f"snapshot {snapshot_id} names a missing decision or not an allowed decision"
        )
        return problems
    if decision.get("url") != snapshot.get("final_url"):
        problems.append("the allowing decision is for a different URL than the snapshot's")
    if _when(decision["decided_at"]) > _when(snapshot["fetched_at"]):
        problems.append("the allowing decision was taken after the fetch")
    return problems


def check_provenance(data_dir: Path, document_ids: list[str]) -> list[str]:
    """Problems with the provenance chain of each document (empty = every chain holds)."""
    conn = sqlite3.connect(f"file:{data_dir / DATABASE}?mode=ro", uri=True)
    try:
        return [
            f"{document_id}: {problem}"
            for document_id in document_ids
            for problem in _check_document(conn, data_dir, document_id)
        ]
    finally:
        conn.close()
