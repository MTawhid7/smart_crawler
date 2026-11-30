# 0010. Evaluation-driven development

## Status

Accepted (2026-11-30). Proposed in design, approved by project owner.

## Context

v0's roadmap marked five milestones "Implemented" that had never run against a real site ([assessment §3.1](../assessment/2026-11-30-v0-prototype-assessment.md#31-features-marked-implemented-were-never-run-end-to-end)). Claims such as "intelligent", "accurate" or "degrades gracefully" mean nothing without measurement, and published benchmark numbers in this field often come from vendors ([tools landscape](../research/tools-landscape.md)).

## Decision

We will develop against an **evaluation harness** ([design §6](../design/2026-11-30-v1-platform-design.md#6-development-strategy); evaluation methodology in `docs/evaluation/methodology.md`):

- A versioned corpus of real and synthetic pages with gold data, recorded as fixtures and replayed offline in CI; periodic live runs.
- Every case runs in capability tiers **D, D+L and D+L+A**; the difference is the degradation curve.
- **A feature is done only after an end-to-end run on the corpus.**
- **Invariants** hold from Phase 1: 100% of outputs carry provenance; zero policy violations; 100% of `verified` labels confirmed by an independent checker; no committed data lost on a crash; a forced mid-job LLM failure degrades without aborting.
- **Quality targets are set by ADR after the Phase 1 baseline**, not invented before measuring.
- Results are published as dated reports in `docs/evaluation/results/`.

## Consequences

- Progress claims are backed by numbers, and regressions show up in CI.
- Building and labeling the corpus is real work ([ADR 0015](0015-eval-gold-production.md)).
- Some features will look less impressive once measured — which is the point.

## Alternatives considered

- **Unit tests only:** necessary but blind to extraction quality, coverage and cost.
- **Public benchmarks only:** useful yardsticks (SWDE, PLAtE), but they don't match our page mix or operations.
