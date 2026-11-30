# Smart Crawler v1 — Platform Design

Status: approved 2026-11-30.

## Context

The project owner wants two outcomes of equal weight:
1. A production-quality acquisition layer that any LLM app can call for **accurate, fresh, credible, provenance-rich** information.
2. A structured learning/research project whose documentation explains *why* every design choice was made.

They asked for three things: a critical evaluation of the Antigravity-built prototype in this repository, a survey of research and tools (including Cloudflare), and a development strategy. They explicitly asked for "not a premature implementation plan."

**Decided by the project owner (design session):**
1. **Serve all four job types:** research Q&A with citations, knowledge-base ingestion, structured data extraction, change monitoring.
2. **"Own the core":** we write the pipeline, frontier, provenance store and intelligence layers, and borrow proven libraries for commodity work. Cloudflare, Firecrawl and Crawl4AI are only optional plug-ins and test baselines.
3. **A deterministic layer that works without LLMs.** Navigation, extraction and organization must work with conventional algorithms, heuristics and rules when LLMs are unavailable, API keys are missing, or quotas run out. The deterministic and LLM approaches complement each other, and the system **degrades gracefully** rather than becoming unusable.
4. **Test gold:** Claude drafts the gold answers (a different model family from the Gemini pipeline). Scripts verify that every gold quote exists in its page. The project owner reviews ~20% and settles disputes.
5. **Compliance is "RFC-only":** robots.txt rules for our own bot name and `*` are obeyed for all *autonomous* crawling. One-off pages a user explicitly asks for skip robots.txt, like a browser visit. Always fixed: an honest bot name, no bypassing bot protection, never extracting hidden paywalled text, and honoring explicit AI-usage signals (Content Signals, IETF AI preferences).
6. **Languages:** the deterministic layer is English first; other languages are added later as data files.
7. **Repo:** public on GitHub under **Apache-2.0**. The repo URL is the bot's contact link.

**What executing this plan does (Phase 0):**
- Preserve the prototype under git.
- Write the assessment, research knowledge base, this design, ADRs, evaluation methodology and roadmap into `docs/`.
- Set up engineering tooling.
- Stop for review. The Phase 1 implementation plan is written afterwards with `superpowers:writing-plans`.

---

## 1. Assessment of the v0 prototype

Full assessment with file-and-line evidence: [v0 prototype assessment](../assessment/2026-11-30-v0-prototype-assessment.md).

**What exists:**
- **Size and history:** 1,681 LOC in `src/smart_crawler/` (11 modules) plus 370 LOC of tests; 16/16 tests pass. Built in one ~45-minute session (2026-11-30, 12:23–13:06). Not a git repo.
- **Flow:** `main.py` → `run_smart_crawl` (`crawler.py:354`) → optional Gemini search grounding (`discovery.py`) → SQLite BFS frontier (`frontier.py`) → N threads, each running its own Chrome Canary (`browser.py`). Per page, up to `max_steps` iterations of `snapshot()` → `GeminiCrawlAgent.decide()`, which extracts items **and** picks scroll/click/goto/done. Items are held in memory and written only at the end.
- **PDFs:** sent whole to Gemini (`agent.py:149`).
- **Model:** `gemini-4-hydrogen` (real; released Nov 2026). The model isn't the problem; the hard coupling to it is. **There is no path that works without Gemini.** Every extraction and navigation decision goes through the LLM.

**Headline findings:**
1. **Never validated end-to-end.** The only real run (`data/smart_crawl/nasa_planets`, 12:35) predates all Milestone 1–5 code (12:48–13:06). Its DB lacks `local_document_path`, and none of `crawl_state.db`, `pages/`, `report.md` or `documents/` exist. Tests cover helpers only.
2. **Anti-hallucination exists only in the prompt.**
   - `evidence_quote` is never checked against the page.
   - `source_url` comes from LLM output (`crawler.py:140-157`).
   - `target_url` and image URLs are never validated (`crawler.py:338-351`).
   - `docs/CONCEPTS.md §3` claims protections the code doesn't have.
3. **Inverted cost model.**
   - An LLM call happens on every step of every page, each re-sending ~24k chars (`agent.py:72-107`).
   - Scroll steps re-send identical text.
   - Every URL loads in a full browser: Chrome Canary (a nightly build), headful by default, one browser process per thread.
4. **Content blind spots.**
   - Snapshots always start from the top of the page and are truncated at 24k chars (`browser.py:249`, `extractor.py:108`), so later text is never seen.
   - Only the first 60 interactive elements are captured.
   - The homegrown extractor drops link URLs, collapses whitespace inside `<pre>`, flattens ordered lists, and ignores metadata.
5. **Durability and concurrency defects.**
   - Results are written only at the end of a run, so a crash loses them; `--resume` reloads a file that was never written.
   - URLs marked `in_progress` are never re-queued (`frontier.py:188-203`).
   - The PDF download and Gemini call run inside the global lock (`crawler.py:329-347, 432-433`), serializing all workers.
   - Prior state is deleted silently (`crawler.py:96`, `frontier.py:149`).
6. **Politeness and compliance gaps.**
   - CPython `robotparser` matches paths with `startswith`, so it has no wildcard support and uses first-match semantics, not RFC 9309's (verified at `robotparser.py:229`).
   - Its `urlopen` call has **no timeout** (`:63`), and the crawler treats network errors as "allowed".
   - Clicks, sitemaps and images bypass the robots, scope and rate-limit checks.
   - The browser spoofs a Chrome UA.
   - Crawl-delay and AI-preference signals are ignored.
