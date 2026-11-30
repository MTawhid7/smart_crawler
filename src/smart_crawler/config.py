"""Configuration and environment loading for Smart Crawler."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

DEFAULT_CHROME_CANARY_PATH = (
    "/Applications/Google Chrome Canary.app/Contents/MacOS/Google Chrome Canary"
)


@dataclass(frozen=True)
class SmartCrawlerConfig:
    """Settings for gentle browser-based crawling and Gemini LLM guidance."""

    gemini_api_key: str
    gemini_model: str = "gemini-4-hydrogen"
    chrome_executable_path: Path = Path(DEFAULT_CHROME_CANARY_PATH)

    # Gentle defaults so we never overwhelm any website
    politeness_delay_seconds: float = 2.0
    navigation_timeout_ms: int = 20_000
    max_steps: int = 8
    max_pages: int = 5
    max_depth: int = 1
    workers: int = 1
    use_sitemap: bool = False
    include_patterns: tuple[str, ...] = ()
    exclude_patterns: tuple[str, ...] = ()
    resume: bool = False
    headless: bool = False
    respect_robots_txt: bool = True
    block_heavy_resources: bool = True

    output_dir: Path = Path("data/smart_crawl")

    @classmethod
    def from_env(
        cls,
        *,
        headless: bool = False,
        max_steps: int = 8,
        max_pages: int = 5,
        max_depth: int = 1,
        workers: int = 1,
        use_sitemap: bool = False,
        include_patterns: tuple[str, ...] = (),
        exclude_patterns: tuple[str, ...] = (),
        resume: bool = False,
        politeness_delay_seconds: float = 2.0,
        output_dir: Path = Path("data/smart_crawl"),
        require_api_key: bool = True,
    ) -> "SmartCrawlerConfig":
        """Load API key and browser path from .env / environment variables."""
        load_dotenv()

        api_key = os.getenv("GEMINI_API_KEY", "").strip()
        if require_api_key and (not api_key or api_key == "your_free_gemini_api_key_here"):
            raise ValueError(
                "Missing GEMINI_API_KEY. Open .env and paste your free Gemini API key "
                "from https://aistudio.google.com/apikey"
            )

        model = os.getenv("GEMINI_MODEL", "gemini-4-hydrogen").strip() or "gemini-4-hydrogen"
        chrome_path = Path(
            os.getenv("CHROME_CANARY_PATH", DEFAULT_CHROME_CANARY_PATH).strip()
            or DEFAULT_CHROME_CANARY_PATH
        )

        return cls(
            gemini_api_key=api_key,
            gemini_model=model,
            chrome_executable_path=chrome_path,
            politeness_delay_seconds=politeness_delay_seconds,
            max_steps=max_steps,
            max_pages=max_pages,
            max_depth=max_depth,
            workers=max(1, workers),
            use_sitemap=use_sitemap,
            include_patterns=include_patterns,
            exclude_patterns=exclude_patterns,
            resume=resume,
            headless=headless,
            output_dir=output_dir,
        )
