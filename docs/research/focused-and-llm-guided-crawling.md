# Focused and LLM-guided crawling

> Living note · last reviewed 2026-11-30

## Why this matters to us

A general crawler fetches everything in scope. A research job or a topical knowledge base should fetch *the pages most likely to matter first*, and stop when it has enough. Getting this right is where most of the "intelligence" in crawling pays off, because every page not fetched is time, money and politeness budget saved. This note covers the prioritization and stopping decisions in [design §5](../design/2026-11-30-v1-platform-design.md#5-target-architecture) (frontier priority) and Phase 4.

## Key ideas

- **Focused crawling.** Score each unfetched link by how likely its target is to be relevant, and fetch in score order (best-first). The classic signals for a link's score:
  - its anchor text
  - the text around it
  - the URL's tokens
  - the relevance of the page it was found on
- **Cheap scores first.** Lexical similarity (BM25 or TF-IDF) between a link's context and the goal is cheap and surprisingly effective. Embeddings improve recall when vocabularies differ. An LLM judgment is the most expensive score, so it belongs on the *uncertain* candidates, in batches, not on every link.
- **Index pages vs content pages.** Some pages are worth fetching for their links (category pages, tables of contents) rather than their text. Classifying pages this way lets a crawler expand from good hubs. A 2025 paper does it with an LLM; our deterministic page-type classifier does a rule-based version.
- **Knowing when to stop.** A focused crawl needs a stopping rule, and two kinds exist:
  - *budget-based:* pages, time, money;
  - *information-based:* stop when new pages stop adding coverage. Crawl4AI's adaptive crawling (v0.7.0+) stops when it estimates it has gathered enough to answer the query, reporting a confidence.

  For us, coverage can be measured concretely: schema fields filled, or claims corroborated.
- **Quality-aware prioritization at scale.** Crawl4LLM (2025) and Neural Prioritisation (2025) score pages by estimated usefulness (for LLM pretraining, or general quality) instead of link-graph popularity. That is query-agnostic, but it shows how learned quality scores reshape crawl order.
- **Scope and freshness as retrieval constraints.** OwlerLite (2026) lets users define reusable scopes (sets of sources) and keeps them fresh by detecting semantically meaningful page changes and re-ingesting only the affected chunks. It shows how focused crawling, freshness and retrieval meet in an LLM-assistant setting.

## Key works

| Work | Year | Contribution | How we use it |
|---|---|---|---|
| Chakrabarti, van den Berg, Dom, *Focused crawling* | 1999 | topic-specific crawling with a relevance classifier and hub/authority distillation | best-first frontier priority |
| Menczer, Pant, Srinivasan, *Topical web crawlers* | 2004 | evaluation of adaptive topical crawling strategies | evaluation design for focused crawling |
| Craw4LLM | 2025 | prioritizing pages by an LLM-pretraining influence score instead of in-degree; run on the ClueWeb22 graph | quality-aware priority ideas |
| Neural Prioritisation for Web Crawling (ICTIR) | 2025 | LLM-based quality estimation for query-agnostic crawl ordering | same |
| Web Page Classification using LLMs for Crawling Support | 2025 | index vs content page classification to seed crawls from index pages | page-type classifier; LLM-labeled training data |
| Crawl4AI adaptive crawling | 2025– | information-sufficiency stopping with confidence | the sufficiency-stopping idea for Phase 4 |
| OwlerLite | 2026 | scope- and freshness-aware retrieval with semantic change detection | `watch` and scoped knowledge bases |
| Data Scout; Host-Aware Web Crawling; PatchScout | 2026 | targeted and thematic collection for pretraining corpora | *(titles seen only; unverified)* to review |

## Implications for us

- **Frontier priority** starts as BM25 relevance between a link's context and the job goal, combined with depth and source signals. Embeddings arrive with the optional local tier (design §5.1).
- **LLM link triage** is a `gap_fill`-style optional step for uncertain links, batched, with heuristic scores as the fallback (design §5.3).
- **Sufficiency stopping** is defined per operation in Phase 4: fields filled for `extract`, corroborated claims for `research`.
- **Learned page-type classifiers** start as rules and can later be distilled from LLM labels (Phase 5).

## Open questions

- How much does BM25-on-anchor-context priority improve time-to-answer over breadth-first on our research questions?
- What sufficiency threshold avoids both stopping too early and fetching dozens of redundant pages?

## Sources

- Chakrabarti, S., van den Berg, M. & Dom, B. "Focused crawling: a new approach to topic-specific Web resource discovery." *Computer Networks* 31(11–16), 1999 (*WWW8*). (accessed 2026-11-30)
- Menczer, F., Pant, G. & Srinivasan, P. "Topical web crawlers: Evaluating adaptive algorithms." *ACM TOIT* 4(4), 2004. (accessed 2026-11-30)
- Craw4LLM: Efficient Web Crawling for LLM Pretraining: https://arxiv.org/abs/2502.13347 (accessed 2026-11-30)
- Neural Prioritisation for Web Crawling: https://arxiv.org/html/2506.16146 (accessed 2026-11-30)
- Web Page Classification using LLMs for Crawling Support: https://arxiv.org/pdf/2505.06972 (accessed 2026-11-30)
- Crawl4AI v0.7.0 release notes (adaptive crawling): https://docs.crawl4ai.com/blog/releases/0.7.0/ (accessed 2026-11-30)
- Crawl4AI repository: https://github.com/unclecode/crawl4ai (accessed 2026-11-30)
- OwlerLite: Scope- and Freshness-Aware Web Retrieval for LLM Assistants: https://arxiv.org/abs/2601.17824v1 (accessed 2026-11-30)
- Data Scout: https://arxiv.org/pdf/2609.05766; Host-Aware Web Crawling for LLM Pretraining Data: https://arxiv.org/pdf/2610.13321; PatchScout: https://arxiv.org/pdf/2611.00169 (accessed 2026-11-30; contents not yet reviewed)
