"""Generic, LLM-guided crawl loop, image downloader, and structured storage."""

import json
import re
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import requests

from smart_crawler.agent import ExtractedItem, GeminiCrawlAgent
from smart_crawler.browser import BrowserController, PageSnapshot
from smart_crawler.config import SmartCrawlerConfig
from smart_crawler.discovery import discover_urls_from_goal
from smart_crawler.documents import download_pdf, is_pdf_url
from smart_crawler.frontier import CrawlFrontier, DomainRateLimiter, discover_sitemap_urls


def _safe_filename(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", text.lower()).strip("_")
    return slug[:60] or "image"


def _download_images(
    items: list[dict[str, object]],
    images_dir: Path,
    delay_seconds: float,
) -> int:
    """Download unique high-res image URLs collected during the crawl."""
    images_dir.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers.update({"User-Agent": "SmartCrawlerLearningBot/0.1 (educational)"})

    seen_urls: set[str] = set()
    downloaded = 0

    for item in items:
        local_paths: list[str] = []
        for idx, img_url in enumerate(item.get("image_urls", [])):
            if not isinstance(img_url, str) or not img_url.startswith("http"):
                continue
            ext = Path(urlparse(img_url).path).suffix.lower()
            if ext not in {".jpg", ".jpeg", ".png", ".gif", ".webp"}:
                ext = ".jpg"

            filename = f"{_safe_filename(str(item.get('title', 'item')))}_{idx}{ext}"
            target_path = images_dir / filename

            if img_url in seen_urls or target_path.exists():
                local_paths.append(str(target_path))
                continue

            try:
                resp = session.get(img_url, timeout=15)
                resp.raise_for_status()
                content_type = resp.headers.get("Content-Type", "")
                if not content_type.startswith("image/"):
                    continue
                target_path.write_bytes(resp.content)
                seen_urls.add(img_url)
                local_paths.append(str(target_path))
                downloaded += 1
                time.sleep(delay_seconds)
            except requests.RequestException as exc:
                print(f"   Warning: could not download {img_url}: {exc}")

        item["local_image_paths"] = local_paths

    return downloaded


def _save_results(
    start_url: str,
    goal: str,
    items: list[dict[str, object]],
    output_dir: Path,
) -> tuple[Path, Path]:
    """Save extracted items to both JSON and SQLite."""
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "results.json"
    db_path = output_dir / "results.db"

    payload = {
        "start_url": start_url,
        "goal": goal,
        "crawled_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_items": len(items),
        "items": items,
    }
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    if db_path.exists():
        db_path.unlink()
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE extracted_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                summary TEXT,
                fields_json TEXT,
                image_urls_json TEXT,
                local_image_paths_json TEXT,
                local_document_path TEXT,
                source_url TEXT NOT NULL,
                evidence_quote TEXT
            )
            """
        )
        conn.executemany(
            """
            INSERT INTO extracted_items (
                title, summary, fields_json, image_urls_json,
                local_image_paths_json, local_document_path, source_url, evidence_quote
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    str(item["title"]),
                    str(item["summary"]),
                    json.dumps(item["fields"], ensure_ascii=False),
                    json.dumps(item["image_urls"], ensure_ascii=False),
                    json.dumps(item.get("local_image_paths", []), ensure_ascii=False),
                    item.get("local_document_path"),
                    str(item["source_url"]),
                    str(item["evidence_quote"]),
                )
                for item in items
            ],
        )
        conn.commit()

    return json_path, db_path


def _normalize_item(
    item: ExtractedItem,
    local_document_path: str | None = None,
) -> dict[str, object]:
    try:
        parsed_fields = json.loads(item.fields_json) if item.fields_json else {}
    except json.JSONDecodeError:
        parsed_fields = {"raw_fields": item.fields_json}

    return {
        "title": item.title,
        "summary": item.summary,
        "fields": parsed_fields,
        "image_urls": item.image_urls,
        "source_url": item.source_url,
        "evidence_quote": item.evidence_quote,
        "local_document_path": local_document_path,
    }


def _collect_items(
    raw_items: list[ExtractedItem],
    collected: list[dict[str, object]],
    seen_keys: set[tuple[str, str]],
    local_document_path: str | None = None,
) -> None:
    for raw_item in raw_items:
        item = _normalize_item(raw_item, local_document_path=local_document_path)
        dedup_key = (str(item["title"]), str(item["source_url"]))
        if dedup_key not in seen_keys:
            seen_keys.add(dedup_key)
            collected.append(item)


def _process_pdf_url(
    pdf_url: str,
    goal: str,
    agent: GeminiCrawlAgent,
    config: SmartCrawlerConfig,
    collected: list[dict[str, object]],
    seen_keys: set[tuple[str, str]],
) -> None:
    print(f"  Downloading PDF -> {pdf_url}")
    pdf_path = download_pdf(
        pdf_url,
        docs_dir=config.output_dir / "documents",
        delay_seconds=min(config.politeness_delay_seconds, 1.0),
    )
    print(f"  Reading PDF with Gemini ({pdf_path.name})...")
    pdf_decision = agent.extract_from_pdf(goal=goal, pdf_path=pdf_path, source_url=pdf_url)
    print(f"  PDF extraction reasoning: {pdf_decision.reasoning}")
    _collect_items(
        pdf_decision.extracted_items,
        collected,
        seen_keys,
        local_document_path=str(pdf_path),
    )


