"""Search-first URL discovery using Gemini's built-in Google Search grounding."""

import re
from urllib.parse import urlparse

import requests
from google import genai
from google.genai import types

from smart_crawler.config import SmartCrawlerConfig
from smart_crawler.retry import with_retry

_URL_RE = re.compile(r"https?://[^\s\)\]>\"']+")


def resolve_final_url(url: str) -> str:
    """Follow redirects (such as grounding redirect URLs) to get the clean target URL."""
    try:
        resp = requests.head(
            url,
            allow_redirects=True,
            timeout=10,
            headers={"User-Agent": "SmartCrawlerLearningBot/0.1 (educational)"},
        )
        if resp.url and urlparse(resp.url).scheme in {"http", "https"}:
            return resp.url
    except Exception:
        pass
    return url


def extract_grounding_urls(response: types.GenerateContentResponse, max_urls: int = 5) -> list[str]:
    """Extract unique HTTP(S) URLs from Gemini grounding metadata or response text."""
    urls: list[str] = []
    seen: set[str] = set()

    candidates = getattr(response, "candidates", None) or []
    for candidate in candidates:
        metadata = getattr(candidate, "grounding_metadata", None)
        chunks = getattr(metadata, "grounding_chunks", None) or []
        for chunk in chunks:
            web = getattr(chunk, "web", None)
            uri = getattr(web, "uri", None) if web else None
            if uri and uri.startswith("http") and uri not in seen:
                seen.add(uri)
                urls.append(uri)
                if len(urls) >= max_urls:
                    return urls

    # Fallback: scan text for explicit URLs if grounding_chunks was empty
    text = getattr(response, "text", None) or ""
    for match in _URL_RE.findall(text):
        cleaned = match.rstrip(".,;:")
        if cleaned not in seen:
            seen.add(cleaned)
            urls.append(cleaned)
            if len(urls) >= max_urls:
                break

    return urls


def discover_urls_from_goal(
    goal: str,
    config: SmartCrawlerConfig,
    max_urls: int = 5,
) -> list[str]:
    """Use Gemini + Google Search grounding to find starting URLs for a plain-English goal."""
    client = genai.Client(api_key=config.gemini_api_key)
    prompt = (
        f"Find the {max_urls} most authoritative, directly relevant web pages to answer or "
        f"collect data for this goal:\n{goal}\n\n"
        "Use Google Search and return a brief summary with the best source URLs."
    )

    def _call() -> types.GenerateContentResponse:
        return client.models.generate_content(
            model=config.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                tools=[types.Tool(google_search=types.GoogleSearch())],
                temperature=0.0,
            ),
        )

    response = with_retry(_call, max_attempts=3, base_delay_seconds=1.5)
    raw_urls = extract_grounding_urls(response, max_urls=max_urls)
    resolved: list[str] = []
    for u in raw_urls:
        final_u = resolve_final_url(u)
        if final_u not in resolved:
            resolved.append(final_u)
    return resolved[:max_urls]
