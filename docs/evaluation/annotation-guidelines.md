# Annotation guidelines

How gold data is produced, checked and reviewed ([ADR 0015](../decisions/0015-eval-gold-production.md)). Gold is drafted by Claude, checked by scripts, and spot-checked by the project owner.

## The verbatim rule

Every quote in gold data is **copied from the fixture's reference text**. It is never retyped, paraphrased or "cleaned up". A script checks that each quote exists in its fixture, and a gold item whose quote is not found is invalid and goes back to draft.

The **reference text** is the page's full visible text: every text node outside `script`, `style`, `noscript`, `template`, `svg`, `math`, `iframe` and `object`, split into paragraphs at block-level elements. The harness produces it with its own walk over the raw HTML. It never uses the pipeline being measured, which would make inclusion recall perfect by construction. The two share only character decoding.

Quotes are matched after these normalizations, applied to both sides:
- Unicode NFC normalization;
- invisible characters (soft hyphens, zero-width spaces) removed;
- Markdown syntax removed: link and image brackets, emphasis, heading and quote markers, table pipes, backslash escapes;
- numeric footnote markers such as `[12]` dropped;
- whitespace ignored: where inline elements meet, a page's text and the extracted Markdown space words differently ("Newsnew" against "News new"). Quotes of 16 or more characters are compared with all whitespace removed; shorter ones are compared word by word, so "login" cannot match inside "blog in".

A quote must lie within one paragraph and be at least 4 characters long: "1." would match anywhere. Drafting with `scripts/gold.py draft` picks quotes by paragraph reference (`p12`, `p12s2`, `p12*`), so nothing is retyped ([harness reference](../reference/evaluation-harness.md#scriptsgoldpy)).

## Gold types

### Main content (`fetch`, `ingest`)

- `must_include`: 3–8 sentences that belong to the page's main content and that a good extractor must keep — from the beginning, middle and end of the content, including at least one from a list or table if the page has one.
- `must_exclude`: 2–5 snippets of boilerplate that a good extractor must drop: navigation labels, footer text, cookie-banner text, "related articles" headlines. A page with less boilerplate (a bare essay page) has fewer; the checker allows 0–5. Choose distinctive snippets: a word like "Home" may also occur in the content.
- **Figure captions** are used neither as includes nor as excludes. Whether a caption is main content is ambiguous, and an extractor should not be scored on it either way.
- **Listing and entity pages:** the "sentences" are the items themselves: result counts, item titles, prices, statement values. For a table, a distinctive cell (a population figure) is a good include.
- **Languages without spaces between sentences** (Japanese) take whole paragraphs (`p12*`) as includes.
- `metadata`: title, published and modified dates (ISO 8601) if the page states them, authors if named, language (BCP 47) and canonical URL. Leave a field empty when the page does not state it; never infer. The conventions:
  - **Title** is the title the page declares: `og:title`, or `<title>` without the site name. This holds even when the visible headline differs.
  - **Dates** count as stated when they appear in JSON-LD, in meta tags, or as visible "published" or "last updated" text. A month-precision date such as `2023-07` is valid; it matches by prefix. A copyright year is not a date.
  - **Authors** are named people. Organizations ("BBC News", "Contributors to Wikimedia projects") are not authors.
  - **Language** is the language of the content, even when the page has no `lang` attribute: it is observed, not inferred.
- `expected`: the outcome the fetch must have (`document`, `denied` or `failed`), with the document's access state or the denial reason. `forbidden` lists text that must never be extracted, such as a paywalled section's text.

### Records (`extract`)

- Each case names a schema (fields with types). Gold records list every field the page states, as `{value, quote}`, where `quote` is the verbatim text the value comes from. Values are normalized to the field's type (dates to ISO 8601, prices to amount and currency).
- A field the page does not state is recorded as absent, not as null-with-a-guess.
- Listing pages have one gold record per item on the page, in page order.

### Questions (`research`)

- Each question has an `answer` (short, factual) and one or more `supporting` entries `{case_id, quote}` pointing to corpus pages that state the answer.
- Questions must be answerable from the corpus alone. Questions whose answer changes over time carry an `as_of` date.

### Changes (`watch`)

- A change pair is two fixtures of the same URL at different times, labeled `unchanged`, `minor` (wording, dates, small edits) or `major` (new or removed sections, changed facts).

## Review process

1. **Draft.** Claude writes gold for each case following these guidelines. Every item starts with status `draft`.
2. **Script checks.** Quotes and values are checked against the fixtures (the verbatim rule). Failures go back to step 1.
3. **Sample.** A stratified ~20% sample is drawn **per page type** with the fixed seed 20261130: `max(1, round(0.2 × n))` cases per page type, those ranking first by a seeded hash of their id. Every page type gets at least one human-checked case, the same sample is drawn on every machine, and adding the gold of a new page type adds cases to the sample without removing any (`scripts/gold.py sample`).
4. **Human review.** `scripts/gold.py sheet` writes the sample as a review sheet: each case's URL, recorded copy, metadata, includes and excludes. The project owner reviews the sample plus every case marked `disputed`. Each reviewed case is set to `human-verified` or `disputed` with a short note (`scripts/gold.py review`). Status is kept per case, as in the [gold file schema](corpus.md#gold-file-schema): a disputed item takes its whole case out of scoring until it is resolved.
5. **Disputes** are resolved by the project owner; the resolution note stays in the gold file.

## Statuses and how they are used

| Status | Meaning |
|---|---|
| `draft` | written by Claude, passed the script checks, not yet reviewed |
| `human-verified` | reviewed and accepted by the project owner |
| `disputed` | under discussion; excluded from scoring until resolved |

**Arbitration rule:** when a pipeline configuration under evaluation uses a Claude model, only `human-verified` items decide its scores, so that errors Claude shares with itself cannot inflate them.
