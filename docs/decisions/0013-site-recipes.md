# 0013. Site recipes: format, validation and drift

## Status

Accepted (2026-11-30). Proposed in design, approved by project owner. The exact file format is settled in Phase 3.

## Context

Generic heuristics cannot extract every field on every site. Hand-written, per-site selectors in code are the classic source of scraper brittleness, and per-page LLM extraction is expensive ([LLM extraction economics](../research/llm-extraction-economics.md)). Wrapper induction research shows that per-site rules can be learned from examples, and recent work shows LLMs can generate such rules once for reuse ([classic web IE](../research/classic-web-information-extraction.md)).

## Decision

We will express per-site knowledge as **site recipes** — the third level of the deterministic layer ([design §5.2](../design/2026-11-30-v1-platform-design.md#52-deterministic-layer-three-levels-of-specificity)):

- A recipe is **declarative, versioned data** (YAML), never executable code: what it matches (host, URL pattern, template fingerprint), how to navigate (link patterns, pagination rule, interactions), how to extract fields (selectors, post-processing, value type), and its provenance (hand-written, induced from examples, or LLM-generated; creation and validation dates).
- **Validation before use:** a recipe is accepted only after deterministic re-execution on held-out fixture pages reproduces verified values.
- **Drift detection:** falling field coverage or a changed template fingerprint marks a recipe for re-induction or review.
- Recipes extend, never replace, span grounding: their values are verified like any other.

## Consequences

- Per-site rules become reviewable in diffs, testable against fixtures, and replaceable automatically when sites change.
- The LLM's "teaching" role has a concrete output: recipes that then run without it.
- A recipe store, validator and drift monitor must be built (Phase 3).

## Alternatives considered

- **Per-site spider code (Scrapy style):** flexible but brittle, unmanaged, and opaque to validation.
- **Per-page LLM extraction (v0 style):** expensive and unverifiable at scale.
- **Learned neural extractors only:** need training data and models, and are hard to inspect.
