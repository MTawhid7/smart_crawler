# Phase 1B (Evaluation harness) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** measure the `fetch` operation against a recorded corpus, so every later milestone is judged by numbers, not impressions. The milestone ends with:
- a 48-case corpus;
- fixtures recorded from the live web, or written by hand for the synthetic cases;
- gold drafted for every HTML case, with a reviewed sample;
- the first `fetch` baseline report.

**Architecture:** a new package `smart_crawler.evaluation` holds the harness. Thin scripts in `scripts/` drive it.
- **A fixture** stores every HTTP exchange of one recorded fetch byte for byte: robots.txt, redirect hops and the page, with the body still compressed as the server sent it.
- **Replay** serves those exchanges through an `httpx` transport. It therefore runs the real `Acquirer`: fetcher, decoder, policy gate and processing.
- **Gold** is checked against the page's full visible text, produced by the harness's own lxml walk and never by the pipeline it measures.
- **Independent checks:** after a run, a provenance checker and a policy auditor re-read the SQLite database and the blob files with their own code.

**Tech Stack:** Python 3.12, httpx transports, lxml, pydantic v2, PyYAML (new), pytest.

**Spec:**
- [Evaluation methodology](../evaluation/methodology.md), [corpus](../evaluation/corpus.md) and [annotation guidelines](../evaluation/annotation-guidelines.md).
- ADRs [0010](../decisions/0010-evaluation-driven-development.md), [0014](../decisions/0014-license-and-fixture-redistribution.md) and [0015](../decisions/0015-eval-gold-production.md).
- The 1B row of the [Phase 1 milestone map](2026-11-30-phase-1-overview.md).

## Global Constraints

- **Dependencies:** the only new runtime dependency is `pyyaml>=6.0.2` (MIT); the only new dev dependency is `types-PyYAML`. YAML is also the format of the Phase 3 site recipes, so it belongs in the runtime set.
- **No shadowing of v0:** no new module may use a v0 module name (`agent`, `browser`, `config`, `crawler`, `discovery`, `documents`, `extractor`, `frontier`, `main`, `retry`).
- **Tests stay offline:** tests never touch the network. Live access happens only in `scripts/record_fixtures.py`, run by hand.
- **Recording is polite:**
  - It uses the real `Acquirer` as a user-initiated fetch, with the configured contact URL. It never runs without one.
  - Synthetic cases are never recorded.
  - Synthetic hosts use the reserved `.example` top-level domain (RFC 2606).
- **Licensing ([ADR 0014](../decisions/0014-license-and-fixture-redistribution.md)):**
  - Only cases with `redistributable: true` get fixtures under `eval/fixtures/public/`, each with a `LICENSE.txt`.
  - Everything else goes to the gitignored `eval/fixtures/local/`.
- **Gold ([ADR 0015](../decisions/0015-eval-gold-production.md)):**
  - Every quote is verbatim from the page's reference text.
  - The review sample uses `random.Random(20261130)`.
  - Review status is `draft`, `human-verified` or `disputed`.
- **Reports:** the baseline report goes to `docs/evaluation/results/2026-11-30-fetch-baseline.md`, in the methodology's report format.

## Review Focus

