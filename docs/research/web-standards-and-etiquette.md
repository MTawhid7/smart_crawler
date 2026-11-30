# Web standards and crawler etiquette

> Living note · last reviewed 2026-11-30

## Why this matters to us

A crawler is a guest on other people's servers. The standards in this note are how sites state their wishes, and how a well-behaved crawler identifies itself and archives what it saw. They are the background for the project owner's "RFC-only" compliance decision ([design §5.5](../design/2026-11-30-v1-platform-design.md#55-compliance-policy-project-owner-decision-rfc-only); ADR 0008). v0 claimed to respect robots.txt but often didn't ([assessment §3.6](../assessment/2026-11-30-v0-prototype-assessment.md#36-politeness-and-compliance-gaps)).

## Key ideas

### robots.txt (RFC 9309, 2022)

- **Groups and matching.** A site lists rules per user-agent group. A crawler obeys the group that names its product token, or `*` if none does.
- **Precedence.** Rules use `Allow` and `Disallow`. The *most specific* (longest) matching rule wins; on a tie, `Allow` wins. Paths support the `*` and `$` wildcards.
- **Status codes:**

  | robots.txt fetch result | Meaning for the crawler |
  |---|---|
  | 4xx ("unavailable") | no restrictions |
  | 5xx or network failure ("unreachable") | assume complete disallow; may fall back to a cached copy |

- **Limits.** Crawlers must parse at least 500 KiB of a robots.txt, and should cache it, generally for no more than 24 hours.
- **CPython's `urllib.robotparser` falls short of this:**
  - It matches paths by prefix (`robotparser.py:229` in CPython 3.12), so it has no wildcards.
  - It applies the first matching rule, not the most specific.
  - Its `read()` uses `urlopen` with no timeout (`robotparser.py:63`).
- **Protego**, Scrapy's parser, implements RFC 9309's matching and precedence. It leaves fetching, status-code handling, caching and size limits to the caller. A security advisory reported exponential-backtracking (ReDoS) behavior in its wildcard matching, so pin a fixed release.

### Discovery standards

- **Sitemaps** (`sitemap.xml`, sitemap index files, `<lastmod>`).
- **OpenSearch description documents**, which expose a site's own search as a URL template: deterministic site search.
- **`llms.txt`**: a proposed index of LLM-friendly content.

### AI-usage signals

- **Cloudflare's Content Signals** extend robots.txt with lines such as `Content-Signal: search=yes, ai-input=no, ai-train=no`. They distinguish:
  - building a search index;
  - feeding content into AI models at answer time (retrieval, grounding);
  - training.

  Cloudflare's crawl API accepts the same purposes. *(Wording of the definitions paraphrased; unverified against the policy text.)*
- **IETF AI Preferences (aipref)** is standardizing a vocabulary and its attachment to robots.txt and HTTP headers.
  - The vocabulary draft reached revision 08 in September 2026 and is not yet an RFC.
  - April 2026 interim minutes record a move to purpose-based categories, and a separation between acquisition (governed by robots.txt) and downstream use.
  - Google says it intends to support the shared training-preference token `user-agent: __usage_ai-training` in early 2027.
- **Named AI bots.** Vendors publish separate tokens per purpose:
  - OpenAI: `GPTBot` (training), `OAI-SearchBot` (search), `ChatGPT-User` (user actions; OpenAI states it is not used for automatic crawling).
  - Google: `Google-Extended`, a robots.txt control token with no user-agent of its own.
  - Anthropic and others publish similar per-purpose tokens *(not verified this session)*.

  Under RFC 9309 these groups apply only to the bots they name. That is why the project owner's "RFC-only" policy does not apply them to us, while still honoring explicit Content Signals and aipref signals.
- **Paywalls.** Publishers mark paywalled sections with schema.org `isAccessibleForFree: false` and a `cssSelector` (Google's paywalled-content structured data). Text in those sections may sit in the HTML, hidden by JavaScript. Extracting it would circumvent the paywall.

### Identity, payment and archiving

- **Web Bot Auth and signed agents.** Bots can sign requests with HTTP Message Signatures (RFC 9421), so sites can verify who is crawling. Cloudflare recognizes "signed agents" this way.
- **Pay per crawl.** Cloudflare's scheme answers unlicensed crawlers with HTTP 402 and a price header.
- **WARC (ISO 28500)** is the web-archiving container format: request, response and metadata records.
- **Memento (RFC 7089)** standardizes access to past versions of a resource.

## Key works

| Work | Year | Contribution | How we use it |
|---|---|---|---|
| RFC 9309, Robots Exclusion Protocol | 2022 | the robots.txt standard | robots for autonomous requests (ADR 0008) |
| Protego | — | RFC 9309-compliant Python parser | our parser, pinned past the ReDoS fix |
| Sitemaps protocol; OpenSearch | — | discovery and site-search templates | deterministic discovery and site search |
| Cloudflare Content Signals | 2025 | purpose-specific AI-usage signals in robots.txt | honored on every request |
| IETF aipref vocabulary (draft-08) | 2026 | standard AI-usage vocabulary and attachments | tracked; honored where present |
| RFC 9421; Web Bot Auth; signed agents | 2024– | cryptographic bot identity | optional in Phase 5 |
| Google paywalled-content structured data | — | `isAccessibleForFree` markup | the paywall rule |
| WARC (ISO 28500); RFC 7089 Memento | — | archival format; time-based access | optional WARC export of snapshots |

## Implications for us

- **One policy gate** decides every request (design §5.5):
  - robots.txt for autonomous requests, via Protego with our own fetching, status rules, 500 KiB cap and caching;
  - AI-usage signals, the paywall rule, scope, the SSRF guard and rate limits for every request.
- **Honest identity:** `SmartCrawler/<version> (+<repo URL>)` everywhere, browser included. No spoofed browser user agents.
- **No bot-protection bypass:** challenge pages are recorded as `blocked`.
- **The recorded alternatives remain available:** the "purpose-aware" and "strict" policies stay in ADR 0008. The policy sits in one module, so it can be tightened in one change.

## Open questions

- How should the system behave once Content Signals and aipref disagree on the same site?
- When the IETF aipref attachment draft settles, does `Content-Usage` in HTTP headers need handling before robots.txt is fetched?

## Sources

- RFC 9309, Robots Exclusion Protocol: https://www.rfc-editor.org/rfc/rfc9309 (accessed 2026-11-30)
- Protego: https://github.com/scrapy/protego; ReDoS advisory: https://advisories.gitlab.com/pkg/pypi/protego/ (accessed 2026-11-30)
- Sitemaps protocol: https://www.sitemaps.org/protocol.html; OpenSearch: https://github.com/dewitt/opensearch; llms.txt: https://llmstxt.org/ (accessed 2026-11-30)
- IETF AI Preferences working group: https://datatracker.ietf.org/wg/aipref/about/; vocabulary draft: https://datatracker.ietf.org/doc/draft-ietf-aipref-vocab/ (accessed 2026-11-30)
- AIPREF April 2026 interim minutes: https://datatracker.ietf.org/meeting/interim-2026-aipref-01/materials/minutes-interim-2026-aipref-01-202604141315-00.md (accessed 2026-11-30)
- Content Signals guide: https://contentsignals.org/ (accessed 2026-11-30)
- OpenAI crawlers and user agents: https://platform.openai.com/docs/bots (accessed 2026-11-30)
- Google's common crawlers (incl. Google-Extended and the planned training-preference token): https://developers.google.com/search/docs/crawling-indexing/google-common-crawlers (accessed 2026-11-30)
- Google, paywalled content structured data: https://developers.google.com/search/docs/appearance/structured-data/paywalled-content (accessed 2026-11-30)
- Cloudflare, signed agents: https://blog.cloudflare.com/signed-agents/; pay per crawl: https://blog.cloudflare.com/introducing-pay-per-crawl/ (accessed 2026-11-30)
- RFC 9421, HTTP Message Signatures: https://www.rfc-editor.org/rfc/rfc9421 (accessed 2026-11-30)
- WARC specifications: https://iipc.github.io/warc-specifications/; RFC 7089, Memento: https://www.rfc-editor.org/rfc/rfc7089 (accessed 2026-11-30)
