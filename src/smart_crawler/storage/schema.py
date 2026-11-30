"""SQLite schema migrations. MIGRATIONS[i] moves the database to user_version i + 1.

Append new migrations; never edit one that has shipped.
"""

MIGRATIONS: tuple[str, ...] = (
    """
    CREATE TABLE policy_decisions (
        id TEXT PRIMARY KEY,
        decided_at TEXT NOT NULL,
        url TEXT NOT NULL,
        allowed INTEGER NOT NULL,
        reason TEXT,
        json TEXT NOT NULL
    );
    CREATE TABLE snapshots (
        id TEXT PRIMARY KEY,
        kind TEXT NOT NULL,
        final_url TEXT NOT NULL,
        fetched_at TEXT NOT NULL,
        body_sha256 TEXT NOT NULL,
        decision_id TEXT REFERENCES policy_decisions(id),
        json TEXT NOT NULL
    );
    CREATE INDEX snapshots_by_url ON snapshots(final_url, fetched_at);
    CREATE TABLE documents (
        id TEXT PRIMARY KEY,
        snapshot_id TEXT NOT NULL REFERENCES snapshots(id),
        canonical_url TEXT,
        processor_version TEXT NOT NULL,
        json TEXT NOT NULL
    );
    """,
    # 2: per-host history, so the loophole guard and rate limits hold across processes.
    """
    ALTER TABLE policy_decisions ADD COLUMN host TEXT;
    ALTER TABLE policy_decisions ADD COLUMN decided_ts REAL;
    ALTER TABLE policy_decisions ADD COLUMN requested_class TEXT;
    ALTER TABLE policy_decisions ADD COLUMN hop INTEGER NOT NULL DEFAULT 0;
    CREATE INDEX policy_decisions_by_host ON policy_decisions(host, decided_ts);
    """,
)
