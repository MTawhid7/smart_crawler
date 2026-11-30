# Evaluation corpus

> Status: specification. The manifest, fixtures and recording script are created in Phase 1.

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
  notes: ""
```

## Gold file schema

`eval/gold/<id>.yaml`, following the [annotation guidelines](annotation-guidelines.md):

```yaml
main_content:
  must_include: ["…verbatim sentence…"]
  must_exclude: ["…verbatim boilerplate…"]
metadata: {title: "…", published: "2024-03-01", authors: [], language: en, canonical_url: "…"}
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

## Fixtures and licensing

A fixture is the raw response bytes, headers and redirect chain of one fetch, plus the rendered HTML when tier 2 was needed.

| May be committed (`eval/fixtures/public/`) | Stays local (`eval/fixtures/local/`, gitignored) |
|---|---|
| Wikipedia pages (CC BY-SA; attribution recorded) | news, documentation, product, forum and other third-party pages without an open license |
| US federal government pages (public domain) | anything whose license is unknown |
| openly licensed papers (e.g., CC BY on arXiv) | |
| synthetic pages we write (JS, listing, paywall, robots, challenge cases) | |

Each committed fixture directory contains a `LICENSE.txt` naming the license, source URL, author or publisher and retrieval date ([ADR 0014](../decisions/0014-license-and-fixture-redistribution.md)). CI replays the committed subset; a full replay runs locally after recording.

## Recording script (Phase 1 contract)

`scripts/record_fixtures.py` will:

- read the manifest and record every case whose fixture is missing or older than a given age;
- fetch politely through the real policy gate, with the real user agent (`SmartCrawler/<version> (+<contact URL>)`), refusing to run without a configured contact URL;
- write `eval/fixtures/local/<id>/` by default, and `eval/fixtures/public/<id>/` only for cases marked `redistributable: true`;
- record `recorded_at` back into the manifest.
