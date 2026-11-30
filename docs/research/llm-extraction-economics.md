# LLM extraction economics

> Living note · last reviewed 2026-11-30

## Why this matters to us

v0 asked an LLM to extract data from every page, at every scroll step ([assessment §3.3](../assessment/2026-11-30-v0-prototype-assessment.md#33-an-inverted-cost-model)). That gives an excellent demo and a cost that grows linearly with pages. Several lines of research ask a better question: **can the LLM write the extractor once, so that ordinary code does the per-page work?** The answer shapes the "teaching" role of the LLM in [design §5.3](../design/2026-11-30-v1-platform-design.md#53-how-the-llm-complements-and-each-fallback).

## Key ideas

- **Direct vs indirect extraction.**
  - *Direct:* send each page to the LLM, get the values back. Cost and latency are paid on every page, forever.
  - *Indirect:* show the LLM a few pages and have it produce an extractor (XPath or CSS selectors, or a small function), then run that extractor everywhere. Cost is paid once per template, plus re-generation when the site changes.
- **Break-even.** Indirect extraction wins as soon as a template covers more than a handful of pages. The AutoScraper paper reports 8.27 seconds per page for direct extraction against 0.30 seconds for a generated scraper in one domain *(figures from a secondary summary of the paper; unverified against the paper itself)*.
- **Where indirect extraction struggles:**
  - Pages without a consistent template.
  - Pages where one page holds many records (catalogs): a 2026 paper (arXiv 2603.29161) notes that XPath generation is geared to individual data points.
  - Cases where the generator itself depends on a closed model, a limitation Co-Scraper (2026) raises about AutoScraper.
- **Validation is the safety net.** A generated extractor must be checked before use, by comparing its output with directly extracted (and span-verified) values on held-out pages. It must be re-checked when the template changes: drift.
- **Aggregation over choice.** Evaporate generates *many* candidate functions and lets weak supervision decide which to trust, instead of betting on one generated function (see the deterministic QA and weak supervision note).

## Key works

| Work | Year | Contribution | How we use it |
|---|---|---|---|
| Evaporate (Arora et al.) | 2023 | LLM-generated extraction functions + weak supervision; large reduction in LLM tokens processed *(the reported "110×" figure is unverified)* | the teaching loop; aggregation of candidate extractors |
| AutoScraper (paper) | 2024 | progressive, LLM-driven generation of reusable scrapers from seed pages | recipe generation (Phase 3) |
| Indirect-extraction study (arXiv 2506.21585) | 2025 | 3,000 food-product pages: LLM-generated functions are scalable and cost-effective on template-based pages | evidence for the approach |
| arXiv 2603.29161 | 2026 | limits of XPath generation for multi-record pages | why record segmentation stays a separate extractor |
| Co-Scraper | 2026 | query-aware DOM pruning and reusable scraper synthesis with lighter models | ideas for recipe generation without closed models |
| PACE | 2026 | publisher-adaptive extraction specifications learned by an agent | supports site recipes as the unit of reuse |

## Verified facts vs vendor claims

- **Vendor source:** Kadoa's 2026 blog post describes "generate the scraper, don't run the LLM per page" as the practical default. It is vendor marketing and is cited only as an industry view.
- **Not yet checked against the papers:** the AutoScraper timing and the Evaporate token-reduction figure. Both are marked *(unverified)* until we do.

## Implications for us

- **Site recipes are the unit of reuse** (design §5.2; ADR 0013). LLM-generated recipes, like recipes induced from examples or written by hand, are always validated by deterministic re-execution on held-out pages before use.
- **LLM gap-filling is per page; teaching is per template.** The cost ledger tracks both, so "LLM calls per page should fall as recipes accumulate" (Phase 3 exit criterion) is measurable.
- **Multi-record pages** use record segmentation (classic web IE), not per-field generated selectors.

## Open questions

- On our corpus, after how many pages of a template does a generated recipe pay for itself?
- Can a local model (GLiNER2, or a small local LLM) generate usable recipes, removing the API dependency from teaching too?

## Sources

- Arora, S. et al. "Language Models Enable Simple Systems for Generating Structured Views of Heterogeneous Data Lakes." *PVLDB* 17(2), 2023: https://github.com/HazyResearch/evaporate (accessed 2026-11-30)
- AutoScraper: A Progressive Understanding Web Agent for Web Scraper Generation: https://arxiv.org/html/2404.12753v2 (accessed 2026-11-30)
- Evaluation of LLM-based Strategies for the Extraction of Food Product Information from Online Shops: https://arxiv.org/html/2506.21585v1 (accessed 2026-11-30)
- arXiv 2603.29161 (2026): https://arxiv.org/pdf/2603.29161 (accessed 2026-11-30)
- Co-Scraper: query-aware DOM Pruning and Reusable Scraper Synthesis for Lightweight Web Data Extraction: https://arxiv.org/pdf/2606.14821 (accessed 2026-11-30)
- PACE: Publisher-Adaptive Content Extraction via Agentic Automation: https://arxiv.org/pdf/2608.27466 (accessed 2026-11-30)
- Kadoa, "How AI is changing web scraping" (vendor blog, 2026): https://kadoa.com/blog/how-ai-is-changing-web-scraping-2026 (accessed 2026-11-30)
