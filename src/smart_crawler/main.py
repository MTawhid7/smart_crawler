"""CLI entry point for the generic LLM-guided Chrome Canary crawler."""

import argparse
from pathlib import Path

from smart_crawler.config import SmartCrawlerConfig
from smart_crawler.crawler import run_smart_crawl


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Generic browser-based web crawler guided by Gemini (using Chrome Canary)."
    )
    parser.add_argument(
        "url",
        nargs="?",
        help="Starting URL to crawl (if omitted, you will be prompted interactively).",
    )
    parser.add_argument(
        "--goal",
        default=None,
        help="Plain-English prompt describing what data you want to collect.",
    )
    parser.add_argument(
        "--max-steps",
        type=int,
        default=6,
        help="Maximum browser/LLM steps per page (default: 6).",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=5,
        help="Maximum number of pages to crawl across the frontier (default: 5).",
    )
    parser.add_argument(
        "--max-depth",
        type=int,
        default=1,
        help="Maximum link depth from start_url (default: 1).",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=1,
        help="Number of parallel browser workers (default: 1).",
    )
    parser.add_argument(
        "--use-sitemap",
        action="store_true",
        help="Discover initial URLs from /sitemap.xml.",
    )
    parser.add_argument(
        "--include",
        action="append",
        default=[],
        help="Path wildcard to include (e.g. --include '/docs/*'). Repeatable.",
    )
    parser.add_argument(
        "--exclude",
        action="append",
        default=[],
        help="Path wildcard to exclude (e.g. --exclude '*/login*'). Repeatable.",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume an interrupted crawl from crawl_state.db in --output-dir.",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=2.0,
        help="Polite wait time in seconds between page actions (default: 2.0).",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run Chrome Canary invisibly in the background instead of showing the window.",
    )
    parser.add_argument(
        "--skip-images",
        action="store_true",
        help="Skip downloading images referenced in extracted items.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/smart_crawl"),
        help="Directory for results.json, results.db, and images/ (default: data/smart_crawl).",
    )
    return parser


def _prompt_if_missing(args: argparse.Namespace) -> tuple[str | None, str]:
    """Prompt interactively when URL or --goal are not provided on the command line."""
    url: str | None = args.url
    goal: str | None = args.goal

    if not url and not goal:
        raw_url = input(
            "Starting URL (press Enter to search the web automatically): "
        ).strip()
        url = raw_url or None

    if not goal:
        goal = input("Prompt / Goal (what data do you want to collect?): ").strip()
    if not goal:
        raise SystemExit("A prompt/goal is required.")

    return url, goal


def main() -> None:
    parser = build_arg_parser()
    args = parser.parse_args()
    url, goal = _prompt_if_missing(args)

    config = SmartCrawlerConfig.from_env(
        headless=args.headless,
        max_steps=args.max_steps,
        max_pages=args.max_pages,
        max_depth=args.max_depth,
        workers=args.workers,
        use_sitemap=args.use_sitemap,
        include_patterns=tuple(args.include),
        exclude_patterns=tuple(args.exclude),
        resume=args.resume,
        politeness_delay_seconds=args.delay,
        output_dir=args.output_dir,
    )
    run_smart_crawl(
        start_url=url,
        goal=goal,
        config=config,
        download_images=not args.skip_images,
    )


if __name__ == "__main__":
    main()