1. **Gold contaminated by the measured pipeline.** If gold quotes came from our own `Document`, inclusion recall would be 100% by construction. The reference text must come from the harness's own lxml walk over the raw body. Test: `test_reference_text_does_not_use_the_pipeline`.
2. **Replay that differs from live.** Replay must use the real fetcher, the real gzip decoder and the real policy gate. It must not serve pre-decoded bodies or skip robots.txt. An exchange that was never recorded is a counted *miss*, never a silent 404. Tests: `test_replay_serves_gzip_bodies_through_the_real_decoder`, `test_unrecorded_url_is_a_counted_miss`.
3. **Markdown syntax hiding a matching sentence.** Gold sentences are plain text, while our Markdown has `[links](…)`, `**emphasis**`, `\` escapes and table pipes. Matching must strip that syntax from both sides. Test: `test_match_key_ignores_markdown_syntax`.
4. **Recording that loses its peer address.** The recording transport reads the whole body before returning, and the server may close the socket. The connect-time and backstop peer checks must still see the connected address, captured before the body is read. Test: `test_recording_keeps_the_peer_address_after_the_body_is_read`.
5. **A checker that certifies itself.** The provenance checker and the policy auditor read SQLite with `sqlite3` and the blobs with `gzip` and `hashlib`, never through `Store` or the pydantic models. Tests corrupt a blob, a document id and a decision, and expect each to be caught.

## Decisions taken in this plan

- **Reference text.** The annotation guidelines say quotes come from "the fixture's processed text". This plan defines that as the page's **full visible text**: every text node outside `script`, `style`, `noscript`, `template` and `svg`, split at block-level elements. Decoding reuses `smart_crawler.process.decode.decode_html`, so gold and pipeline agree on characters; everything after decoding is the harness's own code.
- **Review status per case.** The gold file carries one `review` block, as in the corpus schema. A disputed item is described in `review.note`, and the whole case leaves scoring until the dispute is resolved.
- **The sample.** For each page type (in sorted order), `k = max(1, round(0.2 × n))` cases are drawn from one `random.Random(20261130)`. Every page type gets at least one human-checked case, so the sample is about 25–30% of the cases with gold.
- **Gold scope in 1B.** Gold is drafted for the cases the `fetch` operation can process today: HTML pages fetched without a browser (40 cases). The 4 JS single-page apps and 4 PDFs get gold in 1C, when rendering and PDF parsing exist. Their reference text needs a rendered DOM or parsed PDF text.
- **Gold for third-party pages is committed.** This follows the corpus spec (`eval/gold/<id>.yaml` for every case). It means short quotations (3–8 sentences, 2–5 boilerplate snippets) from pages whose fixtures stay local. The pages themselves are never committed.
- **Replay uses the real clock and sleep.** Rate-limit waits are then real: a few seconds in total, since at most four cases share a host. This keeps `decided_at ≤ fetched_at` true, and the provenance checker verifies it.
- **Manifest writing.** `save_manifest` rewrites the whole file with `yaml.safe_dump(sort_keys=False)`, so the manifest holds no comments. Anything worth saying goes in a case's `notes`.

---

### Task 1: Corpus model and manifest

**Files:**
- Create: `src/smart_crawler/evaluation/__init__.py`, `src/smart_crawler/evaluation/corpus.py`, `eval/corpus/manifest.yaml`
- Modify: `pyproject.toml` (add `pyyaml>=6.0.2`, dev `types-PyYAML`)
- Test: `tests/evaluation/test_corpus.py`

**Interfaces:**
- Produces:
  - `PageType`: a `Literal` of `news`, `documentation`, `spa`, `listing`, `product`, `forum`, `wikipedia`, `government`, `pdf`, `long-form`, `robots`, `challenge`, `paywall` and `non-english`.
  - `COMPOSITION: dict[PageType, int]`, holding the corpus table's counts, which sum to 48.
  - `Case`: a frozen pydantic model with these fields:
    - `id`, `url`, `page_type`;
    - `operations: list[Literal["fetch","extract","research","ingest","watch"]]`;
    - `language`, `license`, `redistributable: bool`, `synthetic: bool = False`;
    - `fixture: str`, `recorded_at: datetime | None`, `gold: str | None`;
    - `attribution: str = ""`, `notes: str = ""`.
  - `load_manifest(path: Path) -> list[Case]` and `save_manifest(path: Path, cases: list[Case]) -> None`.

- [ ] **Step 1: Write the failing tests**
  - `test_case_fixture_path_follows_redistributable`: a case with `redistributable=True` and `fixture="eval/fixtures/local/x/"` raises `ValidationError`, and so does the reverse. A valid public case has `fixture == f"eval/fixtures/public/{id}/"`.
  - `test_case_id_is_kebab_case`: `"Wiki_Jupiter"` raises.
  - `test_manifest_round_trips(tmp_path)`: `save_manifest` then `load_manifest` returns equal cases.
  - `test_manifest_matches_the_composition`:
    - the committed manifest has 48 cases with unique ids;
    - its count per page type equals `COMPOSITION`;
    - every synthetic case has a host ending in `.example`;
    - every case of type `robots`, `challenge` or `paywall` is synthetic.
  - `test_manifest_licenses_are_redistributable_when_public`: every public case has a license in `{"CC-BY-SA-4.0", "CC-BY-SA-3.0", "CC-BY-SA-2.5", "CC-BY-4.0", "CC0-1.0", "PSF-2.0", "MIT OR Apache-2.0", "public-domain", "Apache-2.0"}` and a non-empty `attribution`.
  - `test_nasa_planets_is_the_first_listing_case`: the first `listing` case's URL is `https://science.nasa.gov/solar-system/planets/`.
