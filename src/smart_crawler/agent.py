"""Gemini LLM decision and grounded data-extraction layer."""

import json
from pathlib import Path
from typing import Literal

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from smart_crawler.browser import PageSnapshot
from smart_crawler.config import SmartCrawlerConfig
from smart_crawler.retry import with_retry

SYSTEM_PROMPT = """You are an accurate, conservative web crawling assistant.
Your job is to inspect a live webpage snapshot and:
1. Extract ONLY the specific data requested by the user's goal.
2. Decide the single best next browser action (scroll_down, click_element, goto_url, or done).

STRICT ANTI-HALLUCINATION RULES:
- Ground every extracted field strictly in the provided PageSnapshot (visible_text, interactive_elements, images).
- NEVER guess, infer, or invent numbers, dates, names, or URLs that are not explicitly shown in the snapshot.
- If a requested field is missing on the current page, set it to null or omit it.
- For every extracted item, include an `evidence_quote` copied verbatim from `visible_text` (or the image `alt` text) so the user can verify it.
- For images, prefer `high_res_candidate` over `src` when available, and ignore tiny UI icons (width < 100 or height < 100).
- Only choose `click_element` with an `element_id` that exists in `interactive_elements`.
- Only choose `goto_url` with a URL that exists in `interactive_elements` or `images`.
- Choose `done` as soon as the user's goal is satisfied, or if no relevant links/scrolls remain. Do not browse aimlessly.
"""


class ExtractedItem(BaseModel):
    """One structured piece of data grounded in the current page."""

    title: str = Field(description="Short label or name of the extracted item.")
    summary: str = Field(description="Concise factual summary from the page.")
    fields_json: str = Field(
        default="{}",
        description="JSON object string of key-value pairs relevant to the user's goal (e.g. '{\"price\": \"$19\"}').",
    )
    image_urls: list[str] = Field(
        default_factory=list,
        description="Relevant high-resolution image URLs found in the snapshot's images list.",
    )
    source_url: str = Field(description="Exact URL of the page where this item was observed.")
    evidence_quote: str = Field(
        description="Short verbatim snippet from visible_text proving this item exists on the page."
    )


class AgentDecision(BaseModel):
    """Structured decision returned by Gemini after inspecting a PageSnapshot."""

    reasoning: str = Field(description="Brief explanation of what was found and why the next action was chosen.")
    extracted_items: list[ExtractedItem] = Field(
        default_factory=list,
        description="New relevant items extracted from the current snapshot.",
    )
    next_action: Literal["scroll_down", "click_element", "goto_url", "done"] = Field(
        description="Next browser action to take."
    )
    target_element_id: int | None = Field(
        default=None,
        description="Required when next_action is 'click_element'. Must match an element_id in interactive_elements.",
    )
    target_url: str | None = Field(
        default=None,
        description="Required when next_action is 'goto_url'. Must come from interactive_elements or images.",
    )


def format_snapshot_prompt(
    goal: str,
    snapshot: PageSnapshot,
    step: int,
    max_steps: int,
    visited_urls: set[str],
) -> str:
    """Serialize a PageSnapshot into a compact, readable prompt for Gemini."""
    elements_preview = [
        {"id": el.element_id, "tag": el.tag, "text": el.text, "href": el.href}
        for el in snapshot.interactive_elements
    ]
    images_preview = [
        {
            "alt": img.alt,
            "src": img.src,
            "high_res_candidate": img.high_res_candidate,
            "size": f"{img.width}x{img.height}",
        }
        for img in snapshot.images
    ]

    payload = {
        "user_goal": goal,
        "progress": f"Step {step} of {max_steps}",
        "already_visited_urls": sorted(visited_urls),
        "current_page": {
            "url": snapshot.url,
            "title": snapshot.title,
            "can_scroll_more": snapshot.can_scroll_more,
            "visible_text": snapshot.visible_text,
            "interactive_elements": elements_preview,
            "images": images_preview,
        },
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)


class GeminiCrawlAgent:
    """Uses Google Gemini to decide browser actions and extract grounded data."""

    def __init__(self, config: SmartCrawlerConfig) -> None:
        self.config = config
        self.client = genai.Client(api_key=config.gemini_api_key)

    def decide(
        self,
        goal: str,
        snapshot: PageSnapshot,
        step: int,
        visited_urls: set[str],
    ) -> AgentDecision:
        """Ask Gemini what to extract from the current snapshot and what to do next."""
        user_prompt = format_snapshot_prompt(
            goal=goal,
            snapshot=snapshot,
            step=step,
            max_steps=self.config.max_steps,
            visited_urls=visited_urls,
        )

        response = with_retry(
            lambda: self.client.models.generate_content(
                model=self.config.gemini_model,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    temperature=0.0,  # Deterministic, factual extraction
                    response_mime_type="application/json",
                    response_schema=AgentDecision,
                ),
            ),
            max_attempts=3,
            base_delay_seconds=1.5,
        )
        return AgentDecision.model_validate_json(response.text)

    def extract_from_pdf(self, goal: str, pdf_path: Path, source_url: str) -> AgentDecision:
        """Read a PDF document natively with Gemini and extract grounded structured data."""
        prompt = json.dumps(
            {
                "user_goal": goal,
                "source_url": source_url,
                "instructions": (
                    "Read the attached PDF document. Extract ONLY facts, quotes, and tables "
                    "explicitly present in the PDF. Set source_url to the provided source_url "
                    "and include a verbatim evidence_quote from the PDF for each item. "
                    "Set next_action to 'done'."
                ),
            },
            indent=2,
        )
        pdf_part = types.Part.from_bytes(
            data=pdf_path.read_bytes(),
            mime_type="application/pdf",
        )
        response = with_retry(
            lambda: self.client.models.generate_content(
                model=self.config.gemini_model,
                contents=[pdf_part, prompt],
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    temperature=0.0,
                    response_mime_type="application/json",
                    response_schema=AgentDecision,
                ),
            ),
            max_attempts=3,
            base_delay_seconds=1.5,
        )
        return AgentDecision.model_validate_json(response.text)
