# Assessment of the v0 prototype

> Assessed 2026-11-30 against the goals in the [v1 platform design](../design/2026-11-30-v1-platform-design.md). The code assessed is preserved at git tag `v0-prototype`. File references are relative to `src/smart_crawler/` unless stated otherwise.

## 1. Method

- **Code:** read every module of the prototype, 1,681 lines across 11 files, and its 6 test files (370 lines).
- **Tests:** ran the test suite: 16 tests, all passing.
- **Outputs:** inspected the only crawl output on disk (`data/smart_crawl/nasa_planets/`): its `results.json`, the SQLite schema of its `results.db`, and the downloaded images.
- **History:** compared file modification times to reconstruct the order in which features were built. The whole prototype was produced in one session of about 45 minutes, using Google Antigravity.
- **Standard library:** checked the Python standard library's robots.txt parser (`urllib/robotparser.py` in CPython 3.12.16), on which the prototype relies.

The assessment asks one question: **how far is this from the intelligent, reliable, reusable acquisition layer the project wants?** It does not grade the prototype as a prototype. As a prototype it did its job: it showed that an LLM driving a browser can pull grounded items from a simple page.

## 2. What v0 is

```
CLI (main.py)
  └─ run_smart_crawl (crawler.py:354)
       ├─ optional: Gemini + Google Search grounding → seed URLs        (discovery.py)
       ├─ SQLite breadth-first frontier, depth + include/exclude filters (frontier.py)
       └─ N threads, each with its own Chrome Canary via Playwright      (browser.py)
            └─ per page, up to max_steps times:
                 snapshot()  →  Gemini decide()  →  scroll | click | goto | done
                 (one LLM call both extracts items and chooses the next action)
  └─ at the very end: download images, write results.json, results.db, report.md
```

PDF links are downloaded with `requests` and sent whole to Gemini (`agent.py:149`). The default model is `gemini-4-hydrogen` (`config.py:19`). It is a real, current model; the problem is not the model but the fact that **no part of the pipeline works without it**.

## 3. Findings

### 3.1 Features marked "Implemented" were never run end to end

- **Evidence:**
  - The only real crawl output (`nasa_planets/results.json`) was written at 12:35. Every module behind the v0 roadmap's milestones 1–5 (preserved at tag `v0-prototype`) was modified between 12:48 and 13:06.
  - The output's database has no `local_document_path` column, which the current `_save_results` creates (`crawler.py:76`).
  - None of the artifacts the later features produce exist: `crawl_state.db`, `pages/`, `report.md`, `documents/`.
  - The 16 tests exercise only pure helpers: config loading, prompt formatting, schema parsing, SQLite writing, sitemap parsing, frontier enqueue/pop, the rate limiter, Markdown export, retry and grounding-URL extraction.
- **Impact:** the frontier, PDF reading, search discovery, parallel workers and resume have never met a real website. The v0 roadmap's "Implemented" means "written", not "works".
- **What v1 does instead:** a feature counts as done only after an end-to-end run on the evaluation corpus (design §6; ADR 0010). The first milestone is a walking skeleton that runs every operation end to end (ADR 0011).

### 3.2 "Anti-hallucination" exists only in the prompt

- **Evidence:**
  - The system prompt asks for a verbatim `evidence_quote` (`agent.py:24`), but no code checks that the quote appears on the page.
  - Each item's `source_url` is copied from the model's output (`crawler.py:154`), not from the URL the browser actually loaded.
  - `goto_url` targets are enqueued without checking that they exist among the page's links (`crawler.py:350`).
  - Image URLs are downloaded without checking that they came from the snapshot (`crawler.py:58`).
  - The v0 concepts doc nevertheless lists these as protections.
- **Impact:** a fabricated quote, a wrong source URL or an invented link passes straight into the results and is presented as grounded.
- **What v1 does instead:**
  - Span grounding is a mechanism: a value is `verified` only if its quote is found in the stored snapshot text, and numbers or dates in the value appear in the quote.
  - `source_url` always comes from the fetch record.
  - The crawler follows only links parsed from the page (design §5.4; ADR 0005, ADR 0007).