def _resolve_clicked_href(snapshot: PageSnapshot, element_id: int) -> str | None:
    for el in snapshot.interactive_elements:
        if el.element_id == element_id:
            return el.href
    return None


def _save_page_markdown(snapshot: PageSnapshot, pages_dir: Path) -> Path:
    """Export a crawled page's clean Markdown content to output_dir/pages/."""
    pages_dir.mkdir(parents=True, exist_ok=True)
    slug = _safe_filename(snapshot.title or urlparse(snapshot.url).path or "page")
    target = pages_dir / f"{slug}.md"
    content = (
        f"# {snapshot.title or snapshot.url}\n\n"
        f"- **URL:** {snapshot.url}\n"
        f"- **Captured (UTC):** {datetime.now(timezone.utc).isoformat()}\n\n"
        f"---\n\n"
        f"{snapshot.visible_text}\n"
    )
    target.write_text(content, encoding="utf-8")
    return target


def _save_markdown_report(
    start_url: str,
    goal: str,
    items: list[dict[str, object]],
    output_dir: Path,
) -> Path:
    """Write a human-readable Markdown summary report of all extracted items."""
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / "report.md"
    lines = [
        "# Smart Crawler Report",
        "",
        f"- **Source / Seed:** {start_url}",
        f"- **Goal:** {goal}",
        f"- **Total Extracted Items:** {len(items)}",
        f"- **Generated (UTC):** {datetime.now(timezone.utc).isoformat()}",
        "",
        "---",
        "",
    ]
    for idx, item in enumerate(items, start=1):
        lines.append(f"## {idx}. {item['title']}")
        lines.append(f"- **Source:** {item['source_url']}")
        if item.get("summary"):
            lines.append(f"- **Summary:** {item['summary']}")
        if item.get("fields"):
            lines.append(f"- **Fields:** `{json.dumps(item['fields'], ensure_ascii=False)}`")
        if item.get("evidence_quote"):
            lines.append(f"> {item['evidence_quote']}")
        if item.get("local_image_paths"):
            lines.append(f"- **Images:** {', '.join(str(p) for p in item['local_image_paths'])}")
        if item.get("local_document_path"):
            lines.append(f"- **Document:** `{item['local_document_path']}`")
        lines.append("")

    report_path.write_text("\n".join(lines), encoding="utf-8")
    return report_path


def _load_existing_items(
    output_dir: Path,
) -> tuple[list[dict[str, object]], set[tuple[str, str]]]:
    """Load previously saved items from results.json when resuming a crawl."""
    json_path = output_dir / "results.json"
    if not json_path.exists():
        return [], set()
    try:
        payload = json.loads(json_path.read_text(encoding="utf-8"))
        items = payload.get("items", [])
        seen = {(str(it["title"]), str(it["source_url"])) for it in items}
        return items, seen
    except Exception:
        return [], set()


def _crawl_html_page(
    url: str,
    depth: int,
    goal: str,
    browser: BrowserController,
    agent: GeminiCrawlAgent,
    frontier: CrawlFrontier,
    rate_limiter: DomainRateLimiter,
    config: SmartCrawlerConfig,
    visited_urls: set[str],
    collected: list[dict[str, object]],
    seen_keys: set[tuple[str, str]],
    collect_lock: threading.Lock,
) -> None:
    """Interact with a single HTML page (scrolling/clicking) and enqueue child links."""
    rate_limiter.wait_for_slot(url)
    browser.goto(url)
    for step in range(1, config.max_steps + 1):
        snapshot = browser.snapshot()
        _save_page_markdown(snapshot, config.output_dir / "pages")
        with collect_lock:
            visited_urls.add(snapshot.url)
            visited_snapshot = set(visited_urls)
        print(f"  [Step {step}/{config.max_steps}] {snapshot.title} ({snapshot.url})")

        decision = agent.decide(
            goal=goal, snapshot=snapshot, step=step, visited_urls=visited_snapshot
        )
        print(f"    LLM reasoning: {decision.reasoning}")
        print(f"    Next action:   {decision.next_action}")

        with collect_lock:
            _collect_items(decision.extracted_items, collected, seen_keys)

        if depth < config.max_depth:
            for el in snapshot.interactive_elements:
                if el.href:
                    frontier.enqueue(el.href, depth + 1)

        if decision.next_action == "done":
            break
        elif decision.next_action == "scroll_down":
            if not snapshot.can_scroll_more:
                print("    Reached bottom of page; finishing page.")
                break
            browser.scroll_down()
        elif decision.next_action == "click_element":
            if decision.target_element_id is None:
                break
            clicked_href = _resolve_clicked_href(snapshot, decision.target_element_id)
            if clicked_href and is_pdf_url(clicked_href):
                rate_limiter.wait_for_slot(clicked_href)
                with collect_lock:
                    visited_urls.add(clicked_href)
                    _process_pdf_url(clicked_href, goal, agent, config, collected, seen_keys)
                break
            try:
                browser.click_element(decision.target_element_id)
            except Exception as exc:
                print(f"    Could not click element {decision.target_element_id}: {exc}")
                break
        elif decision.next_action == "goto_url":
            if not decision.target_url:
                break
            if is_pdf_url(decision.target_url):
                rate_limiter.wait_for_slot(decision.target_url)
                with collect_lock:
                    visited_urls.add(decision.target_url)
                    _process_pdf_url(
                        decision.target_url, goal, agent, config, collected, seen_keys
                    )
                break
            if depth < config.max_depth:
                frontier.enqueue(decision.target_url, depth + 1)
            break