7. **Security.** Page text and navigation authority share one LLM call, which opens the door to prompt injection. There is no SSRF guard.
8. **Data model too shallow.**
   - One flat table; schema-less `fields_json`; dedup on (LLM-chosen title, URL).
   - No fetch time, final URL, status, hash, snapshot, or model version recorded.
   - No chunks for retrieval.
   - Cache filenames collide across sites, silently reusing the wrong file (`documents.py:36-38`, `crawler.py:50-55`).
9. **Not embeddable, no hygiene.**
   - Prints to stdout and is sync-only; no API or MCP surface.
   - No git, lint, type-check, CI, logging or cost metrics.
   - `pydantic` is used but undeclared.
10. **Smaller issues:**
    - No URL normalization.
    - Retries hit non-transient errors and ignore `Retry-After`.
    - `response.text=None` crashes the run.
    - PDF detection relies on the URL suffix only.
    - `max_pages` ignores click-navigations.
    - Defaults are inconsistent.

**Maturity (0–5):**

| Area | Score |
|---|---|
| Fetching | 1 |
| Crawl management | 1.5 |
| Content processing | 1 |
| Extraction | 1.5 |
| Operation without an LLM | 0 |
| Verification/credibility | 0.5 |
| Provenance | 1 |
| Freshness | 0 |
| Interfaces | 0.5 |
| Reliability | 0.5 |
| Tests | 1 |
| Docs | 1 |

**Verdict:** a useful spike but the wrong foundation. **Rebuild the core; salvage ideas and tests, not structure.**

**Salvage:**
- the frontier table and resume semantics (fixed)
- `parse_sitemap_xml`
- `matches_scope`
- the rate-limiter concept
- `with_retry` (plus error classes)
- the Pydantic structured-output pattern
- element indexing in `snapshot()` (for the Phase 5 agent)
- existing tests
- the NASA run as the first eval case

## 2. Goals, non-goals, anti-goals, constraints

**Goals:**
- **G1:** Five operations on a shared core: `fetch`, `research`, `ingest`, `extract`, `watch`.
- **G2:** Every output traces to an immutable snapshot, and every extracted value to a character span in it.
- **G3:** Polite and compliant by construction (§5.5):
  - RFC 9309 robots.txt for autonomous crawling.
  - Explicit AI-usage signals and per-host rate limits for every request.
  - No circumventing paywalls or bot protection.
- **G4:** Embeddable through a Python API, a CLI and an MCP server.
- **G5:** Intelligence that can be measured with an evaluation harness.
- **G6:** Docs that evolve with the code.
- **G7:** **Every operation works with no LLM and no API keys.** LLMs raise quality when available; losing them lowers quality but never breaks the system.

**Non-goals (for now):**
- Multi-tenant SaaS
- A distributed cluster
- Training frontier models
- Account logins
- Video/audio understanding
- Dashboards

**Anti-goals (failure even if it "works"):**
- Any operation unusable without an LLM or API key.
- A deterministic path that rots because it only runs as a fallback.
- Outputs marked "verified" that aren't found in the source.
- Bot-protection evasion.
- An LLM in commodity paths.
- Features declared done without an end-to-end eval run.
- Silent data loss or silent degradation.
- A single "credibility score" presented as truth.
- Vendor lock-in in the domain model.
- Unmanaged, hand-coded per-site selectors.

**Constraints:**
- Python 3.12, asyncio, `uv`, macOS dev machine.
- A Gemini key exists. The default LLM is `gemini-4-hydrogen`, behind a provider-agnostic port.
- Local-first: SQLite plus the filesystem.
- **Deterministic floor:** pure-Python libraries only, no model downloads, no paid APIs.
- Optional local-model tier (CPU, no keys) and API tier.
- Free and self-hosted by default.
- Honest bot identity: `SmartCrawler/<version> (+<GitHub repo URL>)`. Live fetching refuses to start until the contact URL is configured. **Never default the contact to the project owner's personal email.**
- Public repository under Apache-2.0: no secrets or local paths committed; only redistributable test pages committed.
- English first for language-specific rules (dictionaries, pagination words, date/number formats). Every document's language is detected and recorded.

## 3. Approaches considered

**Foundation (project owner picked option 1):**
1. **Own the core.** Deepest learning; full control of span-level provenance.
2. **Build on Crawl4AI or Crawlee.** Fast to broad capability, but the framework's model and churn shape ours.
3. **Managed acquisition (Cloudflare plus a search API).** Usage costs and vendor limits, and the least learning.
4. **Rejected:** patching v0 in place, and Scrapy (its callback design fits poorly).

