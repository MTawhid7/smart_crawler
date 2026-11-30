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

Further notes (document parsing, deduplication and freshness, source credibility, verification and attribution, agentic browsing, LLM agent security, web standards and etiquette, and the tools landscape) are added in Phase 0's next task.

## Suggested reading order

1. **Learning how crawlers work:** start with *crawler architecture*, then *fetching and rendering*, then *content extraction*.
2. **Learning how to get structured data without an LLM:** continue with *classic web information extraction* and *deterministic QA and weak supervision*.
3. **Deciding where LLMs belong:** read *LLM extraction economics* and *focused and LLM-guided crawling* last.
