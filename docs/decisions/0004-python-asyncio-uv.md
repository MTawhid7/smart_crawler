# 0004. Python 3.12, asyncio and uv

## Status

Accepted (2026-11-30). Proposed in design, approved by project owner.

## Context

The libraries this project depends on — trafilatura, extruct, htmldate, Docling, Protego, Playwright, the typed-value parsers, small local models such as GLiNER2 — are Python-first ([tools landscape](../research/tools-landscape.md)). The workload is dominated by waiting on networks, not by computation. v0 used threads with Playwright's synchronous API, one full browser process per thread, and serialized its workers through a global lock ([assessment §3.5](../assessment/2026-11-30-v0-prototype-assessment.md#35-durability-and-concurrency-defects)).

## Decision

- **Language:** Python, version 3.12 or later (`requires-python = ">=3.12"`).
- **Concurrency:** asyncio throughout the v1 core — `httpx.AsyncClient` for HTTP, Playwright's async API with one browser and multiple contexts for rendering. CPU-heavy steps (PDF parsing, model inference) run off the event loop in threads or processes.
- **Environment:** `uv` for dependency management and locking; `ruff` for linting and formatting; `mypy --strict` for v1 code.

## Consequences

- One concurrency model, with per-host politeness and global limits expressed as asyncio primitives rather than locks around blocking calls.
- Blocking libraries must be wrapped explicitly, or they stall every task.
- Python's speed is not the bottleneck for an I/O-bound crawler at this scale; if it becomes one (e.g., parsing at very high volume), hot paths can move to compiled libraries.

## Alternatives considered

- **Go or Rust:** faster and good at concurrency, but the extraction and document-parsing ecosystem we rely on is Python.
- **Threads (as in v0):** simpler to start with, but shared state and blocking browser calls led to the lock contention found in v0.
- **Trio or AnyIO-only code:** sound designs, but Playwright and httpx are used most widely with asyncio.
