# Tools landscape

> Living note · last reviewed 2026-11-30

## Why this matters to us

The project owner chose to **own the core** and borrow proven libraries for routine work ([design §3](../design/2026-11-30-v1-platform-design.md#3-approaches-considered); ADR 0003). That decision only holds if we know what exists, what each tool is good at, and where each falls short of our goals. This note is that map. It is also the list of baselines the evaluation harness can compare against.

## Key ideas

- **Frameworks vs libraries vs services.**
  - *Frameworks* (Scrapy, Crawlee, Crawl4AI) own the crawl loop.
  - *Libraries* (httpx, Playwright, trafilatura) do one job inside our loop.
  - *Services* (Cloudflare Browser Run, Firecrawl Cloud, search APIs) do work on someone else's machines for a fee.

  Owning the core means libraries inside, with frameworks and services as optional adapters and benchmarks.
- **Vendor benchmarks rank the vendor first.** Most public comparisons of search APIs and scrapers are published by one of the compared vendors. We record their numbers as claims and decide with our own evaluation.

## Key works

### Crawling frameworks and services

| Tool | What it is | Strengths | Gaps for our goals | Our use |
|---|---|---|---|---|
| Crawl4AI | open-source Python crawler for LLM pipelines (v0.9.x in 2026) | Markdown output, adaptive (sufficiency-based) crawling, URL seeding from sitemaps and Common Crawl | fast-moving API (v0.7 → v0.9.5 during 2026); its data model shapes yours; passage-level provenance is hard | baseline in eval; design reference |
| Crawlee (Python) | Apify's crawling framework | request queues, autoscaling, adaptive HTTP/browser crawling | its own storage model | design reference (adaptive rendering) |
| Scrapy | the classic Python crawling framework | mature, fast, rich middleware ecosystem (Protego comes from it) | callback design is awkward for LLM-centric async pipelines | not adopted; Protego and w3lib used |
| Firecrawl | scrape/crawl/extract API and open-source core (AGPL-3.0) | LLM-ready Markdown, an "agent" mode | AGPL for self-hosting; managed cloud for full features | baseline only |
| Jina Reader | URL → LLM-ready text service | very simple | a hosted conversion we cannot inspect | baseline only |
| browser-use, Stagehand | agentic browser frameworks | LLM-driven interaction | per-step LLM cost | references for Phase 5 |

### Cloudflare (verified against Cloudflare's docs, November 2026)

The product formerly called *Browser Rendering* is now **Browser Run**.

- **`/crawl`** (open beta since March 2026)
  - **Jobs:** asynchronous. `POST` returns a job ID; `GET /crawl/{id}` returns results as pages finish; `DELETE` cancels.
  - **Request options:**
    - `limit`: max pages, default 10, maximum 100,000
    - `depth`
    - `source`: `all` (default), `sitemaps` or `links`
    - `formats`: HTML (default), Markdown or JSON. JSON uses Workers AI with `jsonOptions` (`prompt`, `response_format` JSON schema, `custom_ai`)
    - `render`: `false` gives a fast static fetch, unbilled during the beta
    - `maxAge`: cache reuse, default 1 day, max 7
    - `modifiedSince`: incremental crawls
    - include/exclude globs
    - `crawlPurposes` (`search`, `ai-input`, `ai-train`) and `contentUse`, checked against a site's Content Signals
  - **Behavior:** honors robots.txt and `crawl-delay` (default 0.5 s per domain otherwise). Identifies as `CloudflareBrowserRenderingCrawler/1.0`, not customizable. **Does not bypass CAPTCHAs, Turnstile or other bot protection.**
  - **Lifetime:** results are kept for 14 days; jobs run for at most 7 days.
- **Quick Actions** (one-shot REST calls): `/content`, `/markdown`, `/json`, `/links`, `/scrape`, `/snapshot`, `/screenshot`, `/pdf`, `/accessibilityTree`.
- **Pricing:**

  | Plan | Browser time | `/crawl` limits | After the allowance |
  |---|---|---|---|
  | Workers Free | 10 minutes/day | 5 jobs/day, ≤100 pages per job | — |
  | Workers Paid | 10 hours/month included | — | $0.09 per extra browser-hour |

- **Related products:**
  - *AI Search* (formerly AutoRAG): managed RAG over websites you own.
  - *Markdown for Agents*: see the fetching note.
  - *Signed agents* and *pay per crawl*: see the standards note.
- **Where it falls short for us:** no credibility assessment, no cross-source corroboration, no span-level provenance, unverified AI extraction, exhaustive rather than relevance-guided crawling, 14-day retention, and vendor limits.
- **Our use:** a Phase 2 `Fetcher`/`CrawlBackend` adapter, and a baseline.

### Search APIs (for `research` discovery)

| Provider | Kind | Notes |
|---|---|---|
| Parallel | LLM-ready search for agents | its own benchmarks rank it first; reports Turbo/Fast at $1 per 1,000 requests and BrowseComp 74% *(vendor-reported)* |
| Exa | neural search with content | Parallel's runs report ~70% BrowseComp, ~398 ms latency *(vendor-reported, by a competitor)* |
| Tavily | search for agent workflows | ~66% BrowseComp, slower *(same source)*; $5–8 per 1,000 basic searches per Oxylabs |
| Brave Search API | independent index, raw SERP results | Brave's own guide ranks it first *(vendor claim)*; not in Parallel's runs |
| Gemini grounding with Google Search | search inside an LLM call | already available with the project's key, but tied to the LLM, so unusable when the LLM is |

A neutral comparison exists: the *Artificial Analysis Search Index* (August 2026), 15 products from 7 providers *(not reviewed; unverified)*. The general Bing Search API was retired in 2025 *(prior knowledge; unverified this session)*.

### Libraries we use

| Concern | Library |
|---|---|
| HTTP | httpx |
| Rendering | Playwright (bundled Chromium) |
| Main content and metadata | trafilatura, htmldate, extruct |
| robots.txt | Protego |
| Documents | Docling |
| Archive | warcio |
| Typed values | dateparser, price-parser, quantulum3/pint, phonenumbers, usaddress |
| Storage | SQLite (WAL), FTS5 |

## Verified facts vs vendor claims

- **Verified in Cloudflare's own documentation (November 2026):** every Cloudflare fact above.
- **Verified in official docs:** Crawl4AI's version history (PyPI and release notes) and Firecrawl's AGPL-3.0 license.
- **Vendor-reported:** all search-API accuracy, latency and price figures above. Treat them as claims until our own question set measures them.

## Implications for us

- **Libraries inside, services as adapters:** Cloudflare Browser Run and Firecrawl become optional `Fetcher`/`CrawlBackend` adapters (Phase 2). Crawl4AI and Firecrawl serve as evaluation baselines.
- **Search providers:** one non-LLM search provider is wired in Phase 1 (optional key), so `research` survives without an LLM (design §5.3). The provider is chosen by measurement on our question set in Phase 4.
- **License check before adoption:** AGPL (Firecrawl) and revenue-threshold licenses (Marker, MinerU) are checked against the project's Apache-2.0 license before any dependency is added (ADR 0014).

## Open questions

- Which search provider gives the best citation precision per dollar on our question set?
- Is Cloudflare's `/crawl` cheaper than self-hosted Playwright for our ingestion workloads once the beta pricing ends?

## Sources

- Cloudflare `/crawl` changelog: https://developers.cloudflare.com/changelog/post/2026-03-10-br-crawl-endpoint/ (accessed 2026-11-30)
- Cloudflare Browser Run crawl endpoint docs: https://developers.cloudflare.com/browser-rendering/rest-api/crawl-endpoint/ (accessed 2026-11-30)
- Cloudflare Browser Run pricing: https://developers.cloudflare.com/browser-rendering/pricing/ and limits: https://developers.cloudflare.com/browser-rendering/limits/ (accessed 2026-11-30)
- Cloudflare AI Search website data source: https://developers.cloudflare.com/ai-search/configuration/data-source/website (accessed 2026-11-30)
- Crawl4AI on PyPI: https://pypi.org/project/crawl4ai/; v0.8.5 release notes: https://docs.crawl4ai.com/blog/releases/v0.8.5/ (accessed 2026-11-30)
- Crawlee for Python: https://github.com/apify/crawlee-python (accessed 2026-11-30)
- Scrapy: https://scrapy.org/ (accessed 2026-11-30)
- Firecrawl repository: https://github.com/firecrawl/firecrawl; open source vs cloud: https://docs.firecrawl.dev/contributing/open-source-or-cloud.md (accessed 2026-11-30)
- Jina Reader: https://jina.ai/reader/ (accessed 2026-11-30)
- Parallel, "The honest 2026 comparison: web search APIs for AI agents" (vendor): https://parallel.ai/articles/the-honest-2026-comparison-web-search-apis-for-ai-agents (accessed 2026-11-30)
- Parallel, "Best AI search for agents" (vendor): https://parallel.ai/articles/best-ai-search-for-agents (accessed 2026-11-30)
- Brave, "The best web search APIs for AI in 2026" (vendor): https://brave.com/learn/best-search-api-2026 (accessed 2026-11-30)
- Oxylabs, "Best web search APIs" (vendor): https://oxylabs.io/blog/best-web-search-apis (accessed 2026-11-30)
