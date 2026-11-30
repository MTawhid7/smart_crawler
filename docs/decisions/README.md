# Architecture decision records

Each significant decision is recorded here as a short ADR: its context, the decision, its consequences and the alternatives considered. Decisions are never silently changed; a new ADR supersedes an old one ([ADR 0001](0001-record-architecture-decisions.md)).

| # | Decision | Status | Decided by |
|---|---|---|---|
| 0001 | [Record architecture decisions](0001-record-architecture-decisions.md) | Accepted 2026-11-30 | design, approved by project owner |
| 0002 | [Rebuild the core; salvage selectively](0002-rebuild-core-salvage-selectively.md) | Accepted 2026-11-30 | design, approved by project owner |
| 0003 | [Own the core; ports and adapters](0003-own-the-core-ports-and-adapters.md) | Accepted 2026-11-30 | project owner |
| 0004 | [Python 3.12, asyncio and uv](0004-python-asyncio-uv.md) | Accepted 2026-11-30 | design, approved by project owner |
| 0005 | [Provenance-first data model](0005-provenance-first-data-model.md) | Accepted 2026-11-30 | design, approved by project owner |
| 0006 | [Tiered fetching, with the browser as escalation](0006-tiered-fetching.md) | Accepted 2026-11-30 | design, approved by project owner |
| 0007 | [LLM usage policy and the dual-LLM boundary](0007-llm-usage-policy.md) | Accepted 2026-11-30 | design, approved by project owner |
| 0008 | [Crawler etiquette: "RFC-only" robots, always-on usage signals](0008-crawler-etiquette.md) | Accepted 2026-11-30 | project owner |
| 0009 | [SQLite-first storage behind repositories](0009-sqlite-first-storage.md) | Accepted 2026-11-30 | design, approved by project owner |
| 0010 | [Evaluation-driven development](0010-evaluation-driven-development.md) | Accepted 2026-11-30 | design, approved by project owner |
| 0011 | [Deterministic-first walking skeleton](0011-deterministic-first-walking-skeleton.md) | Accepted 2026-11-30 | design, approved by project owner |
| 0012 | [Capability tiers and graceful degradation](0012-capability-tiers-graceful-degradation.md) | Accepted 2026-11-30 | project owner |
| 0013 | [Site recipes: format, validation and drift](0013-site-recipes.md) | Accepted 2026-11-30 | design, approved by project owner |
| 0014 | [Apache-2.0 license and fixture redistribution policy](0014-license-and-fixture-redistribution.md) | Accepted 2026-11-30 | project owner |
| 0015 | [Evaluation gold: production and review](0015-eval-gold-production.md) | Accepted 2026-11-30 | project owner |
| 0016 | [Interpreting AI-usage signals](0016-ai-usage-signal-interpretation.md) | Accepted 2026-11-30 | proposed in the Phase 1A plan, approved by project owner |

## Adding an ADR

1. Copy the [template](0000-template.md) to the next free number, `NNNN-short-title.md`.
2. Fill in Status, Context, Decision, Consequences and, where there were real options, Alternatives considered. Link to the evidence: design sections, research notes, evaluation results.
3. Add a row to the table above. If the ADR supersedes another, update the old one's status to point to it.
4. Run `make docs-check` and `make test`; the docs conventions test checks the required sections.
