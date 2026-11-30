# Smart Crawler

A reusable acquisition layer for LLM applications, being rebuilt as v1: it will find, fetch, extract and verify information from the web, and return it with full provenance — every value traceable to the exact passage of a stored page it came from.

## Status

- **v0 prototype** — an LLM-guided browser crawler built as a spike — is preserved unchanged at git tag `v0-prototype`. Its [assessment](docs/assessment/2026-11-30-v0-prototype-assessment.md) explains why it is not the foundation going forward.
- **v1** is in development. **Phase 0 (foundation) is complete:** design, decisions, research notes, evaluation methodology, tooling. Phase 1 (a deterministic-first walking skeleton) is next; see the [roadmap](docs/roadmap.md).

## What v1 will do

Five operations on one core, each usable from Python, a CLI and an MCP server:

| Operation | Input → output |
|---|---|
| `fetch` | a URL → a clean, provenance-tagged document |
| `research` | a question → ranked, verified evidence with citations, and optionally a cited answer |
| `ingest` | sources (URLs, sitemaps, a site) → clean, chunked documents for a knowledge base |
| `extract` | pages and a schema → records whose every field carries evidence |
| `watch` | sources → reports of meaningful changes |

Every operation works **without any LLM or API key** using deterministic algorithms, and gets better when LLMs are available; outputs say which capabilities produced them ([design](docs/design/2026-11-30-v1-platform-design.md#51-capability-tiers--graceful-degradation)).

## Documentation

Start at the [documentation index](docs/index.md). Highlights:
- [v1 platform design](docs/design/2026-11-30-v1-platform-design.md)
- [Architecture decision records](docs/decisions/README.md)
- [Research notes](docs/research/README.md)
- [Evaluation methodology](docs/evaluation/methodology.md)

## Running the v0 prototype

The prototype still runs from this tree (its code lives in `src/smart_crawler/` until v1 replaces it). It needs Google Chrome Canary and a Gemini API key.

1. Install dependencies:
   ```bash
   uv sync
   ```
2. Copy `.env.example` to `.env` and set `GEMINI_API_KEY` (from [Google AI Studio](https://aistudio.google.com/apikey)), `GEMINI_MODEL`, and `CHROME_CANARY_PATH`.
3. Run interactively, or with arguments:
   ```bash
   .venv/bin/smart-crawler
   .venv/bin/smart-crawler "https://science.nasa.gov/solar-system/planets/" \
     --goal "Find the 8 major planets, with name, short description and image URL." \
     --max-steps 5 --delay 2.0 --output-dir data/smart_crawl/nasa_planets
   ```
   Results are written to the output directory as `results.json`, `results.db` and downloaded images. Run `.venv/bin/smart-crawler --help` for all flags.

## Development

```bash
make check   # lint, type-check, tests, docs link check, public-readiness check
```

Individual targets: `make lint`, `make typecheck`, `make test`, `make docs-check`, `make readiness`. CI runs `make check` on every push.

## Responsible crawling

v1 identifies itself honestly as `SmartCrawler/<version> (+<contact URL>)` on every request, honors robots.txt for autonomous crawling and explicit AI-usage signals for every request, never bypasses bot protection or paywalls, and refuses to fetch live pages until `SMART_CRAWLER_CONTACT_URL` is set — to the project's repository URL, never a personal email address ([ADR 0008](docs/decisions/0008-crawler-etiquette.md)).

## License

[Apache-2.0](LICENSE).
