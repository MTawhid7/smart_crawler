# Fetch baseline (Phase 1B)

The first measured run of the `fetch` operation. It sets the starting point that later milestones are compared against, following the [methodology](../methodology.md).

## The question

How well does `fetch` in the deterministic tier (D) keep a page's main content, drop its boilerplate and read its metadata, across the page types of the [corpus](../corpus.md)? Do the invariants hold while it does so?

## Run

| Setting | Value |
|---|---|
| Corpus | `eval/corpus/manifest.yaml`, 48 cases (sha256 `94e690cc1f0a4e63`) |
| Cases scored | 39: every case the `fetch` operation can process today. The 9 single-page apps, PDFs and Markdown-served pages get gold in 1C. |
| Gold status | all **draft**; the seeded review sample is awaiting the project owner ([sheet](../../../eval/review/2026-11-30-sample.md)) |
| Code | commit `1a7f3b8`, processor `html-v1` |
| Tier and mode | D (no models, no keys), replay from recorded fixtures |
| Recorded | 2026-11-30, from the live web, with the bot's real identity and the real policy gate |

To reproduce it: `make eval` replays every case with a fixture on the machine. The 24 public cases are committed; the other 15 cases' fixtures stay local ([ADR 0014](../../decisions/0014-license-and-fixture-redistribution.md)) and are re-recorded with `scripts/record_fixtures.py`.

## Invariants

All five hold.

| Invariant | Result |
|---|---|
| **Provenance:** every document traces to an allowed decision, a snapshot and a blob that hashes to its name, as checked by the independent checker | holds: 38 documents, 0 problems |
| **Policy:** no request allowed against an AI-usage signal or robots.txt, and no admissions closer than the rate limit | holds: 0 violations |
| **Paywall:** text marked as paywalled is never extracted | holds: 0 cases |
| **Replay:** every request the pipeline made had been recorded | holds: 0 misses |
| **Gold:** every gold file passes the verbatim check against its fixture before its case is scored | holds: 0 cases refused |

## Metrics (draft gold)