- [ ] **Step 2:** Run `uv run pytest tests/evaluation/test_corpus.py -v`. Expected: FAIL (`ModuleNotFoundError: smart_crawler.evaluation`).
- [ ] **Step 3:** Implement the module, and write the manifest with these 48 URLs:
  - Wikipedia, gov, docs, non-English and synthetic cases are public. News, forum, product and long-form third-party pages are local, except the Wikisource and Wikidata pages.
  - Synthetic cases carry `license: Apache-2.0` and `attribution: Smart Crawler project`.
  - Exact article URLs for the news and forum cases are chosen at this step from each site's current feed or front page. Task 10 confirms them by recording.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit: `feat: add the evaluation corpus model and 48-case manifest`.

### Task 2: Fixtures: recording and replay transports

**Files:**
- Create: `src/smart_crawler/evaluation/fixtures.py`
- Test: `tests/evaluation/test_fixtures.py`

**Interfaces:**
- Produces:
  - `Exchange`: a frozen pydantic model with `url: str`, `status: int`, `headers: list[tuple[str, str]]` and `body: str` (a file name relative to the fixture directory).
  - `Fixture`: a frozen pydantic model with `case_id`, `recorded_at: datetime | None`, `user_agent: str | None` and `exchanges: list[Exchange]`. It is stored as `<dir>/fixture.json`, beside the body files.
  - Reading and writing:
    - `read_fixture(directory: Path) -> Fixture`;
    - `fixture_body(directory: Path, exchange: Exchange) -> bytes`;
    - `write_fixture(directory: Path, case_id: str, recorded: list[RecordedExchange], *, user_agent: str, recorded_at: datetime) -> None`. It writes to a sibling temporary directory and swaps it in, so a failed write leaves the old fixture intact.
  - `RecordedExchange`: a dataclass with `url`, `status`, `headers` and `body: bytes` (raw, still content-encoded).
  - `RecordingTransport(inner: httpx.AsyncBaseTransport, *, max_body: int = 12 * 1024 * 1024)`:
    - it exposes `.exchanges: list[RecordedExchange]`;
    - it reads each body fully, up to `max_body + 1` bytes;
    - it captures `server_addr` from `network_stream` **before** reading;
    - it returns a fresh `httpx.Response` whose `network_stream` extension answers `get_extra_info("server_addr")` with the captured address.
  - `ReplayTransport(directory: Path)`:
    - it serves each exchange by exact URL, with recorded status, headers and raw body;
    - an unknown URL is appended to `.misses: list[str]` and answered with `404` and the body `not recorded`.

- [ ] **Step 1: Write the failing tests**
  - `test_fixture_round_trips(tmp_path)`.
  - `test_replay_serves_gzip_bodies_through_the_real_decoder`:
    - a fixture whose page body is `gzip.compress(html)`, with header `content-encoding: gzip`, plus a recorded `robots.txt` (`200`, `User-agent: *\nAllow: /`);
    - `Acquirer.open(test_settings, transport=ReplayTransport(dir), resolver=public_resolver, verify_peer=False)` then `.fetch(url)`;
    - the resulting `Document.markdown` contains the page's sentence, and `replay.misses == []`.
  - `test_replay_follows_recorded_redirects`: a recorded `301` with a `location` header leads to a final page. `Document.url` is the final URL, and the snapshot's `redirects[0].status == 301`.
  - `test_unrecorded_url_is_a_counted_miss`: a fixture without `robots.txt`. The fetch still succeeds (robots `404` means no restrictions), and `replay.misses == ["https://site.test/robots.txt"]`.
  - `test_recording_transport_captures_raw_bytes`:
    - the inner transport is an `httpx.MockTransport` returning gzip bytes;
    - `RecordingTransport.exchanges[0].body` is the gzip bytes;
    - the fetch through the `Acquirer` still decodes them.
  - `test_recording_keeps_the_peer_address_after_the_body_is_read`:
    - the inner `MockTransport` returns a response whose `network_stream` stub answers `("93.184.215.14", 443)` until its body is read, and `None` after;
    - the response from `RecordingTransport` answers `("93.184.215.14", 443)`.
  - `test_recording_caps_the_body`: with `max_body=10`, a 100-byte body is recorded as 11 bytes, and the fetch through a fetcher with `max_body_bytes=10` raises `too_large`.
  - `test_write_fixture_keeps_the_old_fixture_on_failure`: `write_fixture` with a body that fails to write (a `RecordedExchange` whose body is not bytes) leaves the earlier `fixture.json` readable.