def run_smart_crawl(
    start_url: str | None,
    goal: str,
    config: SmartCrawlerConfig,
    download_images: bool = True,
) -> list[dict[str, object]]:
    """Run a gentle, frontier-backed, LLM-guided crawl (from start_url or search discovery)."""
    agent = GeminiCrawlAgent(config)

    if start_url:
        seed_urls = [start_url]
        base_domain = urlparse(start_url).netloc
        same_domain_only = True
    else:
        print(f"No starting URL provided — searching the web for: {goal!r}")
        seed_urls = discover_urls_from_goal(goal, config, max_urls=config.max_pages)
        if not seed_urls:
            raise RuntimeError("Search discovery did not return any URLs for the given goal.")
        print("  Discovered candidate URLs:")
        for u in seed_urls:
            print(f"    - {u}")
        base_domain = ""
        same_domain_only = False

    frontier = CrawlFrontier(
        db_path=config.output_dir / "crawl_state.db",
        base_domain=base_domain,
        max_depth=config.max_depth,
        include_patterns=list(config.include_patterns),
        exclude_patterns=list(config.exclude_patterns),
        same_domain_only=same_domain_only,
        resume=config.resume,
    )

    if config.resume:
        collected, seen_keys = _load_existing_items(config.output_dir)
    else:
        collected, seen_keys = [], set()

    for seed in seed_urls:
        frontier.enqueue(seed, depth=0)

    if start_url and config.use_sitemap:
        print(f"Checking /sitemap.xml for {base_domain}...")
        sitemap_urls = discover_sitemap_urls(
            start_url,
            include_patterns=list(config.include_patterns),
            exclude_patterns=list(config.exclude_patterns),
        )
        added = sum(1 for u in sitemap_urls if frontier.enqueue(u, depth=1))
        print(f"  Queued {added} URLs from sitemap.xml.")

    visited_urls = frontier.known_urls()
    rate_limiter = DomainRateLimiter(config.politeness_delay_seconds)
    collect_lock = threading.Lock()
    pages_state = {"count": 0}

    def _claim_page() -> tuple[int, str, int] | None:
        with collect_lock:
            if pages_state["count"] >= config.max_pages:
                return None
            next_item = frontier.pop_next()
            if next_item is None:
                return None
            pages_state["count"] += 1
            return pages_state["count"], next_item[0], next_item[1]

    def _worker_loop() -> None:
        with BrowserController(config) as browser:
            while True:
                claimed = _claim_page()
                if claimed is None:
                    break
                page_num, url, depth = claimed
                print(f"\n[Page {page_num}/{config.max_pages} | depth={depth}] {url}")
                try:
                    if is_pdf_url(url):
                        rate_limiter.wait_for_slot(url)
                        with collect_lock:
                            _process_pdf_url(url, goal, agent, config, collected, seen_keys)
                    else:
                        _crawl_html_page(
                            url,
                            depth,
                            goal,
                            browser,
                            agent,
                            frontier,
                            rate_limiter,
                            config,
                            visited_urls,
                            collected,
                            seen_keys,
                            collect_lock,
                        )
                    frontier.mark_status(url, "done")
                except Exception as exc:
                    print(f"  Error crawling {url}: {exc}")
                    frontier.mark_status(url, "failed")

    worker_count = max(1, min(config.workers, config.max_pages))
    if worker_count == 1:
        _worker_loop()
    else:
        with ThreadPoolExecutor(max_workers=worker_count) as pool:
            futures = [pool.submit(_worker_loop) for _ in range(worker_count)]
            for future in futures:
                future.result()

    if download_images and collected:
        print("\nDownloading collected high-resolution images...")
        dl_count = _download_images(
            collected,
            images_dir=config.output_dir / "images",
            delay_seconds=min(config.politeness_delay_seconds, 0.5),
        )
        print(f"  Downloaded {dl_count} images.")

    seed_label = start_url or "search://gemini-grounding"
    json_path, db_path = _save_results(seed_label, goal, collected, config.output_dir)
    report_path = _save_markdown_report(seed_label, goal, collected, config.output_dir)
    print(f"\nSaved {len(collected)} items to:")
    print(f"  JSON:   {json_path}")
    print(f"  SQLite: {db_path}")
    print(f"  Report: {report_path}")
    return collected
