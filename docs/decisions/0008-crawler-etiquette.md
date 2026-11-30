# 0008. Crawler etiquette: "RFC-only" robots, always-on usage signals

## Status

Accepted (2026-11-30). Decided by: project owner (design session).

## Context

v0 claimed to respect robots.txt but used a parser without wildcard support, failed open on network errors, skipped the check for clicks, sitemaps and downloads, and spoofed a browser user agent ([assessment §3.6](../assessment/2026-11-30-v0-prototype-assessment.md#36-politeness-and-compliance-gaps)). Beyond RFC 9309, sites now express AI-usage preferences through named AI-bot groups, Cloudflare's Content Signals and the IETF aipref drafts ([web standards and etiquette](../research/web-standards-and-etiquette.md)). The project owner chose among three policies.

## Decision

We adopt the **"RFC-only"** policy of [design §5.5](../design/2026-11-30-v1-platform-design.md#55-compliance-policy-project-owner-decision-rfc-only), enforced by one policy gate:

- **Request class is decided by the system**, never by a caller flag. *User-initiated*: a one-off fetch of a caller-supplied URL (`fetch`, MCP `fetch_page`, the initial URLs of `extract`). *Autonomous*: everything discovered or scheduled.
- **robots.txt for autonomous requests**, for our product token and `*`: Protego (pinned past its wildcard ReDoS fix) with our own fetching, RFC 9309 status rules (4xx = no restrictions; 5xx or network failure = disallow and retry later), a 500 KiB parse cap, caching, and crawl-delay. Groups naming other bots (GPTBot, ClaudeBot, …) are not applied.
- **For every request:** explicit AI-usage signals (Content Signals; aipref where present — `ai-input=no` blocks our use, since every job is `ai-input`); the paywall rule (`isAccessibleForFree: false` text is never extracted); no bot-protection bypass (challenge pages recorded as `blocked`); SSRF guard; per-host rate limits; size and time limits.
- **Loophole guard:** more than N user-initiated requests to one host within a window are treated as autonomous.
- **Identity:** `SmartCrawler/<version> (+<GitHub repo URL>)` on every request, browser included; live fetching refuses to start until the contact URL is configured; the contact is never a personal email.
- **Provenance:** each snapshot records its request class, the robots decision and the signals seen.

## Consequences

- Coverage is maximal among the options: sites that block named AI bots but allow `*` are crawled by autonomous jobs, unless they also publish explicit AI-usage signals.
- One-off fetches behave like a browser visit, without becoming a crawling loophole.
- The policy lives in one module and is covered by tests; tightening it later is one change plus a superseding ADR — a natural moment is when aipref becomes an RFC.

## Alternatives considered

- **Purpose-aware:** also apply named-AI-bot groups whose purpose matches ours (search and user-request bots such as OAI-SearchBot or ChatGPT-User; not training-only bots such as GPTBot). More faithful to many sites' intent; loses some coverage.
- **Strict:** apply every named-AI-bot group to every request. Maximum caution; much of the news web becomes unreachable for research.