### 3.3 An inverted cost model

- **Evidence:**
  - Every step of every page is one LLM call (`agent.py:117`). Each call carries up to 24,000 characters of page text (`agent.py:102`), up to 60 elements, and a sorted list of "already visited" URLs (`agent.py:97`): every URL the frontier knew at the start, including unvisited sitemap entries (`crawler.py:406`), plus every page visited since, so it grows with the crawl and mislabels pending URLs as visited.
  - A scroll step re-sends the same text, because the snapshot always serializes the whole main container (`browser.py:170`), so the same items are extracted again on every step.
  - Every URL is loaded in a full browser: a Chrome Canary nightly build (`config.py:20`), headful by default (`config.py:33`), one browser process per worker thread (`crawler.py:422`).
- **Impact:** cost and latency scale with pages × steps, and the most expensive, least deterministic component does routine work: fetching, finding the main text, listing links.
- **What v1 does instead:**
  - Plain HTTP first; a headless browser only when a page needs JavaScript; an interactive agent only when a page needs interaction (ADR 0006).
  - Deterministic extraction runs first. The LLM fills gaps and teaches reusable rules (design §5.2–§5.3; ADR 0012).

### 3.4 Content the LLM never sees

- **Evidence:**
  - The snapshot converts `main`, `article` or `body` to Markdown (`browser.py:170`), then cuts it at 24,000 characters (`browser.py:249`, `extractor.py:108`). Text past that point is never seen, and scrolling cannot change this, because the snapshot always starts from the top.
  - Only the first 60 visible links and buttons are offered (`browser.py:163`, `browser.py:182`), which on most sites are navigation.
  - The home-grown HTML-to-Markdown converter has five gaps:
    - It drops link URLs, despite the v0 roadmap's claim.
    - It collapses whitespace inside `<pre>` (`extractor.py:91`), which destroys code samples.
    - It renders ordered lists as bullets (`extractor.py:36`).
    - It ignores metadata: dates, authors, canonical URL, JSON-LD and language.
    - When a page has no `main` or `article`, it falls back to the whole body, headers and cookie banners included.
- **Impact:** long documentation pages, papers rendered as HTML and long articles are silently truncated, and the information that establishes freshness and credibility is thrown away.
- **What v1 does instead:**
  - Main-content extraction with trafilatura, plus structured-data and date extraction, evaluated per page type.
  - Documents are stored whole, with block offsets. Long pages are chunked rather than truncated (design §4–§5).

### 3.5 Durability and concurrency defects

- **Evidence:**
  - Extracted items live in memory and are written only at the end of the run (`crawler.py:473`). A crash loses them all.
  - `--resume` reloads `results.json` (`crawler.py:261`), which the interrupted run never wrote.
  - `pop_next` marks a URL `in_progress` (`frontier.py:199`) but only ever selects `pending` ones (`frontier.py:192`), so any URL being processed during a crash is never retried.
  - Downloading a PDF and sending it to Gemini both happen while holding the global lock (`crawler.py:329`, `crawler.py:343`, `crawler.py:432`). The same lock guards page claiming (`crawler.py:412`), so one PDF stalls every worker for the length of an LLM call.
  - A run without `--resume` silently deletes the previous results database (`crawler.py:97`) and crawl state (`frontier.py:150`).
- **Impact:** long crawls cannot be trusted to finish or to resume, and parallelism collapses as soon as documents appear.
- **What v1 does instead:** every stage persists its output as it goes, stages are idempotent, and a `kill -9` mid-crawl must lose no committed data (design §6, Phase 1 and Phase 2 exit criteria).

### 3.6 Politeness and compliance gaps

