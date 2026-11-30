"""Unit tests for Smart Crawler config, prompt formatting, schema, and storage."""

import json
import sqlite3
from pathlib import Path

import pytest

from smart_crawler.agent import AgentDecision, format_snapshot_prompt
from smart_crawler.browser import InteractiveElement, PageImage, PageSnapshot
from smart_crawler.config import SmartCrawlerConfig
from smart_crawler.crawler import _save_results


def test_config_requires_real_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "your_free_gemini_api_key_here")
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        SmartCrawlerConfig.from_env(require_api_key=True)


def test_config_loads_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-123")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-4-hydrogen")
    cfg = SmartCrawlerConfig.from_env(headless=True, max_steps=4)
    assert cfg.gemini_api_key == "test-key-123"
    assert cfg.gemini_model == "gemini-4-hydrogen"
    assert cfg.headless is True
    assert cfg.max_steps == 4


def test_format_snapshot_prompt_and_decision_schema() -> None:
    snapshot = PageSnapshot(
        url="https://example.com/books",
        title="Books",
        scroll_y=0,
        scroll_height=1800,
        viewport_height=900,
        visible_text="Book A - $12.99",
        interactive_elements=[
            InteractiveElement(element_id=0, tag="a", text="Next", href="https://example.com/books?p=2")
        ],
        images=[
            PageImage(
                alt="Book A cover",
                src="https://example.com/thumb.jpg",
                high_res_candidate="https://example.com/full.jpg",
                width=400,
                height=600,
            )
        ],
    )
    prompt_str = format_snapshot_prompt(
        goal="Extract book titles and prices",
        snapshot=snapshot,
        step=1,
        max_steps=5,
        visited_urls={"https://example.com/books"},
    )
    parsed = json.loads(prompt_str)
    assert parsed["user_goal"] == "Extract book titles and prices"
    assert parsed["current_page"]["can_scroll_more"] is True
    assert parsed["current_page"]["images"][0]["high_res_candidate"] == "https://example.com/full.jpg"

    decision = AgentDecision.model_validate_json(
        json.dumps(
            {
                "reasoning": "Found Book A on page 1; clicking Next for page 2.",
                "extracted_items": [
                    {
                        "title": "Book A",
                        "summary": "Listed at $12.99",
                        "fields_json": '{"price": "$12.99"}',
                        "image_urls": ["https://example.com/full.jpg"],
                        "source_url": "https://example.com/books",
                        "evidence_quote": "Book A - $12.99",
                    }
                ],
                "next_action": "click_element",
                "target_element_id": 0,
                "target_url": None,
            }
        )
    )
    assert decision.next_action == "click_element"
    assert decision.target_element_id == 0
    assert decision.extracted_items[0].title == "Book A"


def test_save_results_writes_json_and_sqlite(tmp_path: Path) -> None:
    items = [
        {
            "title": "Book A",
            "summary": "Listed at $12.99",
            "fields": {"price": "$12.99"},
            "image_urls": ["https://example.com/full.jpg"],
            "local_image_paths": [],
            "source_url": "https://example.com/books",
            "evidence_quote": "Book A - $12.99",
        }
    ]
    json_path, db_path = _save_results("https://example.com/books", "Get books", items, tmp_path)

    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["total_items"] == 1
    assert data["items"][0]["fields"]["price"] == "$12.99"

    with sqlite3.connect(db_path) as conn:
        row = conn.execute("SELECT title, evidence_quote FROM extracted_items").fetchone()
    assert row == ("Book A", "Book A - $12.99")
