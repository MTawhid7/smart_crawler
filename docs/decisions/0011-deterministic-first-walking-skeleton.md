# 0011. Deterministic-first walking skeleton

## Status

Accepted (2026-11-30). Proposed in design, approved by project owner.

## Context

The project owner wants all four job types served (research, knowledge-base ingestion, structured extraction, monitoring) and requires every operation to work without an LLM ([ADR 0012](0012-capability-tiers-graceful-degradation.md)). Building layer by layer risks discovering integration problems late; building the LLM path first risks a deterministic path that is never really exercised and rots.

## Decision

We will sequence the work as a **deterministic-first walking skeleton** ([design §6](../design/2026-11-30-v1-platform-design.md#6-development-strategy)):

1. **Phase 1** builds a thin, working path for every operation — `fetch`, `ingest`, `extract`, `watch`, `research` — on the production architecture, in deterministic (D) mode first, then adds the LLM layer on top within the same phase.
2. Later phases deepen in order of reuse: crawl engine (Phase 2), extraction depth (Phase 3), research depth (Phase 4), adaptivity (Phase 5), service and scale (Phase 6, when needed).

## Consequences

- Every layer is exercised end to end from the start, and the evaluation harness has a no-LLM baseline before the LLM's contribution is measured.
- Early versions of each operation are deliberately simple.
- The architecture is forced to be capability-agnostic from the first commit.

## Alternatives considered

- **Horizontal layers (all of fetching, then all of processing, …):** late integration and nothing usable for a long time.
- **LLM path first, deterministic fallback later:** the fallback is rarely run and breaks unnoticed; cost stays high.
