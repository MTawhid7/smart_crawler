# 0007. LLM usage policy and the dual-LLM boundary

## Status

Accepted (2026-11-30). Proposed in design, approved by project owner.

## Context

In v0, one LLM call read each page, extracted items and chose where to navigate. That made the LLM a cost on every step, put it in commodity work, coupled the code to one provider's SDK, and let page content steer the crawler ([assessment §3.3](../assessment/2026-11-30-v0-prototype-assessment.md#33-an-inverted-cost-model), [§3.7](../assessment/2026-11-30-v0-prototype-assessment.md#37-security)). The project owner also requires every operation to work without an LLM ([ADR 0012](0012-capability-tiers-graceful-degradation.md)). Security research recommends separating models that read untrusted content from models that act ([LLM agent security](../research/llm-agent-security.md)).

## Decision

- **Where LLMs are used:** only in the roles of [design §5.3](../design/2026-11-30-v1-platform-design.md#53-how-the-llm-complements-and-each-fallback) — gap-filling, arbitration, teaching (recipes, aliases, labels), navigation triage, query planning, answer synthesis, entailment checks, and one credibility signal. Never for fetching, boilerplate removal, or anything a deterministic method does well.
- **Port:** an `LLMClient` port with `generate_structured(prompt, schema, role)`, roles `fast`, `extract` and `judge`, a **cost ledger**, and a **response cache** keyed on model, prompt version and input hash. Prompts are versioned files. Gemini (`gemini-4-hydrogen`) is the first adapter; others follow as adapters.
- **Boundary:** LLM calls that read page content have **no tools**; their output is data, never instructions. Navigation targets must exist among the page's deterministically parsed links. `source_url` and other provenance fields never come from an LLM.
- **Verification:** LLM-produced values pass the same span-grounding checks as deterministic ones ([ADR 0005](0005-provenance-first-data-model.md)).

## Consequences

- Providers can be swapped by writing an adapter; cost per job and per role is visible.
- An injected page can at worst change an extracted value — which verification then checks — not the crawler's behavior.
- Free-form LLM browsing is confined to the Phase 5 interactive tier, under its own constraints.

## Alternatives considered

- **LLM-first agent (v0):** flexible, expensive, unverifiable, injectable.
- **A general agent framework as the core:** adds abstraction we would have to work around to keep the boundary and the cost ledger explicit.
