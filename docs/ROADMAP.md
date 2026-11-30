# Smart Crawler — Advanced Features Roadmap

A step-by-step plan for evolving `smart-crawler` into a production-grade, research-capable intelligent crawler.

---

## Milestone 1: Clean Content Extraction & Faster Browser Loading *(Implemented)*
- [x] **Main-Content HTML-to-Markdown Extractor:** Strip `<nav>`, `<footer>`, `<aside>`, `<script>`, and `<style>` noise; prefer `<main>` / `<article>`; preserve headings, lists, links, and Markdown tables.
- [x] **Smart Resource Blocking:** Intercept and skip heavy `font` and `media` (audio/video) requests in Playwright so modern pages load faster and use less bandwidth.
- [x] **Larger Context Budget:** Increase snapshot text budget to 24,000 characters to take advantage of `gemini-4-hydrogen`'s 1M-token context window.

## Milestone 2: PDF & Document Reading (Multimodal) *(Implemented)*
- [x] Detect `.pdf` links and `application/pdf` responses.
- [x] Download PDFs locally and pass them to `gemini-4-hydrogen` via multimodal `Part.from_bytes` so the crawler can read research papers, reports, and books.

## Milestone 3: Multi-Page URL Frontier, `sitemap.xml` & Resume *(Implemented)*
- [x] Add a breadth-first URL queue with `--max-depth` and `--max-pages` limits.
- [x] Parse `sitemap.xml` for automatic page discovery.
- [x] Support `--include` / `--exclude` wildcard path filters (e.g. `/docs/**`).
- [x] Cache visited URLs and extracted pages in SQLite so interrupted crawls can resume.

## Milestone 4: Search-First Discovery & Retries *(Implemented)*
- [x] Add retry with exponential backoff for transient `429` / `503` / timeout errors.
- [x] Support goal-only runs (no starting URL required) by querying web search first to discover candidate URLs.

## Milestone 5: Parallel Workers & Rich Exports *(Implemented)*
- [x] Crawl multiple queued URLs concurrently while enforcing per-domain rate limits.
- [x] Export clean per-page Markdown files alongside `results.json` and `results.db`.
