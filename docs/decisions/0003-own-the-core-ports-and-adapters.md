# 0003. Own the core; ports and adapters

## Status

Accepted (2026-11-30). Decided by: project owner (design session).

## Context

The project has two equal goals: a production-quality acquisition layer, and deep understanding of how such systems work. Three foundations were considered ([design §3](../design/2026-11-30-v1-platform-design.md#3-approaches-considered); [tools landscape](../research/tools-landscape.md)): writing the core ourselves, building on a crawling framework, or delegating acquisition to managed services. Span-level provenance — tracing every value to a character span in a stored snapshot — is central to the accuracy goal and hard to retrofit onto someone else's data model.

## Decision

We will **own the core**: orchestration, the frontier and politeness, the policy gate, the provenance store, extraction with verification, credibility, freshness, and the interfaces (Python API, CLI, MCP server).

- We **borrow** proven libraries for routine work: httpx, Playwright, trafilatura, extruct, htmldate, Protego, Docling, warcio.
- External services and frameworks plug in through **ports** (interfaces owned by the core) with **adapters** behind them: `Fetcher`, `CrawlBackend`, `SearchProvider`, `LLMClient`, `DocumentParser`, and storage repositories. Cloudflare Browser Run, Firecrawl and Crawl4AI are optional adapters and evaluation baselines.
- The domain model depends on no adapter; adapters depend on the domain model.

## Consequences

- More code to write and maintain than with a framework; in return, full control of the data model and the deepest learning.
- Any component can be replaced by a borrowed one wherever the evaluation harness shows it does better.
- Ports must stay small and stable; a port that leaks one vendor's concepts defeats the purpose.

## Alternatives considered

- **Build on Crawl4AI or Crawlee:** fast to broad capability, but the framework's data model and release churn (Crawl4AI went from v0.7 to v0.9.5 during 2026) shape ours, and passage-level provenance is harder; the learning goes into the framework rather than crawling.
- **Managed acquisition (Cloudflare Browser Run plus a search API):** no infrastructure, but usage costs, a beta API, no access to bot-protected sites, results deleted after 14 days, and little learning about crawling itself.
- **Patching v0 or adopting Scrapy:** ruled out in the design ([ADR 0002](0002-rebuild-core-salvage-selectively.md); Scrapy's callback design fits an LLM-centric async pipeline poorly).
