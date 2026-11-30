"""Unit tests for exponential backoff retries and search grounding URL extraction."""

from types import SimpleNamespace

import pytest

from smart_crawler.discovery import extract_grounding_urls
from smart_crawler.retry import with_retry


def test_with_retry_recovers_after_transient_error() -> None:
    attempts = {"count": 0}

    def flaky() -> str:
        attempts["count"] += 1
        if attempts["count"] < 3:
            raise TimeoutError("transient timeout")
        return "ok"

    result = with_retry(flaky, max_attempts=3, base_delay_seconds=0.01)
    assert result == "ok"
    assert attempts["count"] == 3


def test_with_retry_raises_after_max_attempts() -> None:
    def always_fails() -> None:
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        with_retry(always_fails, max_attempts=2, base_delay_seconds=0.01)


def test_extract_grounding_urls_from_chunks_and_fallback() -> None:
    fake_response = SimpleNamespace(
        candidates=[
            SimpleNamespace(
                grounding_metadata=SimpleNamespace(
                    grounding_chunks=[
                        SimpleNamespace(web=SimpleNamespace(uri="https://science.nasa.gov/jupiter/")),
                        SimpleNamespace(web=SimpleNamespace(uri="https://science.nasa.gov/jupiter/")),
                        SimpleNamespace(web=SimpleNamespace(uri="https://en.wikipedia.org/wiki/Jupiter")),
                    ]
                )
            )
        ],
        text="",
    )
    urls = extract_grounding_urls(fake_response, max_urls=5)
    assert urls == [
        "https://science.nasa.gov/jupiter/",
        "https://en.wikipedia.org/wiki/Jupiter",
    ]

    fallback_response = SimpleNamespace(
        candidates=[],
        text="Check https://example.com/paper.pdf and https://example.org/docs.",
    )
    assert extract_grounding_urls(fallback_response, max_urls=5) == [
        "https://example.com/paper.pdf",
        "https://example.org/docs",
    ]
