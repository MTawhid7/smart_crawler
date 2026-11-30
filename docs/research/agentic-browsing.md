# Agentic browsing

> Living note · last reviewed 2026-11-30

## Why this matters to us

v0 was, in effect, a browsing agent: an LLM looked at each page and chose to scroll, click or navigate. That is the right tool for pages that need *interaction*:
- search forms and filters
- "load more" buttons and tabs
- multi-step flows

It is the wrong default for reading pages ([assessment §3.3](../assessment/2026-11-30-v0-prototype-assessment.md#33-an-inverted-cost-model)). This note summarizes what web-agent research has learned, for the Phase 5 interactive tier of the [design](../design/2026-11-30-v1-platform-design.md#6-development-strategy).

## Key ideas

- **Observation format matters most.** Agents see the page as one of three things:
  - *raw HTML:* huge and noisy;
  - *a screenshot:* needs a vision model, and acting on it needs grounding;
  - *a distilled view:* the accessibility tree, or a numbered list of interactive elements.

  Distilled views are cheap and stable. Playwright MCP exposes the accessibility tree for this reason. v0's numbered-element snapshot was a simple version of the same idea.
- **Grounding actions is a known failure point.** SeeAct showed that a strong multimodal model can often *describe* the right action but fails to map it to the right element. Element IDs from a deterministic index avoid this class of error.
- **Benchmarks show how far agents still are from reliable:**
  - WebArena: realistic self-hosted sites.
  - Mind2Web: generalization across real websites.
  - WebVoyager: end-to-end on live sites.
  - BrowseComp: hard-to-find facts.
  - WebWalker: traversing a site's structure to answer questions.

  Success rates on realistic tasks are still well below human performance, so agentic steps must be checked and bounded.
- **Cache what worked.** Frameworks such as Stagehand separate *act*, *extract* and *observe* and can cache resolved actions, so a repeated workflow doesn't call the model each time. This is the same "LLM teaches, code runs" pattern as site recipes.
- **Constrain the action space.** A finite set of actions on indexed elements, scope checks on every navigation, and step and budget limits turn an open-ended agent into a bounded tool.

## Key works

| Work | Year | Contribution | How we use it |
|---|---|---|---|
| WebArena (Zhou et al.) | 2023 | realistic, reproducible environment for web agents | evaluation ideas for the interactive tier |
| Mind2Web (Deng et al.) | 2023 | generalist agent dataset over real websites | background |
| SeeAct (Zheng et al.) | 2024 | multimodal web agent; the action-grounding gap | prefer indexed elements over free-form targets |
| WebVoyager (He et al.) | 2024 | end-to-end multimodal agent on live sites | background |
| BrowseComp (Wei et al.) | 2025 | benchmark for browsing agents on hard-to-find facts | a stress test for `research` |
| WebWalker | 2025 | benchmark of LLM web traversal | evaluating navigation |
| browser-use, Stagehand, Playwright MCP | 2024– | agent frameworks: DOM/accessibility-tree observation, action caching | design references for Phase 5 |

## Implications for us

- **The agent is tier 3, used only for interaction a deterministic handler can't do** (ADR 0006). Pagination, load-more, accordions, consent banners and OpenSearch site search are deterministic first (design §5.2).
- **Observations are distilled:** an accessibility tree or indexed elements, salvaged from v0's `snapshot()`.
- **Actions are constrained:** indexed elements only, scope and policy checks on every navigation, step and budget caps.
- **Successful action sequences are cached** as recipe steps, so a site needs the model once, not every time.
- **Security boundaries apply in full** (see the LLM agent security note; ADR 0007).

## Open questions

- Which interaction patterns in our corpus can't be handled deterministically, and how common are they?
- Does a cached action script survive site changes better as element selectors or as accessibility-tree paths?

## Sources

- Zhou, S. et al. "WebArena: A Realistic Web Environment for Building Autonomous Agents": https://arxiv.org/abs/2307.13854 (accessed 2026-11-30)
- Deng, X. et al. "Mind2Web: Towards a Generalist Agent for the Web": https://arxiv.org/abs/2306.06070 (accessed 2026-11-30)
- Zheng, B. et al. "GPT-4V(ision) is a Generalist Web Agent, if Grounded" (SeeAct): https://arxiv.org/abs/2401.01614 (accessed 2026-11-30)
- He, H. et al. "WebVoyager: Building an End-to-End Web Agent with Large Multimodal Models": https://arxiv.org/abs/2401.13919 (accessed 2026-11-30)
- Wei, J. et al. "BrowseComp: A Simple Yet Challenging Benchmark for Browsing Agents": https://arxiv.org/abs/2504.12516 (accessed 2026-11-30)
- "WebWalker: Benchmarking LLMs in Web Traversal": https://arxiv.org/abs/2501.07572 (accessed 2026-11-30)
- browser-use: https://github.com/browser-use/browser-use; Stagehand: https://github.com/browserbase/stagehand; Playwright MCP: https://github.com/microsoft/playwright-mcp (accessed 2026-11-30)