- **Evidence:**
  - Robots checks use CPython's parser, which has two flaws:
    - It matches rules with a plain prefix comparison (`urllib/robotparser.py:229`), so the `*` and `$` wildcards used by many real robots.txt files are not understood.
    - It applies the first matching rule, whereas RFC 9309 says the most specific rule wins.
  - The parser fetches robots.txt with Python's default user agent and no timeout (`urllib/robotparser.py:63`), so a slow server can hang a worker indefinitely.
  - When robots.txt cannot be fetched at all — a network error or timeout — the crawler treats it as permission (`browser.py:126`, `browser.py:130`), whereas RFC 9309 treats an unreachable robots.txt as a full disallow. (HTTP errors are handled inside CPython's parser: 401/403 mean disallow-all, other 4xx allow-all, and 5xx leaves the file unread, which `can_fetch` treats as disallow.)
  - Robots is checked only in `goto` (`browser.py:132`). Clicks navigate without it (`crawler.py:334`), as do sitemap fetches (`frontier.py:90`), PDF downloads (`documents.py:41`) and image downloads (`crawler.py:28`). Clicks and images also skip the per-domain rate limiter.
  - The browser presents a regular Chrome user agent (`browser.py:81`), while the other HTTP calls identify as a bot.
  - `Crawl-delay` and AI-usage signals such as Content Signals are ignored.
- **Impact:** the crawler sometimes ignores rules it claims to respect, and identifies itself inconsistently.
- **What v1 does instead:**
  - One policy gate for every request.
  - An RFC 9309-compliant parser.
  - An honest, consistent bot identity with a contact URL.
  - The project owner's "RFC-only" compliance policy (design §5.5; ADR 0008).

### 3.7 Security

- **Evidence:**
  - The page's text and the authority to navigate share one LLM call (`agent.py:117`). A page can therefore contain instructions that steer the crawler: indirect prompt injection.
  - Because `goto_url` targets are not validated (`crawler.py:350`), such instructions can send the crawler anywhere in scope.
  - Nothing prevents fetching `localhost` or cloud-metadata addresses, a server-side request forgery (SSRF) risk once the crawler runs as a service or behind an MCP tool.
- **Impact:** acceptable for a local experiment; unacceptable for a component other applications call.
- **What v1 does instead:**
  - LLM calls that read page content get no tools.
  - Navigation targets must come from deterministically parsed links.
  - An SSRF guard sits in the policy gate (design §5.5; ADR 0008).

### 3.8 A data model too shallow for LLM applications

- **Evidence:**
  - One flat table (`crawler.py:76`) holds a free-form `fields_json` string (`agent.py:37`). The user cannot supply a schema, so keys vary between pages and items: `name` on one page, `planet_name` on another.
  - Duplicates are detected by the pair (LLM-chosen title, URL) (`crawler.py:168`).
  - There is no per-item fetch time, final URL, HTTP status, content hash, stored page copy, or model and prompt version.
  - Nothing is chunked for retrieval.
  - Cached PDFs are keyed by file name only (`documents.py:36`, `documents.py:37`), so two different `paper.pdf` files from different sites silently share one cache entry. Images are keyed by item title (`crawler.py:50`, `crawler.py:53`), with the same collision.
- **Impact:** results cannot be traced, re-verified, refreshed or reliably deduplicated, and the cache can silently return the wrong document.
- **What v1 does instead:**
  - Content-addressed snapshots, Documents with offsets, and Evidence with character spans.
  - Records that follow a user schema, with per-field method and confidence (design §5.4; ADR 0005).

### 3.9 Not embeddable, and no engineering hygiene

- **Evidence:**
  - `run_smart_crawl` prints to standard output and writes files as side effects (`crawler.py:354`). It is synchronous only.
  - `google-genai` is wired directly into two modules (`agent.py:115`, `discovery.py:69`).
  - There is no Python API, HTTP API or MCP server.
  - Before this assessment there was no version control, linter, type checker, CI, structured logging or cost accounting.
  - `pydantic` is imported (`agent.py:9`) but was not declared as a dependency.
- **Impact:** other applications cannot call it, and nobody can tell what a run cost or why it failed.
- **What v1 does instead:**
  - A Python API, CLI and MCP server over one core.
  - A provider-agnostic LLM port with a cost ledger.
  - Tooling and CI from Phase 0 (ADR 0003, ADR 0007).

### 3.10 Smaller issues

- **No URL normalization.** `/a`, `/a/`, `/a#top` and `/a?utm_source=x` are four different URLs to the frontier.
- **Retry with no error classes.** It retries every exception, including permanent ones such as bad requests and authentication failures (`retry.py:16`), and ignores `Retry-After`.
- **Fragile response parsing.** An empty model response crashes the page, because `response.text` is parsed outside the retry (`agent.py:147`).
- **PDF detection by URL suffix only** (`documents.py:18`). The content-type parameter exists but no caller passes it.
- **Grounding fallback can surface invented URLs.** When grounding metadata is missing, discovery falls back to a regular expression over the model's prose (`discovery.py:52`), which can pick up URLs the model made up.
- **`max_pages` ignores clicks.** Pages reached by clicking don't count toward it.
- **Inconsistent defaults.** `max_steps` defaults to 8 in config (`config.py:25`) but 6 on the command line (`main.py:27`).

## 4. Maturity scorecard

**Scale:**

| Score | Meaning |
|---|---|
| 0 | absent |
| 1 | spike: shown once |
| 2 | works on the happy path |
| 3 | tested and reliable |
| 4 | measured and hardened |
| 5 | production-proven |

| Area | Score | Why |
|---|---|---|
| Fetching and rendering | 1 | browser-only, nightly Chrome, no HTTP tier, no caching |
| Crawl management | 1.5 | the frontier idea is sound; no normalization, per-host queues or durable progress |
| Content processing | 1 | home-grown converter, truncation, no metadata |
| Extraction | 1.5 | structured output, but schema-less and unverified |
| Operation without an LLM | 0 | every decision goes through Gemini |
| Verification and credibility | 0.5 | prompt wording only |
| Provenance and storage | 1 | URL plus an unchecked quote; written only at the end |
| Freshness | 0 | none |
| Interfaces | 0.5 | CLI only |
| Reliability and observability | 0.5 | `print`, catch-all retries |
| Tests | 1 | helpers only |
| Documentation | 1 | thin, and claims more than the code does |

## 5. What we salvage

The rebuild salvages ideas and tests, not structure:

- the frontier table and its resume semantics, with the `in_progress` bug fixed
- sitemap parsing (`frontier.py:61`)
- path-scope matching (`frontier.py:39`), extended with URL normalization
- the per-domain rate limiter, which becomes per-host politeness queues
- the retry helper, which gains error classes and `Retry-After`
- the Pydantic structured-output pattern
- the element indexing in `snapshot()`, which becomes the starting point of the Phase 5 interactive agent
- the existing tests, as regression seeds
- the NASA planets run, as the first evaluation case

## 6. Assumptions this assessment challenges

- **"A crawler" is the wrong frame.** For most LLM-app questions, the best path is *search, then fetch a few pages*. Crawling matters for building knowledge bases and for monitoring. The project is an acquisition layer with several strategies.
- **"Intelligent" does not mean "an LLM everywhere".** It means making good decisions within a budget and verifying everything. v0 used its intelligence on routine work and verified nothing.
- **Structure is not hardcoding.** JSON-LD, feeds, sitemaps and official APIs are the most reliable deterministic sources there are. Brittleness comes from unmanaged, hand-written, per-site selectors. The answer is generic algorithms plus validated, versioned, regenerable site recipes.
- **Credibility is fitness for purpose.** A tabloid can be the primary source of a quote, and a government social-media post can be the primary source of an announcement. Hard-coded blocklists are the wrong tool.
- **Freshness is more than recrawling.** It includes publication and modification dates and an `as_of` on every fact.
- **No evasion.** Sites that block bots are reached through official APIs or licensed data, never by evading protection.

## 7. Verdict

v0 is a useful spike and the wrong foundation. Its central design is an LLM agent deciding and extracting at every browser step. That pattern is right for a narrow class of interaction-heavy pages and wrong as the default path for acquisition. Fixing the findings above in place would mean replacing the core loop, the content pipeline, the data model and the interfaces, which is a rebuild in all but name.

The recommendation, adopted in ADR 0002, is to **rebuild the core around a deterministic, provenance-first pipeline, with LLM intelligence at specific leverage points, and to salvage ideas and tests rather than structure.** At 1,681 lines, this is the cheapest moment the project will ever have to make that change.
