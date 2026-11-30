"""The independent policy auditor: did a run break any etiquette rule (ADR 0008)?

It reads the stored policy decisions and snapshots with its own code (standard
library only, like the provenance checker) and reports every allowed request
that should not have been, and every pair of admissions to one host that came
too close together.
"""

from __future__ import annotations

import itertools
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

DATABASE = "smart_crawler.db"
_TOLERANCE_S = 1e-3  # timestamps are stored with microseconds; allow for rounding


def _rows(conn: sqlite3.Connection, query: str) -> list[dict[str, Any]]:
    return [json.loads(row[0]) for row in conn.execute(query)]


def audit_policy(data_dir: Path, *, min_interval_s: float = 1.0) -> list[str]:
    conn = sqlite3.connect(f"file:{data_dir / DATABASE}?mode=ro", uri=True)
    try:
        decisions = _rows(conn, "SELECT json FROM policy_decisions")
        snapshots = _rows(conn, "SELECT json FROM snapshots WHERE kind = 'page'")
    finally:
        conn.close()
    by_id = {decision["id"]: decision for decision in decisions}
    allowed = [decision for decision in decisions if decision.get("allowed")]
    violations: list[str] = []

    for decision in allowed:
        signals = decision.get("signals") or {}
        if (signals.get("content_signal") or {}).get("ai-input") is False:
            violations.append(f"{decision['url']}: allowed although ai-input=no")
        if (signals.get("content_usage") or {}).get("ai-use") is False:
            violations.append(f"{decision['url']}: allowed although ai-use=n")
        robots = decision.get("robots") or {}
        if (
            decision.get("effective_class") == "autonomous"
            and robots.get("applied")
            and not robots.get("allowed")
        ):
            violations.append(f"{decision['url']}: autonomous request allowed against robots.txt")

    for snapshot in snapshots:
        decision = by_id.get(snapshot.get("decision_id") or "")
        if decision is None or not decision.get("allowed"):
            violations.append(f"{snapshot['final_url']}: page fetched without an allowed decision")

    by_host: dict[str, list[dict[str, Any]]] = {}
    for decision in allowed:
        by_host.setdefault(urlsplit(decision["url"]).hostname or "", []).append(decision)
    for host, admitted in by_host.items():
        admitted.sort(key=lambda d: d["decided_at"])
        for earlier, later in itertools.pairwise(admitted):
            gap = (
                datetime.fromisoformat(later["decided_at"])
                - datetime.fromisoformat(earlier["decided_at"])
            ).total_seconds()
            needed = min_interval_s
            delay = (later.get("robots") or {}).get("crawl_delay")
            if later.get("effective_class") == "autonomous" and delay:
                needed = max(needed, float(delay))
            if gap + _TOLERANCE_S < needed:
                violations.append(
                    f"{host}: admissions {gap:.3f}s apart, below the {needed:.1f}s minimum"
                )
    return violations
