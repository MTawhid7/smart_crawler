# Research notes

Living notes on the research, standards and tools behind Smart Crawler. They exist so that someone reading the code can find out **why** it is built the way it is, and what the field already knows about each problem.

## How the notes are written

- Every note follows the same shape:
  - *Why this matters to us*
  - *Key ideas* (explained for a learner)
  - *Key works*
  - *Implications for us* (tied to the [design](../design/2026-11-30-v1-platform-design.md) and ADRs)
  - *Open questions*
  - *Sources*
- **Verified vs unverified.** A URL appears in Sources only if it was opened while researching or writing; every other work is cited in full without a link. Claims nobody has checked against a primary source are marked *(unverified)*.
- **Vendor claims are labeled as such.** Many benchmark numbers in this space come from the vendor whose product wins the benchmark.
- **Dates.** Each note carries the date it was last reviewed, and each source the date it was accessed.

## Reading list

| Note | Covers | Status |
|---|---|---|
| [Crawler architecture](crawler-architecture.md) | frontiers, politeness, the classic large-scale crawlers | reviewed 2026-11-30 |
| [Fetching and rendering](fetching-and-rendering.md) | when JavaScript matters, tiered fetching, HTTP caching | reviewed 2026-11-30 |
| [Content extraction](content-extraction.md) | boilerplate removal and main-content extraction | reviewed 2026-11-30 |
| [Classic web information extraction](classic-web-information-extraction.md) | wrapper induction, record segmentation, tables, structured data, typed values | reviewed 2026-11-30 |
| [Deterministic QA and weak supervision](deterministic-qa-and-weak-supervision.md) | answering questions without generation; combining noisy rules | reviewed 2026-11-30 |
| [LLM extraction economics](llm-extraction-economics.md) | why LLMs should write extractors rather than run on every page | reviewed 2026-11-30 |
| [Focused and LLM-guided crawling](focused-and-llm-guided-crawling.md) | prioritizing what to fetch next; knowing when to stop | reviewed 2026-11-30 |
| [Document parsing](document-parsing.md) | PDFs, papers and books; scholarly APIs | reviewed 2026-11-30 |
| [Deduplication and freshness](dedup-and-freshness.md) | MinHash/SimHash, conditional requests, recrawl policies | reviewed 2026-11-30 |
| [Source credibility](source-credibility.md) | credibility signals and the limits of LLM raters | reviewed 2026-11-30 |
| [Verification and attribution](verification-and-attribution.md) | what "grounded" means and how to check it cheaply | reviewed 2026-11-30 |
| [Agentic browsing](agentic-browsing.md) | web agents, and why they are the last escalation tier | reviewed 2026-11-30 |
| [LLM agent security](llm-agent-security.md) | prompt injection, the dual-LLM pattern, SSRF | reviewed 2026-11-30 |
| [Web standards and etiquette](web-standards-and-etiquette.md) | robots.txt, AI-usage signals, bot identity, archiving | reviewed 2026-11-30 |
| [Tools landscape](tools-landscape.md) | frameworks, Cloudflare, search APIs, and what we use | reviewed 2026-11-30 |

## Suggested reading order

1. **Learning how crawlers work:** start with *crawler architecture*, then *fetching and rendering*, then *content extraction*.
2. **Learning how to get structured data without an LLM:** continue with *classic web information extraction* and *deterministic QA and weak supervision*.
3. **Deciding where LLMs belong:** read *LLM extraction economics* and *focused and LLM-guided crawling*.
4. **Trusting the output:** *verification and attribution*, *source credibility*, *deduplication and freshness*, then *document parsing*.
5. **Operating responsibly and safely:** *web standards and etiquette*, *LLM agent security*, *agentic browsing*, and finally the *tools landscape*.
