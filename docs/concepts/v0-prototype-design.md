# Core Concepts Behind Smart Crawler

> **Historical (v0 prototype).** Describes the design preserved at tag `v0-prototype`. Superseded by [the v1 design](../design/2026-11-30-v1-platform-design.md); see the [assessment](../assessment/2026-11-30-v0-prototype-assessment.md) for why.

This guide explains how a modern, browser-driven, LLM-guided crawler works and why each safeguard exists.

---

## 1. Why a Real Browser (Playwright + Chrome Canary)?

Simple HTTP clients (`requests`) only download the initial HTML file. Many modern websites start nearly empty and load their text, cards, and images dynamically with **JavaScript** or when you **scroll**.

By driving **Chrome Canary** via Playwright (`browser.py`), our crawler:
- Executes JavaScript just like a human visitor.
- Scrolls down smoothly to trigger lazy-loaded content.
- Clicks buttons or `"Next"` links by exact element ID (`data-smart-crawler-id`).
- Inspects `srcset` and wrapping `<a href>` links to find **high-resolution images** instead of tiny thumbnails.

---

## 2. How the LLM Decision Layer Works (`agent.py`)

Instead of hardcoding CSS selectors for every website, `browser.py` captures a compact `PageSnapshot` of the live page:
- `visible_text` (what a human can read)
- `interactive_elements` (numbered clickable links/buttons: `[0]`, `[1]`, ...)
- `images` (URLs, `high_res_candidate`, and pixel dimensions)
- `can_scroll_more` (whether there is more content below the fold)

**Gemini 4 Hydrogen (`gemini-4-hydrogen`)** receives that snapshot along with your `goal` prompt and returns a strict JSON `AgentDecision`:
- `extracted_items`: Any relevant data visible right now.
- `next_action`: `scroll_down`, `click_element`, `goto_url`, or `done`.

---

## 3. Preventing Hallucination

LLMs can guess or fill in missing details if not constrained. We prevent this in four ways:
1. **`temperature=0.0`** for deterministic, factual output.
2. **Structured Output Schema (`AgentDecision`):** Forces Gemini to return valid, typed JSON rather than free-form prose.
3. **Verbatim `evidence_quote` + `source_url`:** Every extracted item must include an exact snippet copied from `visible_text`, making every fact auditable.
4. **Grounded IDs:** Gemini can only click an `element_id` that exists in `interactive_elements`, never an invented selector.

---

## 4. Gentle & Responsible Crawling

- **`robots.txt` check:** `BrowserController.is_allowed_by_robots()` checks `robots.txt` before navigating to a URL.
- **Politeness delay (`--delay 2.0`):** Waits between page loads and actions so we never overwhelm a website.
- **Step cap (`--max-steps`):** Guarantees the crawler always stops within a predictable budget.
- **Visited URL tracking:** Passes `already_visited_urls` to the LLM so it doesn't loop over the same pages.