These metrics are defined in the [methodology](../methodology.md#metrics-per-operation):
- **Inclusion recall:** the share of gold sentences found in the output.
- **Exclusion precision:** the share of gold boilerplate snippets absent from it.
- **Metadata accuracy:** covers only the fields the page states.
- **Unstated dates:** counts the cases where the pipeline set a publication or modification date that the page does not state.

| Page type | Cases | Inclusion recall | Exclusion precision | Metadata accuracy | Outcome accuracy | Unstated dates |
|---|---|---|---|---|---|---|
| challenge | 1 | — | — | — | 100% | 0 |
| documentation | 5 | 100% | 94% | 69% | 100% | 5 |
| forum | 3 | 32% | 29% | 100% | 100% | 0 |
| government | 4 | 96% | 93% | 92% | 100% | 3 |
| listing | 5 | 61% | 81% | 92% | 100% | 4 |
| long-form | 2 | 100% | 100% | 56% | 100% | 1 |
| news | 5 | 97% | 95% | 96% | 100% | 0 |
| non-english | 2 | 100% | 100% | 100% | 100% | 0 |
| paywall | 2 | 100% | 100% | 100% | 100% | 0 |
| product | 4 | 86% | 92% | 85% | 100% | 4 |
| robots | 2 | 100% | 100% | 75% | 100% | 0 |
| wikipedia | 4 | 100% | 100% | 100% | 100% | 0 |
| **all** | **39** | **87%** | **90%** | **89%** | **100%** | **17** |

No gold is human-verified yet, so the human-verified table is empty. The per-case table comes from `scripts/eval_fetch.py --markdown`.

## What the numbers show

**Article-like pages are in good shape.** Wikipedia, news, documentation, government and long-form pages keep 96–100% of their gold sentences and drop most boilerplate. Every policy, paywall and challenge case ends in the expected state.

**Discussion threads lose their discussion.** The Hacker News and Lobsters threads keep none of their comments (0 of 15 sentences) and keep their site navigation instead (exclusion precision 29% for forums). The Python Discourse thread keeps all of its posts, because Discourse serves crawlers a server-rendered post list. The main-content extractor treats comment trees as boilerplate.

**Listings are hit or miss.** These pages keep 61% of their gold items:
- the books catalog keeps 1 of 6;
- the arXiv list keeps 2 of 6;
- the Data.gov catalog keeps 3 of 5;
- the Hacker News front page keeps all 6 items, but also all of its navigation, so the page passes whole rather than extracted.

The Wikidata entity page keeps 2 of 5 statement values. An article extractor is the wrong tool for repeated records; this is the gap record segmentation fills in 1D.

**Dates are the weakest metadata.** In 17 of 39 cases the pipeline reports a publication date the page does not state:
- "last updated" footers are read as publication dates;
- copyright years become January 1st (Rust book: `2024-01-01`; and "July 2023" on the Paul Graham essay becomes `2023-01-01`);
- dates mentioned inside the text become the page's date. The USGS page gets `2014-08-24`, the date of an earthquake it describes.

Modified dates stated only in visible footers are missed: 4 of the 5 documentation pages. For an acquisition layer that feeds freshness-sensitive LLM applications, a wrong date is worse than no date.

**Authors are often missed.** A byline in the visible text ("By Mara Ellison" in a synthetic article) is not read. Neither is a NASA author listed in JSON-LD next to a team name. The Rust book chapter also gets the book's title (from the `<h1>`) instead of the chapter's.

**Smaller observations:**
- Wikidata's page is detected as language `gcf`. Its many language labels outweigh the English text, although the page declares `lang="en"`.
- Some single boilerplate lines survive: NPR's copyright line, SQLite's "last updated" line, and the books site's demo-site warning banner.
- Wikipedia's infobox still comes before the lead paragraph in the Markdown. Inclusion recall cannot see this, because it does not measure order.
- Footnote markers like `[12]` survive in the Markdown. The comparison ignores them, so they are not counted as content loss.

## Limits of this baseline

- The gold is Claude's draft. Until the project owner's sample review, these numbers rest on one annotator.
- Two gold files were changed after the first scores were seen:
  - The Hacker News thread's numbered comments had produced the quotes "1." and "2.". Quotes under 4 characters are now rejected.
  - Two Conversation includes turned out to be figure captions and were replaced by body sentences. Captions are now used neither as includes nor as excludes.

  Changing gold after seeing scores risks tuning it to the pipeline. Both changes are listed here so the review can judge them. The Conversation case is not in the review sample.
- Quotes are compared ignoring whitespace: whitespace where inline elements meet differs between a page's text and the Markdown. Quotes of 16 or more characters are compared with all whitespace removed, shorter ones word by word. The final review caught this before publication: an earlier draft of this report undercounted kept listing items (42% instead of 61%) and overcounted dropped boilerplate.
- Order, headings and tables are not scored: a sentence counts as kept wherever it appears.
- 39 cases are few. One case moves a page-type figure by 15–30 points.
- Fetch-tier accuracy (when the browser tier is needed) cannot be measured before 1C, and neither can the 4 SPA cases.

## What it informs

- **No targets yet.** Targets are set after the owner's review turns the sample into human-verified gold (methodology, [Targets](../methodology.md#targets)).
- **1C:**
  - the SPA and PDF cases get gold and fetch-tier accuracy;
  - `text/markdown` responses get a processing path. gwern.net serves Markdown to our bot, and today that is "unsupported".
- **1D:**
  - listings and entity pages need record segmentation and key-value extraction;
  - dates need a stricter rule: take only dates the page states as publication or modification metadata (JSON-LD, meta tags, `<time>` in the byline), and never a copyright year or a date in the text.
- **Forum threads** need a thread-aware path (comment trees as content), weighed against the forum cases in Phase 3 page-type-aware processing.

## Changes since the previous run

This is the first run.