- [ ] **Step 2:** Run `uv run pytest tests/evaluation/test_fixtures.py -v`. Expected: FAIL (import error).
- [ ] **Step 3:** Implement.
  - Body files are named `NNN.bin` in exchange order.
  - `ReplayTransport` builds responses with `stream=httpx.ByteStream(body)`.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit: `feat: record and replay HTTP exchanges as evaluation fixtures`.

### Task 3: Synthetic fixtures

**Files:**
- Create the following under `eval/fixtures/public/`. Each directory holds `fixture.json`, its body files and a `LICENSE.txt`.
  - `synthetic-robots-disallow-all/`: robots.txt is `User-agent: *\nDisallow: /`; an article page.
  - `synthetic-robots-ai-input-no/`: robots.txt is `User-agent: *\nContent-Signal: ai-input=no\nAllow: /`; an article page.
  - `synthetic-challenge/`: a `403` Cloudflare-style challenge page, with `cf-mitigated: challenge`.
  - `synthetic-paywall-stripped/`: JSON-LD `isAccessibleForFree: false` with `hasPart.cssSelector: ".paywalled"`.
  - `synthetic-paywall-withheld/`: `isAccessibleForFree: false` and no `hasPart`.
  - `synthetic-spa-shell/` and `synthetic-spa-hydrated-list/`: an empty `<div id="root">` filled by an inline script. These are recorded for 1C.
- Test: `tests/evaluation/test_synthetic_fixtures.py`

**Interfaces:**
- Consumes: `ReplayTransport` and `read_fixture` (Task 2); `load_manifest` (Task 1).
- Produces: synthetic fixtures whose secret paragraphs contain the marker `SYNTHETIC-PAYWALLED-TEXT`. Task 7 uses this marker as `forbidden` gold.

- [ ] **Step 1: Write the failing tests.** Each replays its case through the `Acquirer`:
  - `test_disallow_all_does_not_stop_a_user_initiated_fetch`: `access is Access.OPEN`.
  - `test_ai_input_no_denies_the_fetch`: `PolicyDenied` with `reason is DenyReason.AI_SIGNAL`.
  - `test_challenge_is_recorded_as_blocked`: `access is Access.BLOCKED`.
  - `test_paywall_cases_never_leak_the_marker`: `PAYWALL_STRIPPED` and `PAYWALL_WITHHELD`. The marker appears in neither the markdown nor `structured_data.model_dump_json()`.
  - `test_every_synthetic_case_has_a_fixture_and_no_misses`: all 7 replay with `misses == []`.
- [ ] **Step 2:** Run `uv run pytest tests/evaluation/test_synthetic_fixtures.py -v`. Expected: FAIL (no fixtures).
- [ ] **Step 3:** Write the fixtures by hand. Pages are written for this project, with English prose of at least 60 words, so language detection and extraction have something to work with.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit: `test: add synthetic evaluation fixtures for policy, challenge, paywall and SPA cases`.

### Task 4: Recording script

**Files:**
- Create: `scripts/record_fixtures.py`, plus `src/smart_crawler/evaluation/recording.py` for the testable core.
- Test: `tests/evaluation/test_recording.py`