**Deterministic and LLM relationship (one sensible way; it follows from the project owner's direction):**
- **Chosen: a deterministic floor with an LLM enhancement layer.**
  - Deterministic strategies always run first.
  - When available, the LLM fills gaps, arbitrates conflicts and *teaches* the deterministic layer by inducing reusable rules, extending field dictionaries and labeling training data.
  - Every LLM role has a deterministic fallback.
- **Rejected: two parallel pipelines with a switch.** Logic gets duplicated, the deterministic path rots, and the two never learn from each other.
- **Rejected: LLM-first with a deterministic fallback only on failure.** Cost stays high and the fallback is rarely exercised, so it breaks unnoticed.

**Compliance (project owner picked "RFC-only"):**
- Obey robots.txt for our name + `*` during autonomous crawling; one-off pages a user requests skip robots.txt.
- Not chosen: *purpose-aware* (also honor named-AI-bot rules that match our purpose) and *strict* (honor all named-AI-bot rules). Both are recorded in ADR 0008.

## 4. Research synthesis (→ design implications)

| Area | Key works / facts | Implication |
|---|---|---|
| Crawler architecture | Mercator '99, IRLbot '08, Olston & Najork '10, BUbiNG '14, Heritrix, Nutch, StormCrawler | Priority queues plus per-host politeness queues; URL-seen and content-seen tests; durable state |
| Fetch & render | Crawlee adaptive crawler (~10% sampling); Cloudflare `render:false`; Markdown for Agents ('26); llms.txt | Tiered fetching; a browser only when needed |
| Main-content extraction | Boilerpipe '10, jusText, CETR '10, trafilatura; WCXB '26 (F1 ≈0.79 trafilatura vs ≈0.83 MinerU-HTML; varies by page type); PACE '26 | Deterministic default, evaluated per page type |
| **Classic web IE / wrapper induction** | Kushmerick '97, STALKER '99, RoadRunner '01, ExAlg '03, **MDR '03**, **DEPTA '05**, VIPS '03; surveys: Chang et al. '06, Ferrara et al. '14; Scrapely and AutoScraper (example-driven, apparently unmaintained); `mdr` port (old) | Implement our own record segmentation and example-driven wrapper induction, using these as references |
| **Web tables & structured data** | WebTables '08; schema.org / JSON-LD / microdata / OpenGraph (extruct) | Structured data first: the most reliable deterministic source |
| **Typed-value recognition** | dateparser, htmldate, price-parser, quantulum3/pint, phonenumbers, usaddress | Rule-based typed recognizers and normalizers per schema field type |
| **Weak supervision** | Snorkel '17; Evaporate VLDB'23 (aggregates many generated extractors) | Combine many noisy deterministic extractors into calibrated confidence; turn LLM outputs into training data |
| **Classic QA without generation** | TREC QA, AskMSR '02 (web redundancy + answer-type filtering), IBM DeepQA '10 (many scorers + evidence merging) | Deterministic research mode: passage retrieval + answer-type matching + redundancy voting, extractive answers |
| LLM extraction economics | AutoScraper '24 (8.27 s → 0.30 s/page), Co-Scraper '26, indirect-extraction study '25 | Use the LLM to *write* rules once, then run them deterministically |
| **Local small models** | GLiNER2 (EMNLP '25; 74–205M params, CPU, schema-driven `extract_json`) | Optional offline tier for NER and extraction without keys |
| Structured-IE benchmarks | SWDE '11 (80 sites, 124k pages), PLAtE '22 (list pages), WebSRC, LiveWeb-IE '26, AXE '26 | External yardsticks alongside our own corpus (check licenses) |
| Focused crawling | Chakrabarti '99, Craw4LLM '25, Neural Prioritisation '25, Crawl4AI adaptive stopping | BM25 relevance drives priority; LLM triage is optional |
| Documents | Docling (MIT), Marker, MinerU, olmOCR; GROBID | Parser adapters; evaluate on our own corpus; page-level provenance |
| Dedup & freshness | MinHash '97, SimHash '02, Manku '07; Cho & Garcia-Molina; RFC 9110/9111; OwlerLite '26 | Hashes plus SimHash, conditional GET, change-rate estimation, `as_of` |
| Credibility | LLM raters mislabel ~77% of reliable sources ('25); AuthorityBench '26; TREC DRAGUN '25 | Transparent, mostly deterministic signals plus policy; the LLM is one optional signal |
| Verification | AIS, ALCE, RARR, FActScore, SAFE, CoVe, MiniCheck '24 | Deterministic span grounding always; entailment when a model is available |
| Agentic browsing & security | WebArena, Mind2Web, BrowseComp; CaMeL '25; Chrome alignment critic | Agent as the top escalation tier only; dual-LLM boundary |
| Standards | RFC 9309, sitemaps, OpenSearch descriptors, llms.txt, IETF aipref draft-08, Content Signals, Web Bot Auth, WARC | Honest UA, Protego, honor content signals, OpenSearch for deterministic site search |

**Cloudflare (verified against docs, Nov 2026).** The product is "Browser Run".
- **`/crawl`** (beta since Mar 2026): async jobs of up to 100k pages; sitemap and link discovery; html/markdown/json output (JSON uses Workers AI); `render:false`, `maxAge`, `modifiedSince`, include/exclude globs, Content Signals; honors robots and crawl-delay; does not bypass bot protection; results deleted after 14 days.
- **Quick Actions:** `/content`, `/markdown`, `/json`, `/links`, `/scrape`, `/snapshot`.
- **Pricing:** Free gets 10 browser-minutes/day and 5 crawls/day of ≤100 pages. Paid includes 10 browser-hours/month, then $0.09/hour.
- **Gaps:** no credibility scoring, corroboration or span provenance; retention limits.
- **Our use:** a Phase 2 adapter and eval baseline.

## 5. Target architecture

**Principles:**
1. Deterministic by default, LLM where it pays.
2. Provenance is a first-class type.
3. Ports and adapters.
4. Durable, idempotent stages.
5. Policy enforced in code.
6. Untrusted content never holds capabilities.
7. Evaluation-driven.
8. Simple implementations behind scalable interfaces.
9. Docs as code.
10. **Capability-aware: every step has a strategy that needs no LLM or key.**

```
Interfaces: Python API · CLI · MCP server · (Phase 6) HTTP API
   │ Job(kind, goal/targets, scope, schema, purpose, policy, llm_policy, budget)
Orchestrator (asyncio; budgets) ── CapabilityRegistry + StrategyRouter (keys, quotas, circuit breakers, offline mode)
 ├─ Discovery   SearchProvider port (non-LLM search API; Gemini grounding = LLM-tier provider) · open sources
 │              (Wikipedia/Wikidata, arXiv, OpenAlex, Crossref) · sitemaps/RSS/llms.txt/OpenSearch · link extraction
 ├─ Navigator   deterministic page-type & link classifiers · pagination · interaction handlers · [LLM triage, opt.]
 ├─ Frontier    URL normalization · seen-set · priority (BM25 relevance) · per-host politeness · recrawl schedule
 ├─ Policy gate request class (user-initiated | autonomous) → robots.txt for autonomous only (Protego, pinned past
 │              ReDoS fix; RFC 9309 status rules, 500 KiB cap, caching, crawl-delay) · AI-usage signals, paywall rule,
 │              scope, SSRF, per-host rate limits and size/time limits for every request
 ├─ Fetch       tier 1 httpx → tier 2 Playwright (on sufficiency-check failure) → tier 3 agent (Phase 5, LLM)
 ├─ Snapshots   content-addressed blobs + headers + redirect chain; optional WARC  ← enables re-extraction later
 ├─ Processing  type sniffing → HTML: trafilatura + extruct + htmldate | PDF: Docling → Document (markdown + blocks + offsets)
 ├─ Extraction  deterministic extractors → field mapper → [LLM gap-fill / arbitration, opt.] → merge + confidence
 ├─ Verify      span grounding + value-in-quote (always) · lexical corroboration · [entailment, opt.]
 ├─ Answering   extractive answerer (always) · [generative answerer with cited sentences, opt.]
 └─ Quality     deterministic credibility signals + user policy · freshness · [LLM signal, opt.]
Storage: SQLite (WAL) via repositories · blob dir · FTS5 · recipe store · run ledger (events, costs, degradations)
```

### 5.1 Capability tiers & graceful degradation
- **Tiers:**
  - **D (deterministic floor):** always on. Rules, heuristics and classic algorithms.
  - **L (local models):** optional extra `[local]`, CPU-only, offline, no keys. GLiNER2 for schema extraction/NER, sentence embeddings for relevance, a small NLI/MiniCheck-class verifier, an optional local LLM via Ollama.
  - **A (API services):** optional. LLM APIs and search APIs.
- **CapabilityRegistry:**
  - Detects keys and installed extras at startup.
  - Tracks failures: 429s, long `Retry-After`, quota and auth errors. These open a per-provider **circuit breaker** with cool-down.
  - Supports a forced `offline`/`--no-llm` mode.
- **StrategyRouter:** each step (classify page, rank links, extract field, answer, verify) declares strategies ordered by preference, each with its required capabilities. The router picks the best available one. If a provider fails mid-job, the job continues on the next tier.
- **`llm_policy` per job:**
  - `off`: D/L only.
  - `gap_fill` (default): LLM only for missing or low-confidence fields and ambiguous decisions.
  - `verify`: LLM also cross-checks deterministic outputs.
  - `full`: LLM extracts everything, D cross-checks.
- **Never silent:**
  - Every value records its `method` and `confidence`.
  - Every output records `capabilities_used` and a `degraded` flag.
  - Job reports list degraded steps.
  - Degraded items can be **re-enriched later from stored snapshots without refetching**, which the provenance-first design makes possible.

### 5.2 Deterministic layer: three levels of specificity
1. **Generic heuristics (zero config, any site):**
   - Page-type classification: article, listing, product/entity, docs, forum, search results, data table, login/paywall, error/soft-404. Rules over features: schema.org/og type, URL patterns, text- and link-density, repeated-block count, `<article>`/`<time>`/byline presence, pagination, forms, status.
   - Link classification: content, pagination, taxonomy, utility, external, asset. Uses DOM landmarks plus **template detection** (links repeated across a host's pages), anchor and URL patterns, `rel` attributes, and BM25 relevance to the goal.
   - Pagination: `rel=next`, multilingual "next" patterns, URL parameter increments; load-more and infinite scroll in the browser tier, with caps.
   - Interaction handlers: consent-banner rules, expanding accordions and tabs (`aria-expanded`), lazy loading, site search through **OpenSearch** descriptors.
   - Structure extractors:
     - JSON-LD / microdata / RDFa / OpenGraph, normalized to schema.org
     - HTML tables, including colspan/rowspan and header detection
     - key-value pairs (`<dl>`, "Label: value", two-column spec tables, infoboxes)
     - **record segmentation** for listing pages (MDR/DEPTA-style repeated-subtree detection)
     - typed recognizers and normalizers (dates→ISO 8601, prices→amount+currency, quantities+units, phones→E.164, emails, URLs, DOI/ISBN/arXiv IDs)
2. **Schema-guided mapping (per job):**
   - A user schema (JSON Schema or Pydantic) supplies field types, descriptions, and optional aliases, patterns, examples and selectors.
   - The field mapper scores candidates from all extractors on four things: source prior, label/alias similarity, type validity, and DOM proximity to the record's title.
   - It picks the best candidate, verifies the span, and records confidence.
   - Conflict precedence without an LLM: verified structured data > recipe > table/KV > record segmentation > heuristic.
   - An alias dictionary (e.g., `price` → `offers.price`, "Cost", "Preis") ships with defaults and grows over time.
3. **Site recipes (per site/template):**
   - Declarative, versioned YAML rules: start URLs, link patterns, pagination rule, field selectors, interactions, plus a template fingerprint.
   - Recipes can come from three sources:
     - **hand-written** for high-value sites
     - **induced from examples** (user-provided values, or values from verified LLM extractions)
     - **LLM-generated**
   - All recipes are validated by deterministic re-execution on held-out fixture pages before use.
   - **Drift detection:** if field coverage drops or the template fingerprint changes, the recipe is re-induced or flagged.
   - Managed rules like these give determinism without the brittleness of hand-coded selectors in code.

### 5.3 How the LLM complements, and each fallback

| LLM role | What it adds | Deterministic fallback |
|---|---|---|
| Gap-fill | fields D couldn't find (span-verified) | leave null + `missing` flag |
| Arbitration | resolves conflicting candidates | precedence rules + confidence |
| Teaching | induces/repairs recipes, proposes aliases, labels pages for classifiers | existing recipes; induction from user examples |
| Navigation triage | ranks ambiguous links; drives interactive agent (Phase 5) | heuristic link scores; recipes |
| Query planning | decomposes questions into searches | keyword/noun-phrase expansion rules |
| Synthesis | generative answer with cited sentences | extractive answer (top passages + answer-type matches) |
| Verification | entailment for paraphrases | quote/span grounding; lexical corroboration |
| Credibility | one extra signal | transparent signal scoring + policy lists |

**Research without any keys:**
- Discovery uses open sources: Wikipedia/Wikidata, arXiv, OpenAlex, Crossref, PubMed, site OpenSearch, and configured trusted-source sitemaps and feeds.
- General web search needs a search API key. We never scrape search-engine result pages.
- The bundle carries a coverage warning when discovery is limited to open sources.
- Gemini grounding ties discovery to the LLM, so a **non-LLM search provider** is what keeps research alive when the LLM is down.

### 5.4 API and data contracts
**API:** `Acquirer.fetch(url) → Document`, `.research(question, policy) → EvidenceBundle`, `.ingest(sources, scope, budget) → IngestResult`, `.extract(targets, schema) → list[Record]`, `.watch(targets) → ChangeReport`. The CLI and MCP tools mirror these.
- **`Snapshot`:** sha256 id, request/final URL, redirects, status, headers, fetched_at, tier, blob path.
- **`Document`:** snapshot ref, canonical URL, type, page type, title, authors, published/modified dates, language, markdown, blocks with offsets, outlinks (classified), structured data, tables, key-value pairs, segmented records, typed entities, simhash, version lineage.
- **`Evidence`:** doc id, URL, quote, char span, snapshot hash, verification {status `verified`|`fuzzy`|`unverified`, method, score}, retrieved_at.
- **Field values:**
  - Carry `{value, normalized, method, confidence, evidence[]}`.
  - `method` is one of `jsonld | microdata | table | kv | records | recognizer | recipe:<id>@<ver> | heuristic | gliner | llm:<model>@<prompt-ver>`.
- **`Record`:** schema id/version plus field values.
- **`EvidenceBundle`:** question; ranked passages; extractive answer candidates; optional generative answer with every sentence cited; sources and signals; warnings (conflicts, stale, blocked, coverage); `capabilities_used`; `degraded`; usage.
- **`ChangeReport`:** unchanged (304 or same hash), minor or major (by SimHash distance), plus a diff summary.
- **Honesty rules:**
  - A value is `verified` only if its quote is found in the processed snapshot text (after normalization) and any numbers or dates in the value appear in that quote.
  - Weaker matches are labeled `fuzzy` or `unverified`; strict mode drops them.
  - `source_url` always comes from the fetch record, never from the LLM.
  - LLMs that read page content get no tools, and the crawler follows only links that were parsed from the page.

### 5.5 Compliance policy (project-owner decision: "RFC-only")
- **Request class is decided by the system, never by a caller flag.**
  - *User-initiated:* a one-off fetch of a URL the caller supplied (`fetch`, MCP `fetch_page`, the initial URLs of `extract`), with no link-following and no scheduling.
  - *Autonomous:* everything the system discovers or schedules (`ingest`, `watch`, `research` fetches, links and pagination followed by `extract`).
- **robots.txt (our product token + `*`)** applies to autonomous requests:
  - RFC 9309 status handling: 4xx = no restrictions; 5xx or network failure = assume disallow and retry later.
  - Crawl-delay is honored.
  - Rules aimed at other named bots (GPTBot, ClaudeBot, …) are not applied.
- **Every request:**
  - **AI-usage signals:** honors Content Signals in robots.txt (`ai-input=no` blocks our use, since all our jobs are `ai-input` and we never train) and IETF AI-preference attachments where present. For user-initiated fetches, robots.txt is still fetched, but only for these signals.
  - **Paywall rule:** text marked `isAccessibleForFree: false` is never extracted; we keep only the free portion and metadata, flagged.
  - **No bot-protection bypass:** challenge pages are recorded as `blocked`, never solved.
  - Also applied: SSRF guard, per-host rate limits, size/time limits.
- **Loophole guard:** if a caller makes more than N user-initiated requests to one host within a window, the rest are treated as autonomous. One-off exemptions can't become a crawl.
- **Provenance:** each snapshot records its request class, the robots decision, and the signals seen.
- **Alternatives:** purpose-aware and strict were considered; ADR 0008 records them and the trade-off. The policy lives in one place, so it can be tightened later in one change.

**Package layout (grows in place; v0 modules are deleted as replacements land; v0 is preserved by a git tag):** `src/smart_crawler/`:
- `domain`, `capabilities`, `policy`
- `discovery`, `navigate`, `frontier`, `fetch`
- `storage`, `process`, `dedup`
- `extract/{structured, tables, kv, records, recognizers, recipes, mapping, llm}`
- `verify`, `answer`, `quality`, `llm`
- `orchestration`, `interfaces`, `observability`

## 6. Development strategy

**Sequencing (design decision):**
1. A **deterministic-first walking skeleton**: a thin working path for every operation, built in D mode *first*.
2. Then the LLM layer on top, within the same phase.
3. Then deepen the layers in order of reuse.

This forces a capability-agnostic architecture from day one and gives the eval harness a no-LLM baseline, so the LLM's marginal value is measured, not assumed. It also avoids v0's failure mode of features marked done that never ran end to end.

| Phase | Engineering | Knowledge | Exit criteria |
|---|---|---|---|
| **0 Foundation** *(this plan)* | git baseline + tag; tooling; deps; eval corpus spec | assessment, research notes, this design, ADRs, roadmap, eval methodology | docs complete & link-checked; tests green |
| **1 Walking skeleton (D-first)** | domain model + stores; capability registry/router/circuit breakers; URL normalization; policy gate; httpx + Playwright escalation; trafilatura/extruct/htmldate; Docling. **D mode:** page/link classifiers, pagination, structured-data/table/KV extractors, typed recognizers, schema field mapper, extractive answerer, open-source discovery + one non-LLM search adapter (optional key). **Then LLM layer:** `LLMClient` (Gemini) + ledger; gap-fill, generative answer, query planning. Five ops; CLI + MCP (`fetch_page`, `research`, `extract`); eval runner on recorded fixtures | provenance model; capability tiers; robots/etiquette; when JS matters; boilerplate & structured-data results; hallucination taxonomy | all five ops end-to-end **in D mode and in full mode**; invariants: 100% provenance, 0 policy violations (robots on autonomous requests, AI-usage signals, rate limits, paywall rule), 100% of `verified` labels confirmed by an independent checker, no committed data lost on crash, forced mid-job LLM failure degrades without aborting; baseline **degradation curve** (D vs D+A) recorded → targets set by ADR |
| **2 Crawl engine** | durable frontier, per-host queues, priority, error-classified retries, robust resume, SimHash dedup, adaptive recrawl, template detection at scale, budgets; Cloudflare adapter + comparison | Mercator frontier; politeness; URL normalization; MinHash/SimHash; refresh theory; Cloudflare evaluation | polite 1–5k-page crawl; `kill -9` + resume, no loss/dupes; dedup & 304 rates |
| **3 Extraction depth** | record segmentation (MDR/DEPTA-style); site recipes + example-driven induction + LLM-generated recipes + validation + drift detection; teaching loop (verified LLM outputs → recipes/aliases/labels); local tier `[local]` (GLiNER2, embeddings, small verifier); page-type-aware processing; long docs/books; scholarly APIs + GROBID; schema versioning | classic web IE & wrapper induction; weak supervision; document parsing | field P/R per page type in D, D+L, D+L+A on corpus + SWDE/PLAtE subsets; recipe pass-rate & drift alerts; LLM calls/page drop as recipes accumulate |
| **4 Research depth** | LLM query planning + deterministic expansion; eval-chosen search provider(s); focused crawl + sufficiency stopping; AskMSR-style redundancy voting & answer typing; credibility engine v1; claim clustering + corroboration (lexical → entailment); freshness policies | classic QA & DeepQA-style evidence merging; credibility research; attribution research | citation precision, support rate, low-credibility share, freshness compliance — reported per tier |
| **5 Adaptivity** | interactive agent tier (a11y tree, constrained actions, dual-LLM, cached scripts → recipes); learned per-host fetch strategy; classifiers distilled from LLM labels; optional Web Bot Auth | agentic browsing; agent security; distillation | success on interaction subset; 0 injection-driven out-of-scope actions |
| **6 Service & scale** *(when needed)* | FastAPI, Postgres + object store, queue/workers, OpenTelemetry, schedules, Docker | distributed crawling ops | load test vs SLOs |

**Evaluation harness (`eval/`):**
- **Corpus:** a versioned manifest of ~40–60 cases across page types (news, docs, JS SPA, listing, product, forum, Wikipedia, gov, PDF paper, long-form, robots-disallowed, bot-protected), recorded as offline fixtures.
- **Gold data:**
  - main-content sentences to include and exclude
  - metadata
  - schema records
  - Q&A with supporting quotes
  - change pairs
- **Tiers:** every case runs in **D, D+L, D+L+A**. The difference between tiers is the **degradation curve**.
- **Run modes:** *replay* (deterministic, CI, needs no keys) and *live* (periodic, costs money).
- **External subsets:** SWDE and PLAtE, where licenses allow.
- **Reports:** dated, in `docs/evaluation/results/`.
- **Gold production (project-owner decision):**
  - Claude drafts gold from fixtures following `docs/evaluation/annotation-guidelines.md`.
  - Scripts check that every gold quote and value exists in its fixture.
  - The project owner reviews a ~20% sample plus all disputed items; reviewed items are marked `human-verified`.
  - When a pipeline configuration uses a Claude model, only the `human-verified` subset arbitrates, to avoid shared blind spots.
- **Fixture licensing (public repo):** commit only redistributable pages, each with a license/attribution record:
  - Wikipedia (CC BY-SA)
  - US federal public-domain pages
  - openly licensed papers
  - our own synthetic pages for JS, listing, paywall and robots edge cases

  Everything else lives in a gitignored `eval/fixtures/local/` and is re-recorded by script. CI replays the committed subset; full-corpus replay runs locally.
- **Language:** the corpus is English first. A few non-English pages are included only to test language detection and flagged degradation.

**Challenged assumptions (recorded in the assessment):**
- This is an *acquisition* layer: search-then-fetch serves most queries; crawling serves ingestion and monitoring.
- "Intelligent" means good decisions under a budget, verified, not an LLM everywhere.
- **Rules aren't inherently brittle.** Unmanaged, hand-coded per-site selectors are. Generic algorithms plus managed recipes (validated, versioned, drift-detected, regenerable) are deterministic *and* robust.
- Credibility is fitness for purpose.
- Freshness means published/modified/`as_of`, not just recrawling.
- No bot-protection evasion.

## 7. Documentation system
```
docs/
  index.md                     # map + reading paths (newcomer / engineer / researcher)
  assessment/2026-11-30-v0-prototype-assessment.md
  design/2026-11-30-v1-platform-design.md
  research/                    # living notes; each ends with "Implications for us" + Sources (URL, date accessed)
    README.md crawler-architecture.md fetching-and-rendering.md content-extraction.md
    classic-web-information-extraction.md      # wrapper induction, record segmentation, tables, typed values
    deterministic-qa-and-weak-supervision.md   # TREC QA, AskMSR, DeepQA, Snorkel, Evaporate
    llm-extraction-economics.md focused-and-llm-guided-crawling.md document-parsing.md
    dedup-and-freshness.md source-credibility.md verification-and-attribution.md
    agentic-browsing.md llm-agent-security.md web-standards-and-etiquette.md tools-landscape.md
  concepts/                    # architecture-overview, capability-tiers-and-degradation, deterministic-extraction,
                               # site-recipes, data-model-and-provenance, fetch-pipeline, frontier-and-politeness,
                               # extraction-and-verification, credibility-model, glossary, v0-prototype-design (historical)
  decisions/  plans/  guides/  reference/  evaluation/{methodology.md, annotation-guidelines.md, corpus.md, results/}  journal/
  roadmap.md
```
**Rules:**
- The definition of done includes docs; behavior changes update docs in the same commit.
- Significant choices get an ADR.
- Each phase ends with a journal entry and an evaluation report.
- Research notes separate verified facts from vendor claims.
- CI link-checks the docs.

**Initial ADRs:**
- 0001 record decisions (MADR format)
- 0002 rebuild the core, salvage selectively
- 0003 own the core; ports & adapters
- 0004 Python 3.12 + asyncio
- 0005 provenance-first data model
- 0006 tiered fetching
- 0007 LLM usage policy & dual-LLM boundary
- 0008 crawler etiquette: RFC-only robots for autonomous crawling, plus always-on AI-usage signal, paywall and bot-protection rules (alternatives: purpose-aware, strict)
- 0009 SQLite-first storage
- 0010 evaluation-driven development
- 0011 deterministic-first walking skeleton
- **0012 capability tiers & graceful degradation**
- **0013 site recipes: format, validation, drift**
- **0014 Apache-2.0 license & fixture redistribution policy**
- **0015 eval gold production & review**

## 8. Phase 0 execution
1. Invoke `superpowers:writing-plans` to break Phase 0 into tasks; save them to `docs/plans/`.
2. **Baseline:**
   - `git init`
   - Extend `.gitignore` (`.DS_Store`, `*.db`, `eval/fixtures/local/`).
   - Commit the prototype unchanged and tag `v0-prototype`. `.env`, `.venv` and `data/` stay ignored.
3. **Docs:**
   - Create the §7 structure.
   - Write the assessment (§1 expanded with file:line evidence), the design doc (§2–§6), the research notes (§4 + sources), the tools landscape + Cloudflare evaluation, ADRs 0000–0015, the eval methodology, annotation guidelines and corpus spec (with fixture-licensing rules), `roadmap.md` (replacing `docs/ROADMAP.md`), the first journal entry, and `docs/index.md`.
   - Move `docs/CONCEPTS.md` → `docs/concepts/v0-prototype-design.md` (marked historical).
4. **README:** honest status, v0 quick start, links into the docs. Replace an absolute `file://` link into a local home directory with a relative one (the repo will be public).
5. **Tooling:**
   - `pyproject.toml` declares `pydantic` and sets `requires-python = ">=3.12"`.
   - Dev deps: `ruff`, `mypy`, `pytest-asyncio`, `pytest-cov`.
   - Strict config for new packages, with v0 excluded.
   - Add a `Makefile`, `scripts/check_docs_links.py`, and `.github/workflows/ci.yml` (inert until pushed).
6. **Public-readiness:**
   - Apache-2.0 `LICENSE` and `license = "Apache-2.0"` in `pyproject.toml`.
   - Scan for secrets and absolute local paths before the first commit.
   - Bot config with an empty `contact_url` placeholder, to be filled with the GitHub repo URL.
   - Nothing is pushed: creating the GitHub repo and pushing are the project owner's steps.
7. **Stop for review.** Phase 1 gets its own `writing-plans` pass.

## 9. Verification (Phase 0)
- `git log --oneline` and `git tag` show the baseline and `v0-prototype`.
- `uv run pytest` → the 16 v0 tests still pass, alongside the tests added in Phase 0.
- `uv run ruff check` and `uv run mypy` run with the new config.
- `uv run python scripts/check_docs_links.py` → all links and anchors resolve.
- **Public-readiness:** `git ls-files` contains no `.env`, `data/`, `.venv`, or absolute home-directory paths, and `LICENSE` is Apache-2.0.
- **Checklist:**
  - research notes have Sources (URL + access date)
  - assessment claims cite file:line
  - ADRs have status/context/decision/consequences
  - roadmap phases carry exit criteria, including D-mode criteria

## 10. Left to the builder
- Library choices within a component (migration runner, CLI details, chunk sizes, BM25 implementation, SimHash parameters, recipe YAML specifics), recorded in ADRs where significant.
- Exact corpus URLs within the stated mix.
- Bot product token name (default `SmartCrawler`) and the burst threshold N for user-initiated requests.
- Numeric quality targets, set from the Phase 1 baseline rather than invented up front.

## Key sources
- **Cloudflare:** [/crawl changelog](https://developers.cloudflare.com/changelog/post/2026-03-10-br-crawl-endpoint/) · [crawl docs](https://developers.cloudflare.com/browser-rendering/rest-api/crawl-endpoint/) · [Markdown for Agents](https://developers.cloudflare.com/fundamentals/reference/markdown-for-agents) · [signed agents](https://blog.cloudflare.com/signed-agents/) · [pay per crawl](https://blog.cloudflare.com/introducing-pay-per-crawl/)
- **Tools:** [Crawlee adaptive](https://crawlee.dev/python/docs/guides/adaptive-playwright-crawler) · [Crawl4AI](https://pypi.org/project/crawl4ai/) · [Firecrawl OSS](https://docs.firecrawl.dev/contributing/open-source-or-cloud.md) · [trafilatura](https://pypi.org/project/trafilatura/) · [Protego](https://github.com/scrapy/protego) · [Protego ReDoS advisory](https://advisories.gitlab.com/pkg/pypi/protego/) · [PDF parser benchmark](https://www.marktechpost.com/2026/07/24/datalab-marker-v2-vs-mineru-docling-and-liteparse-benchmark-breakdown/) · [search API comparison (vendor)](https://parallel.ai/articles/the-honest-2026-comparison-web-search-apis-for-ai-agents)
- **Deterministic IE:** [MDR (UIC)](https://www.cs.uic.edu/~liub/WebDataExtraction/dataExtract.html) · [mdr Python port](https://github.com/scrapinghub/mdr) · [DEPTA paper](https://archives.iw3c2.org/www2005/proceedings/docs/p76.pdf) · [DEPTA implementation](https://github.com/seagatesoft/sde) · [Scrapely](https://github.com/scrapy/scrapely) · [AutoScraper tutorial](https://brightdata.com/blog/web-data/web-scraping-with-autoscraper) · [SWDE](https://academictorrents.com/details/411576c7e80787e4b40452360f5f24acba9b5159) · [PLAtE](https://ar5iv.labs.arxiv.org/html/2205.12386) · [AXE](https://arxiv.org/pdf/2602.01838) · [LiveWeb-IE](https://arxiv.org/pdf/2603.13773) · [GLiNER2](https://arxiv.org/html/2507.18546v1)
- **Research:** [WCXB](https://arxiv.org/html/2605.21097v1) · [PACE](https://arxiv.org/pdf/2608.27466) · [AutoScraper paper](https://arxiv.org/html/2404.12753v2) · [Co-Scraper](https://arxiv.org/pdf/2606.14821) · [Craw4LLM](https://arxiv.org/abs/2502.13347) · [Neural Prioritisation](https://arxiv.org/html/2506.16146) · [OwlerLite](https://arxiv.org/abs/2601.17824v1) · [AuthorityBench](https://arxiv.org/html/2603.25092) · [LLM credibility ratings](https://arxiv.org/pdf/2502.04426) · [DRAGUN](https://arxiv.org/html/2603.23125) · [MiniCheck](https://arxiv.org/html/2404.10774v2) · [CaMeL](https://arxiv.org/pdf/2503.18813) · [CUA defense](https://arxiv.org/html/2601.09923v3) · [Chrome agent security](https://blog.google/security/architecting-security-for-agentic/) · [IETF aipref](https://datatracker.ietf.org/doc/draft-ietf-aipref-vocab/) · [Gemini 4 Hydrogen](https://deepmind.google/models/model-cards/gemini-4-hydrogen/)
