# Smart Crawler

A reusable acquisition layer for LLM applications, being rebuilt as v1: it will find, fetch, extract and verify information from the web, and return it with full provenance — every value traceable to the exact passage of a stored page it came from.

## Status

- **v0 prototype** — an LLM-guided browser crawler built as a spike — is preserved unchanged at git tag `v0-prototype`. Its [assessment](docs/assessment/2026-11-30-v0-prototype-assessment.md) explains why it is not the foundation going forward.
- **v1** is in development. Phase 0 (foundation) is complete. In Phase 1 (a deterministic-first walking skeleton), milestone 1A built `fetch` and 1B built the evaluation harness and recorded the first [fetch baseline](docs/evaluation/results/2026-11-30-fetch-baseline.md); see the [roadmap](docs/roadmap.md).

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

## Using v1 (in development)

Milestone 1A provides `fetch`: one URL in, one clean Markdown document out, with its provenance stored. No LLM or API key is needed.

1. Install dependencies: `uv sync`.
2. Set `SMART_CRAWLER_CONTACT_URL` in `.env` to the project's repository URL. Live fetching refuses to start without it ([configuration](docs/reference/configuration.md)).
3. Fetch a page:
   ```bash
   uv run smart-crawler fetch https://en.wikipedia.org/wiki/Jupiter
   uv run smart-crawler fetch --json https://en.wikipedia.org/wiki/Jupiter
   ```
   Snapshots, policy decisions and documents are stored under `data/store/`. See the [CLI reference](docs/reference/cli.md) and [the fetch pipeline](docs/concepts/fetch-pipeline.md).

## Running the v0 prototype

The prototype still runs from this tree as `smart-crawler-v0` until milestone 1E removes its code; after that it is available at tag `v0-prototype`. It needs Google Chrome Canary and a Gemini API key.

1. Install dependencies:
   ```bash
   uv sync
   ```
2. Copy `.env.example` to `.env` and set `GEMINI_API_KEY` (from [Google AI Studio](https://aistudio.google.com/apikey)), `GEMINI_MODEL`, and `CHROME_CANARY_PATH`.
3. Run interactively, or with arguments:
   ```bash
   .venv/bin/smart-crawler-v0
   .venv/bin/smart-crawler-v0 "https://science.nasa.gov/solar-system/planets/" \
     --goal "Find the 8 major planets, with name, short description and image URL." \
     --max-steps 5 --delay 2.0 --output-dir data/smart_crawl/nasa_planets
   ```
   Results are written to the output directory as `results.json`, `results.db` and downloaded images. Run `.venv/bin/smart-crawler-v0 --help` for all flags.

## Development

```bash
make check   # lint, type-check, tests, docs link check, public-readiness check
```

Individual targets: `make lint`, `make typecheck`, `make test`, `make docs-check`, `make readiness`. CI runs `make check` on every push.

## Responsible crawling

v1 identifies itself honestly as `SmartCrawler/<version> (+<contact URL>)` on every request, honors robots.txt for autonomous crawling and explicit AI-usage signals for every request, never bypasses bot protection or paywalls, and refuses to fetch live pages until `SMART_CRAWLER_CONTACT_URL` is set — to the project's repository URL, never a personal email address ([ADR 0008](docs/decisions/0008-crawler-etiquette.md)).

## License

[Apache-2.0](LICENSE).