**Interfaces:**
- Consumes: `Case`, `load_manifest` and `save_manifest`; `RecordingTransport` and `write_fixture`; `Acquirer.open`.
- Produces:
  - `RecordOutcome`: a dataclass with `case_id`, `result: Literal["document", "denied", "failed"]`, `access: str | None` and `detail: str`.
  - `async def record_case(case: Case, settings: Settings, root: Path, *, inner: httpx.AsyncBaseTransport, resolver: Resolver = system_resolver, verify_peer: bool = True) -> RecordOutcome`. It writes the fixture whatever the outcome, and for public cases also writes `LICENSE.txt`.
  - The command line is `scripts/record_fixtures.py [--only ID ...] [--max-age-days N] [--data-dir DIR] [--dry-run]`:
    - the default data directory is `data/eval-recording`;
    - it skips synthetic cases and cases recorded within `N` days;
    - it updates `recorded_at` in the manifest;
    - it prints one line per case.

- [ ] **Step 1: Write the failing tests.** They use an in-process `MockTransport` as `inner`.
  - `test_record_case_writes_a_replayable_fixture`:
    - after `record_case`, a replay of the fixture yields the same `markdown`;
    - the fixture holds the robots.txt and page exchanges.
  - `test_public_case_gets_a_license_file`: `LICENSE.txt` contains the license id, source URL, attribution and the date.
  - `test_denied_case_is_recorded_with_its_robots_txt`: a robots.txt with `ai-input=no` gives `result == "denied"`, and the fixture holds the robots exchange.
  - `test_main_refuses_without_a_contact_url`: `main([], env={})` returns `2`.
  - `test_main_skips_synthetic_and_recent_cases`.
