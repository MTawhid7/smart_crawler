# Roadmap

The phases of the v1 rebuild, from the [v1 platform design](design/2026-11-30-v1-platform-design.md#6-development-strategy). Each phase delivers working, tested code; documentation (concept docs, ADRs, experiment reports); and measurable exit criteria. A phase is **done** only when its exit criteria are met on the [evaluation corpus](evaluation/corpus.md).

> The previous roadmap described the v0 prototype and marked features "Implemented" that had never run end to end; it is preserved in git history at tag `v0-prototype`. See the [assessment](assessment/2026-11-30-v0-prototype-assessment.md#31-features-marked-implemented-were-never-run-end-to-end).

## Phases

| Phase | Status | Engineering | Knowledge | Exit criteria |
|---|---|---|---|---|
| **0 Foundation** | **done** (2026-11-30) | git baseline + tag; tooling; deps; eval corpus spec | assessment, research notes, the design, ADRs, roadmap, eval methodology | docs complete & link-checked; tests green |
| **1 Walking skeleton (deterministic first)** | **in progress** (1A done; 1B built, awaiting the owner's gold review; [milestones](plans/2026-11-30-phase-1-overview.md), [fetch baseline](evaluation/results/2026-11-30-fetch-baseline.md)) | domain model + stores; capability registry/router/circuit breakers; URL normalization; policy gate; httpx + Playwright escalation; trafilatura/extruct/htmldate; Docling. **D mode:** page/link classifiers, pagination, structured-data/table/KV extractors, typed recognizers, schema field mapper, extractive answerer, open-source discovery + one non-LLM search adapter (optional key). **Then LLM layer:** `LLMClient` (Gemini) + ledger; gap-fill, generative answer, query planning. Five ops; CLI + MCP (`fetch_page`, `research`, `extract`); eval runner on recorded fixtures | provenance model; capability tiers; robots/etiquette; when JS matters; boilerplate & structured-data results; hallucination taxonomy | all five ops end-to-end **in D mode and in full mode**; invariants: 100% provenance, 0 policy violations (robots on autonomous requests, AI-usage signals, rate limits, paywall rule), 100% of `verified` labels confirmed by an independent checker, no committed data lost on crash, forced mid-job LLM failure degrades without aborting; baseline **degradation curve** (D vs D+A) recorded → targets set by ADR |
| **2 Crawl engine** | planned | durable frontier, per-host queues, priority, error-classified retries, robust resume, SimHash dedup, adaptive recrawl, template detection at scale, budgets; Cloudflare adapter + comparison | Mercator frontier; politeness; URL normalization; MinHash/SimHash; refresh theory; Cloudflare evaluation | polite 1–5k-page crawl; `kill -9` + resume, no loss/dupes; dedup & 304 rates |
| **3 Extraction depth** | planned | record segmentation (MDR/DEPTA-style); site recipes + example-driven induction + LLM-generated recipes + validation + drift detection; teaching loop (verified LLM outputs → recipes/aliases/labels); local tier `[local]` (GLiNER2, embeddings, small verifier); page-type-aware processing; long docs/books; scholarly APIs + GROBID; schema versioning | classic web IE & wrapper induction; weak supervision; document parsing | field P/R per page type in D, D+L, D+L+A on corpus + SWDE/PLAtE subsets; recipe pass-rate & drift alerts; LLM calls/page drop as recipes accumulate |
| **4 Research depth** | planned | LLM query planning + deterministic expansion; eval-chosen search provider(s); focused crawl + sufficiency stopping; AskMSR-style redundancy voting & answer typing; credibility engine v1; claim clustering + corroboration (lexical → entailment); freshness policies | classic QA & DeepQA-style evidence merging; credibility research; attribution research | citation precision, support rate, low-credibility share, freshness compliance — reported per tier |
| **5 Adaptivity** | planned | interactive agent tier (a11y tree, constrained actions, dual-LLM, cached scripts → recipes); learned per-host fetch strategy; classifiers distilled from LLM labels; optional Web Bot Auth | agentic browsing; agent security; distillation | success on interaction subset; 0 injection-driven out-of-scope actions |
| **6 Service & scale** | when needed | FastAPI, Postgres + object store, queue/workers, OpenTelemetry, schedules, Docker | distributed crawling ops | load test vs SLOs |

## Per-phase routine

1. Write the phase's implementation plan in [`plans/`](plans/README.md) after its design is settled.
2. Build it task by task, each task tested and committed.
3. Run the evaluation and publish a dated report in `evaluation/results/`.
4. Record any new decision as an ADR in [`decisions/`](decisions/README.md).
5. Close the phase with a [journal](journal/README.md) entry and update the Status column above.

## How this roadmap changes

The phases, their order and their exit criteria change only through an ADR that explains why — typically because an evaluation result showed that an assumption was wrong. The Status column is updated as phases complete.
