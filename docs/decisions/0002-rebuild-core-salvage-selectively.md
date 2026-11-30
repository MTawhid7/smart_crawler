# 0002. Rebuild the core; salvage selectively

## Status

Accepted (2026-11-30). Proposed in design, approved by project owner.

## Context

The [v0 assessment](../assessment/2026-11-30-v0-prototype-assessment.md) found the prototype to be a useful spike built around the wrong central design: an LLM agent deciding and extracting at every browser step. Its findings span the core loop, the content pipeline, the data model, durability, compliance, security and the interfaces. The maturity scorecard puts no area above 1.5 out of 5, and operation without an LLM at 0. The prototype is 1,681 lines, so the cost of change is at its lowest.

## Decision

We will rebuild the v1 core **in this repository**, growing it as subpackages of `src/smart_crawler/` ([design §5.4](../design/2026-11-30-v1-platform-design.md#54-api-and-data-contracts)), and salvage ideas and tests rather than structure.

- The v0 prototype is preserved unchanged at git tag `v0-prototype` and stays runnable from it.
- v0's top-level modules remain in place, excluded from lint and type checks, until their replacements land; then they are deleted.
- Salvaged: the frontier table and resume semantics (with the `in_progress` bug fixed), sitemap parsing, path-scope matching, the rate-limiter idea, the retry helper (with error classes), the Pydantic structured-output pattern, the element indexing of `snapshot()` (for the Phase 5 agent), the existing tests, and the NASA run as the first evaluation case.

## Consequences

- Until the Phase 1 walking skeleton lands, there is no working v1; the v0 CLI remains the only runnable crawler.
- The history of how the project evolved stays in one repository, which serves the learning goal.
- The legacy exclusions in the tool configuration must be removed as v0 modules are deleted.

## Alternatives considered

- **Refactor v0 in place:** the defects are in the core loop, content pipeline, data model and interfaces; replacing all of them in place is a rebuild with extra constraints.
- **Start a new repository:** loses the history that documents how and why the project changed.
