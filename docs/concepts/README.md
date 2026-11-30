# Concepts

Concept docs explain **how Smart Crawler works and why**: they are the "explanation" quadrant of the documentation, next to guides (how-to), reference (facts) and research (background).

**Rule:** a concept doc is written in the same change as the code it explains. Until then, the [v1 platform design](../design/2026-11-30-v1-platform-design.md) is the authoritative description. This keeps the docs from drifting ahead of, or behind, the code.

## Available now

- [Glossary](glossary.md): the project's vocabulary, each term linked to where the design uses it.
- [v0 prototype design](v0-prototype-design.md): historical; describes the design preserved at tag `v0-prototype`.
- [Data model and provenance](data-model-and-provenance.md): policy decisions, snapshots, documents and blocks, and how they link.
- [The fetch pipeline](fetch-pipeline.md): identity, the network guard, robots.txt, AI-usage signals, request classes and rate limits.

## Planned

| Concept doc | Explains | Arrives with |
|---|---|---|
| `architecture-overview.md` | the pipeline, its ports and adapters | Phase 1 |
| `capability-tiers-and-degradation.md` | D/L/A tiers, routing, circuit breakers | Phase 1 |
| `deterministic-extraction.md` | generic heuristics and schema mapping | Phase 1, deepened in Phase 3 |
| `extraction-and-verification.md` | how values get evidence and verification status | Phase 1 |
| `frontier-and-politeness.md` | URL queue, per-host scheduling, recrawl | Phase 2 |
| `site-recipes.md` | declarative per-site rules, validation, drift | Phase 3 |
| `credibility-model.md` | source signals and policies | Phase 4 |
