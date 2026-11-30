# Crawler architecture

> Living note · last reviewed 2026-11-30

## Why this matters to us

A crawler looks simple: fetch a page, extract its links, repeat. The hard parts are the bookkeeping around the loop, and they show up as soon as a crawl runs longer than a demo:
- **Which URL next?** Deciding what to fetch next.
- **When may this host be contacted again?** Not overloading any site.
- **Have we already seen this?** Recognizing URLs and content already fetched.
- **What survives a crash?** Keeping progress safe.

The v0 prototype had a breadth-first queue in SQLite but none of these mechanisms in robust form ([assessment §3.5](../assessment/2026-11-30-v0-prototype-assessment.md#35-durability-and-concurrency-defects)). Phase 2 of the [design](../design/2026-11-30-v1-platform-design.md#6-development-strategy) is built on the ideas below.

## Key ideas

- **The frontier is two problems, not one.** *Priority* decides which URL is most worth fetching. *Politeness* decides when a given host may be contacted again. Mercator's design separates them:
  - "front" queues order URLs by priority;
  - "back" queues, one per host, release a URL only when that host's delay has passed.

  A single queue sorted by priority cannot be polite, and a single queue per host cannot express priority.
- **URL-seen test.** Before enqueuing a URL, check whether it was seen before. At small scale a database unique index works. At web scale it needs disk-backed structures, such as IRLbot's batched "DRUM" approach, or probabilistic ones (Bloom filters).
- **URL normalization precedes the URL-seen test.** Lower-case the scheme and host, drop default ports and fragments, sort or remove tracking parameters, resolve `.` and `..`. Without it, the same page is fetched under many names.
- **Content-seen test.** Different URLs often serve the same or nearly the same content (mirrors, print versions, session parameters). A fingerprint of the content detects exact duplicates; similarity hashing detects near-duplicates (see the deduplication and freshness note).
- **Caching robots.txt and DNS.** Fetching robots.txt or resolving a host name for every URL would double the load on sites and on resolvers, so both are cached with an expiry. RFC 9309 suggests caching robots.txt for up to 24 hours.
- **Crawl traps and budgets.** Calendars, faceted search and session IDs generate unlimited URLs. IRLbot's answer was to bound the budget per domain according to how much the rest of the web links to it, so that link-farm spam cannot absorb the crawl.
- **Durable state.** A long crawl must be resumable. Every URL's state (pending, in progress, done, failed, plus attempt counts and next-fetch time) lives in storage, and "in progress" entries are re-queued after a crash.

## Key works

| Work | Year | Contribution | How we use it |
|---|---|---|---|
| Mercator (Heydon & Najork) | 1999 | front/back queue frontier, URL-seen and content-seen tests, modular protocol and processing modules | the shape of the v1 frontier (Phase 2) |
| IRLbot (Lee, Leonard, Wang, Loguinov) | 2008 | crawling billions of pages on one server: disk-based URL-seen checks (DRUM), spam-resistant per-domain budgets | budgets per host; avoiding unbounded URL spaces |
| *Web Crawling* (Olston & Najork) | 2010 | the standard survey: architecture, ordering, freshness, politeness, traps | the reading to start with |
| BUbiNG (Boldi, Marino, Santini, Vigna) | 2014 | an open-source, high-throughput distributed crawler; per-host and per-IP politeness | politeness keyed on both host and IP |
| Heritrix (Internet Archive) | 2004– | archival-quality crawling that writes WARC files | WARC as the provenance archive format |
| Apache Nutch, StormCrawler | 2000s– | open-source crawlers built for scale, on Hadoop and Apache Storm respectively | reference designs we do not adopt (design §3) |

## Implications for us

- **Phase 2 frontier.** Priority queues plus per-host politeness queues, with the URL-seen test after normalization. The frontier table v0 started with is kept and extended (design §5; ADR 0009 keeps it in SQLite for now).
- **Robots and DNS** answers are cached with an expiry. Robots handling follows RFC 9309 (design §5.5).
- **Per-host budgets and depth limits** guard against crawl traps.
- **Re-queueing on resume.** Every frontier entry's state is durable, and `in_progress` entries are re-queued on resume, fixing the v0 bug.
- **WARC.** Snapshots can be exported as WARC files so that provenance follows the archival community's standard (ADR 0005).

## Open questions

- At what scale does SQLite stop being adequate for the frontier, and is the next step Postgres or a dedicated queue?
- Should politeness be keyed on host, registered domain, IP address, or a combination, given that many sites share CDN addresses?

## Sources

- Heydon, A. & Najork, M. "Mercator: A scalable, extensible Web crawler." *World Wide Web* 2(4), 1999. (accessed 2026-11-30)
- Lee, H.-T., Leonard, D., Wang, X. & Loguinov, D. "IRLbot: Scaling to 6 Billion Pages and Beyond." *WWW* 2008. (accessed 2026-11-30)
- Olston, C. & Najork, M. "Web Crawling." *Foundations and Trends in Information Retrieval* 4(3), 2010. (accessed 2026-11-30)
- Boldi, P., Marino, A., Santini, M. & Vigna, S. "BUbiNG: Massive Crawling for the Masses." *WWW* 2014 (companion). (accessed 2026-11-30)
- Heritrix 3 repository: https://github.com/internetarchive/heritrix3 (accessed 2026-11-30)
- Apache Nutch: https://nutch.apache.org/ (accessed 2026-11-30)
- RFC 9309, Robots Exclusion Protocol: https://www.rfc-editor.org/rfc/rfc9309 (accessed 2026-11-30)
