# Phase 1 (Walking skeleton, deterministic first): milestone map

Phase 1 is too large for one plan: its later tasks would be planned before the earlier ones have taught us anything. It is split into eight milestones, each delivering working, tested software on its own. Each milestone gets its own implementation plan in this folder, written when the milestone starts.

**Spec:** the [v1 platform design](../design/2026-11-30-v1-platform-design.md), §5 and §6 (the Phase 1 row), with ADRs [0005](../decisions/0005-provenance-first-data-model.md), [0006](../decisions/0006-tiered-fetching.md), [0007](../decisions/0007-llm-usage-policy.md), [0008](../decisions/0008-crawler-etiquette.md), [0009](../decisions/0009-sqlite-first-storage.md), [0011](../decisions/0011-deterministic-first-walking-skeleton.md) and [0012](../decisions/0012-capability-tiers-graceful-degradation.md).

## Milestones

| # | Milestone | Delivers | Done when |
|---|---|---|---|
| **1A** | [Fetch spine](2026-11-30-phase-1a-fetch-spine.md) | the `fetch` operation end to end in D mode: settings and bot identity, domain model, URL normalization, network (SSRF) guard, SQLite + blob storage, HTTP fetching, robots.txt and AI-usage signals, the policy gate, HTML and plain-text processing with paywall and challenge handling; `smart-crawler fetch` | end-to-end tests over synthetic sites pass; `make check` green |
| **1B** | [Evaluation harness](2026-11-30-phase-1b-evaluation-harness.md) | corpus manifest (48 cases), synthetic fixtures, `scripts/record_fixtures.py`, a replay transport, drafted gold with the verbatim checker and the seeded 20% sample, `fetch` metrics, the independent provenance checker, the first `fetch` baseline report | the project owner has spot-checked the sample; the baseline report is in `docs/evaluation/results/` |
| **1C** | Capabilities, browser tier, PDFs | CapabilityRegistry, StrategyRouter and circuit breakers; Playwright tier 2 with the sufficiency check; PDF processing; `capabilities_used` and `degraded` on every output | fetch-tier accuracy measured on the JS cases; PDF cases processed; removing a capability degrades a run instead of failing it |
| **1D** | Deterministic extraction | page-type and link classifiers, pagination detection, tables, key-value pairs, typed recognizers, schemas and the field mapper, Evidence with span grounding; the `extract` operation | field precision/recall baseline per page type in D mode; every `verified` label confirmed by the independent checker |
| **1E** | Ingest and watch | a Phase-1 frontier (SQLite, scope, sitemaps and feeds), chunking and FTS5; `ingest`; conditional GET, SimHash and `ChangeReport`; `watch` | a small polite ingest with 0 policy violations; change-class accuracy on the gold change pairs |
| **1F** | Research, deterministic | open-source discovery (Wikipedia, arXiv, OpenAlex, Crossref), one non-LLM search adapter (key optional), BM25 passages, the extractive answerer, `EvidenceBundle`; `research` | extractive-answer hit rate baseline; coverage warnings when discovery is limited |
| **1G** | LLM layer | the `LLMClient` port, Gemini adapter, versioned prompts, cost ledger and response cache; gap-fill, generative answers with verified citations, query planning | the D vs D+A degradation curve; a forced mid-job LLM failure degrades without aborting |
| **1H** | Interfaces and phase close | the MCP server (`fetch_page`, `research`, `extract`), the CLI for all five operations, the Phase 1 evaluation report, the targets ADR, the journal entry | every Phase 1 exit criterion in the [roadmap](../roadmap.md) is met |

The order follows reuse: everything depends on 1A; 1B measures every later milestone; the LLM layer comes after every deterministic path exists, as [ADR 0011](../decisions/0011-deterministic-first-walking-skeleton.md) requires.

## Decisions taken while splitting the phase

- **PDF parsing in the deterministic floor (1C).** The design names Docling for PDFs, but Docling's standard install pulls in PyTorch and downloads layout models from Hugging Face on first use. That breaks the floor's rule of "no model downloads" ([ADR 0012](../decisions/0012-capability-tiers-graceful-degradation.md)). 1C therefore uses a pure-Python PDF parser (pypdf) in the D tier, keeping page-level provenance. The project owner wants Docling as the advanced parser in the L tier, an optional extra. pypdf cannot handle two cases that matter for research use:
  - papers with complex LaTeX notation and equations;
  - scanned books, which need OCR.

  1C records this in an ADR. The Docling adapter lands with the document-parsing work of Phase 3, or earlier if the 1B corpus shows pypdf failing on these cases.
- **When v0 code leaves the tree (1E).** The design's `frontier` and `discovery` packages would shadow v0's `frontier.py` and `discovery.py`, and v0's `crawler.py` imports both. v0 is therefore removed as a whole at the start of 1E, together with its 16 tests. v0 stays available at tag `v0-prototype`, and the assessment's `file:line` citations refer to that tag. Until then, no v1 module may reuse a v0 module name: `agent`, `browser`, `config`, `crawler`, `discovery`, `documents`, `extractor`, `frontier`, `main`, `retry`.
- **The live contact URL (before 1B).** Live fetching refuses to run without `SMART_CRAWLER_CONTACT_URL` ([ADR 0008](../decisions/0008-crawler-etiquette.md)). 1A needs no live fetching, because its tests use in-process transports. 1B records fixtures from the live web, so the project owner sets the contact URL, to the GitHub repository URL, before 1B starts.