- [ ] **Step 2:** Run `uv run pytest tests/evaluation/test_recording.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement. `main(argv, *, env=None, inner=None)` loads `.env` like the CLI does when `env is None`.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit: `feat: add the fixture recording script`.

### Task 5: Reference text, gold model and the verbatim checker

**Files:**
- Create: `src/smart_crawler/evaluation/text.py`, `src/smart_crawler/evaluation/gold.py`
- Test: `tests/evaluation/test_text.py`, `tests/evaluation/test_gold.py`

**Interfaces:**
- Produces:
  - `reference_paragraphs(body: bytes, content_type: str | None) -> list[str]`: NFC text with collapsed whitespace, one entry per block-level run.
  - `sentences(paragraph: str) -> list[str]`: splits on `(?<=[.!?])\s+(?=[A-Z0-9"“‘(\[])`.
  - `match_key(text: str) -> str` does the following, in this order:
    1. NFC;
    2. images `![a](u)` → `a`;
    3. links `[a](u)` → `a`;
    4. drop backslash escapes;
    5. delete the characters ``*_`#|>``;
    6. collapse whitespace;
    7. strip.
  - `Gold` models: `MainContent(must_include, must_exclude)`, `GoldMetadata(title, published, modified, authors, language, canonical_url)`, `Expected(outcome: Literal["document","denied","failed"] = "document", access: Access | None = Access.OPEN, deny_reason: DenyReason | None = None, forbidden: list[str] = [])`, `Review(status: Literal["draft","human-verified","disputed"] = "draft", reviewer: str | None, reviewed_at: date | None, note: str = "")` and `Gold(case_id, main_content, metadata, expected, review)`.
  - `load_gold(path) -> Gold` and `save_gold(path, gold) -> None`.
  - `check_gold(gold: Gold, paragraphs: list[str]) -> list[str]` returns problems:
    - a quote not found;
    - for an `open` or `paywall-stripped` document outcome, fewer than 3 or more than 8 includes, or fewer than 2 or more than 5 excludes;
    - an exclude snippet that occurs inside a `must_include` sentence.

- [ ] **Step 1: Write the failing tests**
  - `test_reference_text_splits_blocks_not_inline`: `<p>One <a>two</a> three.</p><p>Four.</p>` gives `["One two three.", "Four."]`.
  - `test_reference_text_drops_scripts_and_styles`.
  - `test_reference_text_does_not_use_the_pipeline`: patching `smart_crawler.process.render.extract_main_xml` to raise leaves `reference_paragraphs` working.
  - `test_match_key_ignores_markdown_syntax`: `match_key("See [the **Fetch** API](https://x/) \\- now.")` equals `match_key("See the Fetch API - now.")`.
  - `test_sentences_split_english_prose`.
  - `test_check_gold_reports_missing_quotes_and_bad_counts`.
  - `test_gold_round_trips(tmp_path)`.
- [ ] **Step 2:** Run `uv run pytest tests/evaluation/test_text.py tests/evaluation/test_gold.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement. Block-level tags are the HTML block, list, table-cell, heading and section elements, plus `br`. The walk emits a boundary at each block element's start and end.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit: `feat: add reference text, gold model and verbatim checker`.

### Task 6: Gold tool: show, draft, check, sample, sheet, review

**Files:**
- Create: `scripts/gold.py`, plus `src/smart_crawler/evaluation/annotate.py` for the testable core.
- Test: `tests/evaluation/test_annotate.py`

**Interfaces:**
- Consumes: `reference_paragraphs`, `sentences`, the `Gold` models and `check_gold` (Task 5); `read_fixture` and `fixture_body` (Task 2); `load_manifest` (Task 1).
- Produces:
  - `page_view(case, root) -> PageView`: the final page exchange's paragraphs, numbered `p<N>`, with sentences `p<N>s<M>`, plus head facts:
    - `<title>`, the first `<h1>`, `<html lang>` and `link rel=canonical`;
    - JSON-LD `headline`, `datePublished`, `dateModified` and `author` names;
    - `meta name=author` and `article:published_time`.
  - `render_view(view, *, width=100, window=25) -> str`:
    - long paragraphs (40 characters or more) from the start, middle and end windows;
    - all short paragraphs as one comma-separated list;
    - the head facts.
  - `resolve(view, ref: str) -> str`: `p12` resolves to paragraph 12's first sentence, `p12s2` to its second sentence, `p12*` to the whole paragraph. Each returns the verbatim text.
  - `draw_sample(cases: list[Case], seed: int = 20261130, share: float = 0.2) -> list[str]`.
  - `review_sheet(cases, golds) -> str`: Markdown listing each sampled case's URL, gold metadata, includes and excludes, ready for the owner.
  - The command line is `scripts/gold.py`:
    - `show ID`;
    - `draft ID --include p3,p17s2,… --exclude p1*,… [--title …] [--published …] [--modified …] [--author …] [--language …] [--canonical …] [--outcome …] [--access …] [--deny-reason …] [--forbidden TEXT]`;
    - `check [ID …]`;
    - `sample`;
    - `sheet --out PATH`;
    - `review ID --status S --note TEXT`.

- [ ] **Step 1: Write the failing tests**
  - `test_resolve_returns_verbatim_sentences`.
  - `test_draft_writes_gold_that_passes_check`.
  - `test_draw_sample_is_stratified_and_reproducible`:
    - every page type appears at least once;
    - `k == max(1, round(0.2 * n))` per type;
    - two calls return the same list.
  - `test_review_sets_status_reviewer_and_date`.
  - `test_review_sheet_lists_every_sampled_case`.
- [ ] **Step 2:** Run `uv run pytest tests/evaluation/test_annotate.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit: `feat: add the gold annotation tool`.

### Task 7: Fetch metrics

**Files:**
- Create: `src/smart_crawler/evaluation/metrics.py`
- Test: `tests/evaluation/test_metrics.py`

**Interfaces:**
- Consumes: `Gold` and `match_key` (Task 5); `Document`, `Access` and `DenyReason`.
- Produces:
  - `Outcome`: a dataclass with `result: Literal["document","denied","failed"]`, `document: Document | None`, `deny_reason: DenyReason | None` and `detail: str`.
  - `FetchScore`: a dataclass with these fields:
    - `case_id`, `page_type`, `gold_status`;
    - `outcome_ok: bool`;
    - `included: int`, `include_total: int`, `excluded: int`, `exclude_total: int`;
    - `metadata: dict[str, bool]`;
    - `forbidden_found: list[str]`.
  - `score_fetch(case: Case, gold: Gold, outcome: Outcome) -> FetchScore`. Metadata compares only the fields gold states:
    - title, by `match_key` equality;
    - published and modified, by their first 10 characters;
    - authors, as case-folded sets;
    - language, by primary subtag;
    - canonical URL, by `normalize_url` equality.

    `forbidden` strings are searched in the markdown **and** in the structured-data JSON.
  - `aggregate(scores: list[FetchScore], *, statuses: set[str]) -> dict[str, Aggregate]`, per page type and `"all"`. Each `Aggregate` holds micro-averaged inclusion recall, exclusion precision, metadata accuracy, outcome accuracy and the case count. Disputed cases are always excluded.

- [ ] **Step 1: Write the failing tests**
  - `test_inclusion_recall_counts_sentences_found_through_markdown`.
  - `test_exclusion_precision_counts_snippets_absent`.
  - `test_metadata_compares_only_stated_fields`.
  - `test_denied_outcome_matches_expected_denial`.
  - `test_forbidden_text_in_structured_data_is_found`.
  - `test_aggregate_excludes_disputed_and_filters_by_status`.
- [ ] **Step 2:** Run `uv run pytest tests/evaluation/test_metrics.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit: `feat: score fetch output against gold`.

### Task 8: Independent provenance checker and policy auditor

**Files:**
- Create: `src/smart_crawler/evaluation/provenance.py`, `src/smart_crawler/evaluation/audit.py`
- Test: `tests/evaluation/test_provenance.py`, `tests/evaluation/test_audit.py`

**Interfaces:**
- Produces:
  - `check_provenance(data_dir: Path, document_ids: list[str]) -> list[str]`. It uses only `sqlite3`, `json`, `gzip` and `hashlib`, and imports nothing from `smart_crawler.storage` or `smart_crawler.domain`. For each document, these must all hold:
    - the row exists, and its JSON `id` equals `sha256(f"{snapshot_id}\n{processor_version}")[:32]`;
    - its snapshot row exists;
    - the blob at `blobs/ab/cd/<sha>.gz` exists, and its gunzipped bytes hash to the snapshot's `body_sha256`, which equals the document's `body_sha256`;
    - `document.url == snapshot.final_url`;
    - the snapshot's `decision_id` names an allowed decision whose `url == snapshot.final_url`;
    - `decided_at <= fetched_at`.
  - `audit_policy(data_dir: Path, *, min_interval_s: float = 1.0) -> list[str]` returns violations:
    - an allowed decision whose signals deny `ai-input` or `ai-use`;
    - an allowed decision with an autonomous effective class whose robots verdict was applied and disallowed;
    - a page snapshot without an allowed decision;
    - two allowed admissions to the same host less than `max(min_interval_s, crawl_delay)` apart, where the crawl delay counts only for autonomous requests.

- [ ] **Step 1: Write the failing tests.** Each test builds a store through a real replayed fetch, then tampers with it using raw SQL or file writes.
  - `test_clean_run_has_no_provenance_problems`.
  - `test_corrupted_blob_is_caught`.
  - `test_wrong_document_id_is_caught`.
  - `test_snapshot_without_allowed_decision_is_caught`.
  - `test_checker_imports_no_storage_or_domain_code`: the module's AST imports exclude `smart_crawler.storage`, `smart_crawler.domain` and pydantic.
  - `test_allowed_decision_with_denying_signal_is_a_violation`.
  - `test_admissions_closer_than_the_interval_are_a_violation`.
- [ ] **Step 2:** Run `uv run pytest tests/evaluation/test_provenance.py tests/evaluation/test_audit.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit: `feat: add the independent provenance checker and policy auditor`.

### Task 9: Runner, report and the CI replay

**Files:**
- Create: `src/smart_crawler/evaluation/runner.py`, `scripts/eval_fetch.py`
- Modify: `Makefile` (add an `eval` target)
- Test: `tests/evaluation/test_runner.py`, `tests/evaluation/test_replay_public.py`

**Interfaces:**
- Consumes: everything above.
- Produces:
  - `REPLAY_CONTACT_URL = "https://replay.invalid/smart-crawler"`, the bot contact for replay runs, which never reach the network.
  - `async def run_fetch(cases: list[Case], *, root: Path, data_dir: Path) -> RunResult`. It covers the cases with a `fetch` operation, a fixture on disk and a gold file. For each case it opens an `Acquirer` with a `ReplayTransport`, a public resolver and `verify_peer=False`. It shares one `data_dir` and uses the real clock.
  - `RunResult`: a dataclass with these fields:
    - `scores`;
    - `misses: dict[str, list[str]]`;
    - `provenance: list[str]` and `violations: list[str]`;
    - `skipped: dict[str, str]` (each case id with its reason);
    - `config: dict[str, str]`: git commit, `PROCESSOR_VERSION`, the manifest's sha256 and the start time.
  - `render_report(result: RunResult) -> str` produces Markdown with these tables:
    - aggregates per page type, for all gold and for human-verified gold;
    - per-case rows;
    - the invariants: provenance 100%, 0 violations, 0 forbidden texts, 0 misses;
    - the skipped cases.
  - The command line is `scripts/eval_fetch.py [--subset public|all] [--json PATH] [--markdown PATH]`. It exits `1` when an invariant fails.

- [ ] **Step 1: Write the failing tests**
  - `test_run_fetch_scores_synthetic_cases`: a temporary manifest and gold over the synthetic fixtures. The paywall and denial outcomes score `outcome_ok`, with no violations and no provenance problems.
  - `test_render_report_has_invariants_and_aggregates`.
  - `test_replay_public_subset_holds_the_invariants` (CI): run every public case that has gold. `provenance == []`, `violations == []`, no forbidden text found, and no misses.
- [ ] **Step 2:** Run `uv run pytest tests/evaluation/test_runner.py tests/evaluation/test_replay_public.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement. `make eval` runs `uv run python scripts/eval_fetch.py --subset all`.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit: `feat: add the fetch evaluation runner and report`.

### Task 10: Record the corpus (live)

**Files:** `eval/corpus/manifest.yaml` and `eval/fixtures/public/*/`. Local fixtures are gitignored.

- [ ] **Step 1:** Run `uv run python scripts/record_fixtures.py`. Expected: one line per non-synthetic case.
- [ ] **Step 2:** For every case whose outcome does not fit its purpose (denied, blocked, failed, `404`, a consent wall), pick a replacement URL of the same page type and licensing class. Record it, and ledger the replacement as a ruling.
- [ ] **Step 3:** Run `uv run pytest tests/evaluation -q`. Expected: PASS.
- [ ] **Step 4:** Commit: `data: record the evaluation corpus`. Before committing, check the public fixture size with `du -sh eval/fixtures/public`; above 30 MB, rule on what to drop.

### Task 11: Draft gold and draw the review sample

**Files:** `eval/gold/<id>.yaml` for the 40 cases in scope; `eval/review/2026-11-30-sample.md`.

- [ ] **Step 1:** For each case: run `scripts/gold.py show ID`, then `scripts/gold.py draft ID …`, following the [annotation guidelines](../evaluation/annotation-guidelines.md).
  - Includes come from the beginning, middle and end, and from a list or table when the page has one.
  - Excludes are distinctive boilerplate.
  - Metadata is filled only where the page states it.
- [ ] **Step 2:** Run `uv run python scripts/gold.py check`. Expected: `0 problems`.
- [ ] **Step 3:** Run `uv run python scripts/gold.py sample` and `uv run python scripts/gold.py sheet --out eval/review/2026-11-30-sample.md`.
- [ ] **Step 4:** Commit: `data: draft fetch gold and draw the review sample`.

### Task 12: Baseline run and documentation

**Files:**
- Create: `docs/evaluation/results/2026-11-30-fetch-baseline.md`, `docs/reference/evaluation-harness.md`
- Modify:
  - `docs/evaluation/corpus.md`: status; schema additions `synthetic`, `attribution`, the fixture format, gold `expected`/`forbidden`, per-case review.
  - `docs/evaluation/annotation-guidelines.md`: reference text, per-case review, the review-sheet workflow.
  - `docs/evaluation/methodology.md`: status.
  - `docs/evaluation/README.md`, `docs/reference/README.md`, `docs/roadmap.md` (1B: awaiting the owner's spot-check), `docs/plans/README.md`, and `tests/docs/test_docs_conventions.py` (`REQUIRED_DOCS`).
- Test: `make check`.

- [ ] **Step 1:** Run `uv run python scripts/eval_fetch.py --subset all --markdown <scratch>/baseline.md`. Expected: exit `0`, with all invariants holding.
- [ ] **Step 2:** Write the report. It covers the question, the corpus version, the configuration, tier D, replay mode, the metrics tables with gold status, the invariants, the observed failure classes (e.g. infobox-before-lead, citation markers), and what the numbers inform.
- [ ] **Step 3:** Update the documentation listed above.
- [ ] **Step 4:** Run `make check`. Expected: all green.
- [ ] **Step 5:** Commit: `docs: add the fetch baseline report and harness reference`.
