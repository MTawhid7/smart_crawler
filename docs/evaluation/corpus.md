# Evaluation corpus

> Status: recorded (Phase 1B, 2026-11-30). The manifest, fixtures and gold are in `eval/`; the commands are in the [harness reference](../reference/evaluation-harness.md). Gold exists for the 39 cases `fetch` can process today; the single-page apps, PDFs and the Markdown-served page get theirs in 1C.

## Composition

The first corpus has **48 cases**, English first ([ADR 0012](../decisions/0012-capability-tiers-graceful-degradation.md)), chosen to cover the page types that break extractors differently:

| Page type | Cases | Purpose |
|---|---|---|
| news article | 5 | main content, dates, authors, boilerplate-heavy pages |
| documentation page | 5 | code blocks, tables, long pages, navigation sidebars |
| JS single-page app | 4 | rendering escalation (tier 2) |
| listing / category page | 5 | record segmentation, pagination |
| product / entity page | 4 | structured data, key-value extraction |
| forum / Q&A thread | 3 | multiple authors, nested content |
| Wikipedia article | 4 | infoboxes, tables, references; redistributable |
| government page | 4 | authoritative sources; often public domain |
| PDF paper | 4 | document parsing, page-level provenance |
| long-form / book chapter | 3 | chunking without truncation |
| robots-disallowed (synthetic) | 2 | policy gate for autonomous requests |
| challenge / bot-protected (synthetic) | 1 | recorded as `blocked`, never bypassed |
| paywall (synthetic) | 2 | `isAccessibleForFree: false` text never extracted |
| non-English | 2 | language detection and flagged degradation |

The v0 NASA planets page is the first listing case.

Two cases were replaced while recording, because the sites refused our bot: an Ars Technica article answered HTTP 405, and a Stack Overflow question served a Cloudflare challenge (recorded as blocked, never bypassed). The manifest's `notes` say which cases replaced them.

## Manifest schema

`eval/corpus/manifest.yaml` lists every case:

```yaml
- id: wiki-jupiter                     # unique, stable, kebab-case
  url: https://en.wikipedia.org/wiki/Jupiter
  page_type: wikipedia                 # one of the types above
  operations: [fetch, extract, research]
  language: en
  license: CC-BY-SA-4.0                # SPDX id, or "unknown"
  redistributable: true
  fixture: eval/fixtures/public/wiki-jupiter/   # or eval/fixtures/local/<id>/
  recorded_at: 2026-12-01T10:00:00Z    # null until recorded
  gold: eval/gold/wiki-jupiter.yaml
  synthetic: false                     # true for pages written for the project; never recorded
  attribution: Wikipedia contributors  # required when redistributable
  notes: ""
```

The manifest is rewritten whole by the tools (`yaml.safe_dump`), so it holds no comments: anything worth saying about a case goes in its `notes`. Synthetic cases use hosts under the reserved `.example` top-level domain (RFC 2606).

## Gold file schema

`eval/gold/<id>.yaml`, following the [annotation guidelines](annotation-guidelines.md):

```yaml
main_content:
  must_include: ["…verbatim sentence…"]
  must_exclude: ["…verbatim boilerplate…"]
metadata: {title: "…", published: "2024-03-01", modified: null, authors: [], language: en, canonical_url: "…"}
expected:                      # the outcome the fetch must have
  outcome: document            # document | denied | failed
  access: open                 # the document's access state, or null when no document
  deny_reason: null            # e.g. ai-signal, when outcome is denied
  forbidden: []                # text that must never be extracted (paywalled text)
records:
  - schema: planet
    fields:
      name: {value: "Jupiter", quote: "…"}
qa:
  - question: "…"
    answer: "…"
    supporting: [{case_id: wiki-jupiter, quote: "…"}]
changes:
  - before: eval/fixtures/…/v1/
    after: eval/fixtures/…/v2/
    expected: minor
review: {status: draft, reviewer: null, reviewed_at: null, note: ""}
```

`records`, `qa` and `changes` are added by the milestones that score them (1D, 1F, 1E). The review status is per case: a disputed item is described in `review.note`, and the whole case leaves scoring until it is resolved.

## Fixtures and licensing

A fixture is every HTTP exchange of one fetch (robots.txt, each redirect hop and the page), stored in `fixture.json` with one body file per exchange. Bodies are kept exactly as the server sent them, still compressed, so replay runs the real fetcher and decoder. The rendered HTML is added when tier 2 is needed (1C).

Fixtures keep only the response headers that replay and processing use; the list is in the [harness reference](../reference/evaluation-harness.md#scriptsrecord_fixturespy). Cookies (one site's carried a coarse location), headers that echo the client's IP address, and tracking ids are dropped, because public fixtures are published.

| May be committed (`eval/fixtures/public/`) | Stays local (`eval/fixtures/local/`, gitignored) |
|---|---|
| Wikipedia pages (CC BY-SA; attribution recorded) | news, documentation, product, forum and other third-party pages without an open license |
| US federal government pages (public domain) | anything whose license is unknown |
| openly licensed papers (e.g., CC BY on arXiv) | |
| synthetic pages we write (JS, listing, paywall, robots, challenge cases) | |

Each committed fixture directory contains a `LICENSE.txt` naming the license, source URL, author or publisher and retrieval date ([ADR 0014](../decisions/0014-license-and-fixture-redistribution.md)). CI replays the committed subset; a full replay runs locally after recording.

## Recording script

`scripts/record_fixtures.py` ([reference](../reference/evaluation-harness.md#scriptsrecord_fixturespy)):

- reads the manifest and records every non-synthetic case whose fixture is missing or older than a given age;
- fetches politely through the real policy gate, with the real user agent (`SmartCrawler/<version> (+<contact URL>)`), refusing to run without a configured contact URL;
- writes `eval/fixtures/local/<id>/` by default, and `eval/fixtures/public/<id>/` (with its `LICENSE.txt`) only for cases marked `redistributable: true`;
- records `recorded_at` back into the manifest.
