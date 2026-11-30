# 0014. Apache-2.0 license and fixture redistribution policy

## Status

Accepted (2026-11-30). Decided by: project owner (design session).

## Context

The repository will be public on GitHub. The license determines which dependencies can be used and how others can reuse the work. The evaluation harness needs recorded copies of web pages (fixtures), most of which are third-party content that may not be redistributed. A public repository must also never contain secrets, local paths or personal details.

## Decision

- The project is licensed under **Apache-2.0** (`LICENSE`, and `license = "Apache-2.0"` in `pyproject.toml`).
- **Dependencies** must have compatible licenses; permissive licenses are preferred. Tools under AGPL/GPL or revenue-threshold licenses (e.g., Firecrawl, Marker, MinerU) may only be optional, separately installed adapters, and only after a license review recorded in an ADR.
- **Fixtures:** only redistributable pages are committed — Wikipedia (CC BY-SA, with attribution), US federal public-domain pages, openly licensed papers, and our own synthetic pages — each with a license and attribution record. Everything else lives in a gitignored `eval/fixtures/local/` and is re-recorded by script (corpus spec in `docs/evaluation/corpus.md`).
- **Public readiness** is checked in CI (`scripts/check_public_readiness.py`): no environment files, crawl output, databases, absolute home paths or secret-like strings in tracked files.
- The crawler's contact URL is the repository URL; it is never a personal email address.

## Consequences

- CI replays only the committed fixture subset; full-corpus replay runs locally.
- Every new dependency needs a license check.
- Contributors and users get clear reuse rights, including a patent grant.

## Alternatives considered

- **MIT:** simpler, but no explicit patent grant; Apache-2.0 also matches key dependencies (trafilatura, Crawlee, Playwright).
- **Private repository:** would allow committing all fixtures, but the project owner chose to publish.
