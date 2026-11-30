# 0012. Capability tiers and graceful degradation

## Status

Accepted (2026-11-30). Decided by: project owner (design session) for the requirement and for English-first dictionaries; mechanism proposed in design, approved by project owner.

## Context

The project owner requires a deterministic layer that navigates, extracts and organizes information with conventional algorithms, heuristics and rules, so that the system stays usable when LLMs are unavailable, API keys are missing, or quotas are exhausted — and wants deterministic and LLM approaches to complement each other ([design Context](../design/2026-11-30-v1-platform-design.md#context)). v0 had no path at all without Gemini. Classic web information extraction and question answering show how much can be done without language models ([classic web IE](../research/classic-web-information-extraction.md); [deterministic QA](../research/deterministic-qa-and-weak-supervision.md)).

## Decision

We will organize every capability into **tiers** and route between them at run time ([design §5.1–§5.3](../design/2026-11-30-v1-platform-design.md#51-capability-tiers--graceful-degradation)):

- **D — deterministic floor:** always on; pure-Python libraries, no model downloads, no paid APIs.
- **L — local models:** optional extra (`[local]`), CPU-only, offline, no keys.
- **A — API services:** optional LLM and search APIs.
- A **CapabilityRegistry** detects keys and installed extras, tracks quota and authentication failures with per-provider **circuit breakers**, and supports a forced offline (`--no-llm`) mode.
- A **StrategyRouter** gives every step an ordered list of strategies with their required capabilities, and fails over mid-job.
- A per-job **`llm_policy`**: `off`, `gap_fill` (default), `verify`, `full`.
- **Never silent:** every value records its method and confidence; every output records `capabilities_used` and a `degraded` flag; degraded items can be re-enriched later from stored snapshots.
- Every LLM role has a deterministic fallback (design §5.3). Research without keys uses open sources (Wikipedia, arXiv, OpenAlex, Crossref, PubMed, OpenSearch) with a coverage warning; a non-LLM search provider keeps general web research alive when the LLM is down.
- **Languages:** dictionaries and rules start in **English**; every document's language is detected and recorded; deterministic field mapping on other languages is flagged as lower confidence; languages are added later as data files.

## Consequences

- Every step needs at least one deterministic strategy before it ships.
- More code paths, each covered by the evaluation harness, which reports results per tier.
- The LLM's value becomes measurable as the difference between tiers.

## Alternatives considered

- **Two parallel pipelines with a switch:** duplicated logic, a rotting deterministic path, no learning between them.
- **LLM-first with deterministic fallback only on failure:** high cost; the fallback is rarely run and breaks unnoticed.
