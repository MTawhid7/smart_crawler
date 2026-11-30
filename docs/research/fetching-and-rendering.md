# Fetching and rendering

> Living note · last reviewed 2026-11-30

## Why this matters to us

v0 loaded every URL in a full Chrome browser ([assessment §3.3](../assessment/2026-11-30-v0-prototype-assessment.md#33-an-inverted-cost-model)). A browser is the most expensive way to get a page: it is tens of times slower than an HTTP request, memory-hungry, and has more moving parts. Many pages don't need one. The question for v1 is how to decide, per page, how much machinery is needed.

## Key ideas

- **Server-rendered vs client-rendered pages.**
  - A server-rendered page has its content in the HTML the server returns, so a plain HTTP request is enough.
  - A client-rendered page (a single-page application) returns a near-empty HTML shell and builds the content with JavaScript, so it needs a browser.
  - Many sites are hybrids: the main text is server-rendered, while comments or prices load later.
- **Tiered fetching.**
  1. Try the cheapest method that might work.
  2. Check whether the result is *sufficient*: enough main text, no "please enable JavaScript" message, structured data present.
  3. Escalate only if it isn't.

  The tiers here are plain HTTP, then a headless browser, then an interactive agent.
- **Learning the tier per site.** Crawlee's adaptive crawler keeps a per-site prediction of whether a page needs rendering. It runs both methods on a sample of requests (about 10% by default in its JavaScript version) and compares the results to keep the prediction honest. The same idea works with simpler statistics: if the last N pages of a host never needed the browser, stop trying it first.
- **Content negotiation for agents.**
  - Cloudflare's *Markdown for Agents* (February 2026) converts HTML to Markdown at the edge when a client sends `Accept: text/markdown`, for sites that opt in. Responses carry an estimated token count. The feature applies to HTML responses up to 2 MB.
  - Sites can also publish an `/llms.txt` file pointing to LLM-friendly content.

  Both make fetching cheaper, but they hand us someone else's conversion. We would lose the original HTML that provenance and metadata extraction rely on, so they are optimizations to evaluate, not defaults.
- **HTTP caching and conditional requests (RFC 9110/9111).**
  - Servers label responses with `ETag` and `Last-Modified`.
  - A client can later ask "has this changed?" with `If-None-Match` / `If-Modified-Since`, and receive `304 Not Modified` without a body.

  This is the cheapest freshness check that exists and the basis of the `watch` operation.
- **Which browser.**
  - Playwright guarantees compatibility with the Chromium build it bundles and pins to its own version.
  - v0 used Chrome Canary, a nightly build that may change under the crawler at any time.
  - Reproducible crawling wants the pinned build.
- **Resource blocking.** Fonts, media and many scripts are irrelevant to text extraction, and blocking them speeds rendering. v0 already did this for fonts and media.

## Key works

| Work | Year | Contribution | How we use it |
|---|---|---|---|
| Crawlee `AdaptivePlaywrightCrawler` | 2024– | automatic choice between HTTP and browser per request, with a learned predictor and result checking | the model for our sufficiency check and per-host tier learning |
| Cloudflare Browser Run `/crawl` (`render: false`) | 2026 | a managed crawler that exposes the same trade-off as a flag | a baseline and optional backend (tools landscape note) |
| Cloudflare Markdown for Agents | 2026 | edge HTML→Markdown via `Accept: text/markdown` | an optional, evaluated optimization |
| llms.txt proposal | 2024 | a site-published index of LLM-friendly content | a discovery signal, not a fetch strategy |
| RFC 9110 / RFC 9111 | 2022 | HTTP semantics; caching and conditional requests | conditional GET in `watch` and recrawls |
| Playwright browsers documentation | — | which browser builds Playwright supports | pin the bundled Chromium (ADR 0006) |

## Verified facts vs vendor claims

- **Verified in the vendors' own docs:**
  - Cloudflare's Markdown conversion is per-zone opt-in, triggered by `Accept: text/markdown`, and limited to HTML responses up to 2 MB.
  - Crawlee's detection ratio defaults to 0.1 in its JavaScript API.
- **Vendor claims:** Cloudflare says Markdown cuts token usage substantially compared with HTML. That is plausible, but we have not measured it on our corpus.

## Implications for us

- **Tiers.** Tier 1 is `httpx`; tier 2 is headless Playwright with the bundled Chromium; tier 3 is the interactive agent (Phase 5) (ADR 0006).
- **Escalation and learning.** A sufficiency check decides escalation, and per-host statistics decide the starting tier. Every snapshot records the tier used, so the eval harness can report fetch-tier accuracy.
- **Conditional GET** is the default for recrawls and for `watch` (design §5).
- **Markdown negotiation** is an experiment in the eval harness, not a default. We keep the raw HTML because provenance and metadata depend on it.

## Open questions

- What sufficiency signals best predict "needs rendering" on our corpus: text length, script-to-text ratio, framework markers, or missing JSON-LD that the rendered page has?
- How often does Markdown negotiation lose information our extractors use?

## Sources

- Crawlee for Python, adaptive Playwright crawler guide: https://crawlee.dev/python/docs/guides/adaptive-playwright-crawler (accessed 2026-11-30)
- Crawlee for Python repository: https://github.com/apify/crawlee-python (accessed 2026-11-30)
- Cloudflare, Markdown for Agents: https://developers.cloudflare.com/fundamentals/reference/markdown-for-agents (accessed 2026-11-30)
- Cloudflare Browser Run `/crawl` changelog: https://developers.cloudflare.com/changelog/post/2026-03-10-br-crawl-endpoint/ (accessed 2026-11-30)
- llms.txt proposal: https://llmstxt.org/ (accessed 2026-11-30)
- RFC 9110, HTTP Semantics: https://www.rfc-editor.org/rfc/rfc9110 (accessed 2026-11-30)
- RFC 9111, HTTP Caching: https://www.rfc-editor.org/rfc/rfc9111 (accessed 2026-11-30)
- Playwright, browsers: https://playwright.dev/python/docs/browsers (accessed 2026-11-30)
