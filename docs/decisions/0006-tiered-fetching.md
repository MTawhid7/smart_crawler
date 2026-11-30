# 0006. Tiered fetching, with the browser as escalation

## Status

Accepted (2026-11-30). Proposed in design, approved by project owner.

## Context

v0 loaded every URL in a full browser — a Chrome Canary nightly build, headful by default, one process per worker ([assessment §3.3](../assessment/2026-11-30-v0-prototype-assessment.md#33-an-inverted-cost-model)). Most pages don't need JavaScript, and established crawlers decide per page or per site how much machinery to use ([fetching and rendering](../research/fetching-and-rendering.md)).

## Decision

We will fetch in tiers, escalating only when needed ([design §5](../design/2026-11-30-v1-platform-design.md#5-target-architecture)):

1. **HTTP** with `httpx`: timeouts, size limits, streaming, conditional GET, honest user agent.
2. **Headless browser** with Playwright and its **bundled, pinned Chromium** (not Chrome Canary), resource blocking, one browser with multiple contexts — used when the HTTP result fails a **sufficiency check** (too little main text, "enable JavaScript" markers, structured data that implies missing content).
3. **Interactive agent** (Phase 5) — only for interaction deterministic handlers cannot perform.

Per-host statistics choose the starting tier, and every snapshot records the tier used. Markdown content negotiation (`Accept: text/markdown`) is an evaluated experiment, not a default, because we keep the original HTML for provenance and metadata.

## Consequences

- Most pages are fetched at HTTP cost; the browser is used where it earns its cost.
- The sufficiency check is a new heuristic that can be wrong; the evaluation harness measures fetch-tier accuracy.
- Two fetch code paths (HTTP and browser) must produce the same snapshot contract.

## Alternatives considered

- **Browser for everything (v0):** simplest, slowest and most expensive; non-reproducible with a nightly browser.
- **HTTP only:** fails on client-rendered pages.
- **Managed rendering only (Cloudflare Browser Run):** kept as an optional adapter ([ADR 0003](0003-own-the-core-ports-and-adapters.md)), not the default.
