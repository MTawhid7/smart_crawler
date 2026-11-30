# 0005. Provenance-first data model

## Status

Accepted (2026-11-30). Proposed in design, approved by project owner.

## Context

LLM applications use this system because they need information they can check. v0 stored a URL and an unchecked quote per item, kept no copy of what it fetched, and took `source_url` from the LLM ([assessment §3.2](../assessment/2026-11-30-v0-prototype-assessment.md#32-anti-hallucination-exists-only-in-the-prompt), [§3.8](../assessment/2026-11-30-v0-prototype-assessment.md#38-a-data-model-too-shallow-for-llm-applications)). Research on attribution shows that verbatim evidence can be checked mechanically and cheaply ([verification and attribution](../research/verification-and-attribution.md)).

## Decision

We will make provenance a first-class part of the data model ([design §5.4](../design/2026-11-30-v1-platform-design.md#54-api-and-data-contracts)):

- **Snapshot** — immutable record of one fetch: raw bytes stored under their SHA-256, headers, request and final URL, redirect chain, status, fetch time, fetch tier, request class and policy decisions.
- **Document** — derived from a snapshot: Markdown with block offsets, metadata, structured data, tables, key-value pairs, records, typed entities, SimHash, and version lineage.
- **Evidence** — document id, URL, verbatim quote, character span, snapshot hash, and verification status (`verified`, `fuzzy`, `unverified`) with method and score.
- **Field values** carry `value`, `normalized`, `method`, `confidence` and `evidence`.
- **Honesty rules:** a value is `verified` only if its quote is found in the processed snapshot text and any numbers or dates in the value appear in the quote; `source_url` always comes from the fetch record.
- Snapshots can be exported as WARC files.

## Consequences

- Every output can be audited and re-verified later, and outputs produced while a capability was unavailable can be **re-enriched from stored snapshots without refetching**.
- Raw bytes take storage; retention becomes a configurable policy.
- Schema changes need migrations and care, because derived data must stay traceable to its snapshot.

## Alternatives considered

- **Store only extracted results (as in v0):** cheap, but nothing can be re-verified or re-extracted.
- **Store only Markdown:** loses the metadata, structured data and exact bytes that provenance and re-extraction need.
