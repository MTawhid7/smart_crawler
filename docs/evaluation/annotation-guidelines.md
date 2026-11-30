# Annotation guidelines

How gold data is produced, checked and reviewed ([ADR 0015](../decisions/0015-eval-gold-production.md)). Gold is drafted by Claude, checked by scripts, and spot-checked by the project owner.

## The verbatim rule

Every quote in gold data is **copied from the fixture's processed text** — never retyped, paraphrased or "cleaned up". A script checks that each quote exists in its fixture after normalizing Unicode (NFC) and collapsing whitespace. A gold item whose quote is not found is invalid and goes back to draft.

## Gold types

### Main content (`fetch`, `ingest`)

- `must_include`: 3–8 sentences that belong to the page's main content and that a good extractor must keep — from the beginning, middle and end of the content, including at least one from a list or table if the page has one.
- `must_exclude`: 2–5 snippets of boilerplate that a good extractor must drop — navigation labels, footer text, cookie-banner text, "related articles" headlines.
- `metadata`: title, published and modified dates (ISO 8601) if the page states them, authors if named, language (BCP 47), canonical URL. Leave a field empty when the page does not state it; never infer.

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
3. **Sample.** A stratified ~20% sample is drawn **per page type** with `random.Random(20261130)`, so the same sample is drawn on every machine.
4. **Human review.** The project owner reviews the sample plus every item marked `disputed`, and sets each reviewed item to `human-verified` or `disputed` with a short note.
5. **Disputes** are resolved by the project owner; the resolution note stays in the gold file.

## Statuses and how they are used

| Status | Meaning |
|---|---|
| `draft` | written by Claude, passed the script checks, not yet reviewed |
| `human-verified` | reviewed and accepted by the project owner |
| `disputed` | under discussion; excluded from scoring until resolved |

**Arbitration rule:** when a pipeline configuration under evaluation uses a Claude model, only `human-verified` items decide its scores, so that errors Claude shares with itself cannot inflate them.
