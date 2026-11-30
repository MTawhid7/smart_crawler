# Deduplication and freshness

> Living note · last reviewed 2026-11-30

## Why this matters to us

LLM applications need *current* information and should not count the same fact twice because two URLs carried the same press release. Two problems follow:
- **Deduplication:** recognizing the same or nearly the same content under different URLs.
- **Freshness:** knowing when content changed, and re-fetching it neither too often nor too rarely.

v0 deduplicated by (LLM-chosen title, URL) and had no notion of freshness ([assessment §3.8](../assessment/2026-11-30-v0-prototype-assessment.md#38-a-data-model-too-shallow-for-llm-applications)). In v1 these questions drive the `watch` operation and the recrawl schedule.

## Key ideas

### Deduplication

- **Exact duplicates:** a cryptographic hash (SHA-256) of the normalized main text. Equal hash, same content.
- **Near-duplicates:** pages that differ by a timestamp, an ad or a sidebar.
  - *Shingling and MinHash* (Broder): represent a document by its set of overlapping word n-grams ("shingles"). MinHash estimates the Jaccard similarity of two such sets from small signatures.
  - *SimHash* (Charikar): compress a document into a 64-bit fingerprint, such that similar documents differ in few bits. Google's crawler work (Manku et al., 2007) found 64-bit SimHash with a threshold of about 3 differing bits practical for web-scale near-duplicate detection.
- **Hash the main content, not the raw HTML,** or every rotating ad becomes a "change".

### Freshness

- **Conditional requests (RFC 9110/9111).**
  1. Store the `ETag` and `Last-Modified` of each response.
  2. On the next fetch, send `If-None-Match` and `If-Modified-Since`.
  3. A `304 Not Modified` costs the server almost nothing and tells us nothing changed.
- **Site hints.** Sitemaps carry `<lastmod>` and `<changefreq>`. Feeds (RSS/Atom) announce new items. Both are hints, not guarantees.
- **Change-rate estimation.** Cho and Garcia-Molina modeled page changes as a Poisson process and showed how to estimate each page's change rate from past visits, including visits that saw no change. They also showed how to allocate a fixed fetch budget across pages to maximize freshness. A counterintuitive result: pages that change too often to keep fresh should be visited *less*, not more.
- **Semantic change detection.** Not every byte change matters. OwlerLite (2026) flags semantically meaningful edits with text-level similarity and re-ingests only the changed chunks, versioning them.
- **`as_of` everywhere.** Freshness is also a property of facts. Every output should say when its evidence was fetched, and when the source says it was published or modified.

## Key works

| Work | Year | Contribution | How we use it |
|---|---|---|---|
| Broder, *resemblance and containment* | 1997 | shingling and MinHash | near-duplicate detection (alternative to SimHash) |
| Charikar, *similarity estimation from rounding algorithms* | 2002 | SimHash | **near-duplicate fingerprint** in Documents |
| Manku, Jain, Das Sarma, *Detecting near-duplicates for web crawling* | 2007 | SimHash at web scale; 64-bit fingerprints, k≈3 | parameters to start from |
| Cho & Garcia-Molina, *Synchronizing a database to improve freshness* | 2000 | optimal refresh policies under a budget | recrawl scheduling (Phase 2) |
| Cho & Garcia-Molina, *Estimating frequency of change* | 2003 | estimators of per-page change rates | adaptive recrawl (Phase 2) |
| RFC 9110 / RFC 9111 | 2022 | conditional requests and caching | conditional GET in `watch` and recrawls |
| Sitemaps protocol | — | `lastmod`, `changefreq` | recrawl hints |
| OwlerLite | 2026 | semantic change detection, chunk-level re-ingestion, versioning | `watch` change classes and chunk versioning |
| Cloudflare Browser Run `/crawl` | 2026 | `maxAge` (cache reuse) and `modifiedSince` (incremental crawls) | comparison point |

## Implications for us

- **Every Document carries two fingerprints:** a SHA-256 of normalized main text for exact duplicates and a SimHash for near-duplicates. The `ChangeReport` classifies changes from these (design §5.4).
- **`watch` and recrawls start from stored validators:** a 304 or an equal hash means `unchanged`; otherwise the SimHash distance decides `minor` vs `major` (Phase 1 thin path, Phase 2 adaptive scheduling).
- **Recrawl intervals** adapt per URL from observed change history (Cho & Garcia-Molina), bounded by politeness and budgets (Phase 2).
- **Document versions** keep lineage, so outputs can say what changed and when (ADR 0005).

## Open questions

- Which SimHash bit-distance thresholds separate "minor" from "major" on our change-pair gold data?
- How should the change rate be estimated for pages that send no validators and no `lastmod`?

## Sources

- Broder, A. Z. "On the resemblance and containment of documents." *Compression and Complexity of Sequences* 1997. (accessed 2026-11-30)
- Charikar, M. S. "Similarity estimation techniques from rounding algorithms." *STOC* 2002. (accessed 2026-11-30)
- Manku, G. S., Jain, A. & Das Sarma, A. "Detecting near-duplicates for web crawling." *WWW* 2007. (accessed 2026-11-30)
- Cho, J. & Garcia-Molina, H. "Synchronizing a database to improve freshness." *SIGMOD* 2000. (accessed 2026-11-30)
- Cho, J. & Garcia-Molina, H. "Estimating frequency of change." *ACM TOIT* 3(3), 2003. (accessed 2026-11-30)
- RFC 9110, HTTP Semantics: https://www.rfc-editor.org/rfc/rfc9110 and RFC 9111, HTTP Caching: https://www.rfc-editor.org/rfc/rfc9111 (accessed 2026-11-30)
- Sitemaps protocol: https://www.sitemaps.org/protocol.html (accessed 2026-11-30)
- OwlerLite: Scope- and Freshness-Aware Web Retrieval for LLM Assistants: https://arxiv.org/abs/2601.17824v1 (accessed 2026-11-30)
- Cloudflare Browser Run crawl endpoint: https://developers.cloudflare.com/browser-rendering/rest-api/crawl-endpoint/ (accessed 2026-11-30)
