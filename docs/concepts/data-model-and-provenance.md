# Data model and provenance

Every output of Smart Crawler must be traceable to what was actually fetched, when, and under which policy decision. This document explains the records that make that possible, as implemented in `src/smart_crawler/domain/`. The decision behind them is [ADR 0005](../decisions/0005-provenance-first-data-model.md); the contracts are in the [design, §5.4](../design/2026-11-30-v1-platform-design.md#54-api-and-data-contracts).

## The chain of records

```
PolicyDecision ──► Snapshot ──► Document ──► (later) Evidence, field values, answers
  why we fetched     what we got    what we derived
```

Each arrow is an id reference. Nothing downstream can exist without the record before it, and nothing downstream may override a fact recorded upstream: a document's URL and fetch time are copied from its snapshot, never taken from page content or from a model.

## PolicyDecision

Before any page request, the policy gate decides whether it may be made and records a `PolicyDecision`:

- the URL, and the **request class** the caller's operation implied (`requested_class`) and the one actually applied (`effective_class`). They differ when the loophole guard turns a burst of user-initiated requests into autonomous ones;
- whether the request was **allowed**, and if not, the **reason** (`robots-disallow`, `robots-unreachable`, `ai-signal`, `crawl-delay-too-long`, `unsafe-target`) with a free-text detail;
- the **robots verdict**: which robots.txt was consulted, its status (`parsed`, `unavailable`, `unreachable`), whether its rules were applied, and the crawl-delay;
- the **AI-usage signals** seen;
- whether it was a **redirect hop** continuing an earlier request;
- **when**: for a denied request, when it was refused; for an allowed one, when it was admitted (after its rate-limit wait), which is when the request started. The rate limit and the loophole guard of every process read these times, so the policy holds across processes.

Denied requests are recorded too. That is what makes the invariant "0 policy violations" checkable: an auditor can list every decision and compare it with every snapshot.

## Snapshot

A `Snapshot` is the immutable record of one fetch: the requested and final URL, the redirect chain, status, response headers, content type, fetch time, fetch tier, request class, the id of the decision that allowed it, and the SHA-256 and size of the body. Robots.txt fetches are snapshots too (`kind = "robots"`), so a robots decision can always be traced to the exact file that produced it.

A snapshot is never edited. If a page is fetched again, that is a new snapshot.

### Content addressing

The raw body is stored under its SHA-256, so identical bytes are stored once. The snapshot itself has its own **time-ordered id** (`new_id()`: 12 hex characters of milliseconds, then 14 random ones). This separates two things the word "snapshot" could mean:

- the **bytes**, which are content-addressed: fetching the same unchanged page twice stores one blob;
- the **observation**, which is not: the two fetches remain two snapshots with their own times, decisions and headers.

This refines ADR 0005's "sha256 id": the blob is addressed by its hash, the record by its id, and the record carries the hash.

## Document

A `Document` is what processing derived from one snapshot:

- **provenance**: snapshot id, body hash, URL and fetch time (all copied from the snapshot), content type, and the processor version;
- **access state** (below);
- **metadata**: title, authors, published and modified dates (`YYYY-MM-DD`), canonical URL, language and where the language came from;
- **content**: `markdown`, plus `blocks`, plus outlinks and structured data (JSON-LD, microdata, OpenGraph);
- **warnings**: anything a consumer should know, such as truncation or a parse error.

### Access states

A document's `access` says what its text reflects, so a consumer never mistakes an empty or partial document for a complete one:

| Access | Meaning | Text |
|---|---|---|
| `open` | the page's main content | yes |
| `paywall-stripped` | the page declared paywalled sections; they were removed, and full-text fields dropped from its structured data | the free part only |
| `paywall-withheld` | the page declared itself not free, without naming sections that can be located exactly | none; metadata kept, full-text fields dropped |
| `ai-use-withheld` | the response's `Content-Usage` header says no to AI use | none |
| `blocked` | a bot-protection challenge or a payment wall; not bypassed | none |
| `http-error` | the server answered with an error status | none |
| `unsupported` | a content type not processed yet | none |

The snapshot is stored in every case: it is the record of what was seen and why the text is absent.

### Why blocks with offsets

The main content is Markdown, because that is what LLM applications consume. But a flat string loses structure, and a DOM is too heavy to carry around. Each `Block` is a span `markdown[start:end]` with a kind (`heading`, `paragraph`, `list`, `table`, `code`, `quote`) and, for headings, a level. Blocks are ordered and never overlap; the model refuses a document whose blocks break this.

Offsets into the stored Markdown are also what evidence will point to (milestone 1D): a quote is verified by finding it at a character span of a specific document, which is derived deterministically from a specific stored snapshot.

### Deterministic document ids

A document's id is derived from its snapshot id and the processor version (`document_id()`). Re-processing the same snapshot with the same processor gives the same id, so re-running a job does not create duplicates. A new processor version gives a new document next to the old one, so improvements can be compared on the same stored bytes without refetching.

## Storage

Records live in `src/smart_crawler/storage/`, following [ADR 0009](../decisions/0009-sqlite-first-storage.md). The data directory (default `data/store`, set by `SMART_CRAWLER_DATA_DIR`) holds:

```
data/store/
  smart_crawler.db          SQLite in WAL mode: policy_decisions, snapshots, documents
  blobs/ab/cd/<sha256>.gz   raw bodies, gzip-compressed, named by their SHA-256
```

- **Each record is stored as its full JSON**, plus a few indexed columns (URL, time, hash, foreign keys) for queries. The JSON is the record; the columns are an index into it.
- **Writes are crash-safe.** Every write is a single SQLite statement, so a record is either fully stored or absent. A snapshot's blob is written first (to a temporary file, flushed to disk, then renamed into place) and its row second. A crash in between leaves at worst an unreferenced blob, never a row whose bytes are missing.
- **Integrity is checked, not assumed.** Saving a snapshot whose body does not hash to its `body_sha256` is refused. Reading a blob whose content no longer matches its name raises an error instead of returning wrong bytes. Foreign keys tie snapshots to the decisions that allowed them and documents to their snapshots.
- **Migrations** are numbered SQL scripts. The database's `user_version` records how many have been applied, and opening a database applies the rest, each in its own transaction.

## What comes later

- **Evidence and field values** (milestone 1D): a value with its quote, character span, method, confidence and verification status.
- **`capabilities_used` and `degraded`** (milestone 1C): which capability tiers produced an output.
- **Version lineage, SimHash and change classes** (milestone 1E).
