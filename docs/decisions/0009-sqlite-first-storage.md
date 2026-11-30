# 0009. SQLite-first storage behind repositories

## Status

Accepted (2026-11-30). Proposed in design, approved by project owner.

## Context

The system starts as a local-first, single-process library and CLI ([design §2](../design/2026-11-30-v1-platform-design.md#2-goals-non-goals-anti-goals-constraints)). It must never lose committed data on a crash, and it stores two kinds of things: structured metadata (snapshots, documents, evidence, records, frontier, jobs, the cost ledger) and raw bytes (fetched pages and documents). A distributed deployment is a non-goal for now, but should not require rewriting the domain later.

## Decision

- **Metadata** lives in SQLite in WAL mode, accessed only through repository interfaces, with versioned SQL migrations.
- **Raw bytes** live in a content-addressed blob directory (path derived from the SHA-256), compressed.
- **Lexical search** uses SQLite FTS5; vector search is added with the optional local-model tier.
- **Phase 6** may move metadata to Postgres and blobs to object storage, behind the same repository interfaces.

## Consequences

- Zero-operations storage that is easy to back up and inspect, with transactional durability for every stage.
- SQLite allows one writer at a time, which suits one process; heavy concurrent writing waits for Phase 6.
- Repositories add a thin layer of indirection, which is the price of a later migration being mechanical.

## Alternatives considered

- **Postgres from day one:** more capable, but operational overhead before any workload needs it.
- **Files only (as in v0's JSON outputs):** no transactions, queries or durability guarantees.
