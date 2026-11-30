# Content extraction

> Living note · last reviewed 2026-11-30

## Why this matters to us

A web page is mostly not its content. Navigation, footers, cookie banners, related-article lists and ads often outweigh the article itself. Separating the *main content* from this *boilerplate* is the first step of every operation:
- what gets chunked for a knowledge base;
- what research answers are drawn from;
- what extraction looks at.

v0 used a home-grown converter that truncated pages and lost structure ([assessment §3.4](../assessment/2026-11-30-v0-prototype-assessment.md#34-content-the-llm-never-sees)).

## Key ideas

- **Boilerplate looks different from content.** Content tends to be long runs of text with few links; navigation is short text dense with links. Early algorithms classified text blocks with a handful of *shallow features*:
  - text length
  - link density
  - the features of neighboring blocks
- **Tag-ratio methods.** CETR computes, line by line, the ratio of text characters to HTML tags and clusters lines with high ratios as content. It is cheap, needs no training, and works across languages.
- **Heuristic cascades.** Readability (Mozilla's reader view) and trafilatura combine scoring heuristics with fallbacks, and trafilatura adds metadata extraction:
  - title, author, date, site name
  - comments
  - output formats such as Markdown and XML
- **Page type changes everything.** An extractor tuned for news articles does badly on documentation, forums, product pages or listings. The 2026 WCXB benchmark exists because earlier benchmarks were mostly news. It evaluates 2,008 pages across seven page types.
- **Model-based extractors.** Small language models trained for HTML-to-Markdown conversion (ReaderLM-v2) and DOM-aware extractors (MinerU-HTML) can beat heuristics on hard pages. They cost far more per page, and the reported margins come partly from the models' own authors.
- **Learned per-site specifications.** PACE (2026) uses an LLM to learn extraction settings per publisher from sample pages. It then applies those settings at scale, approaching hand-written parsers. This is the same "LLM teaches, rules run" pattern our design adopts.

## Key works

| Work | Year | Contribution | How we use it |
|---|---|---|---|
| Boilerpipe (Kohlschütter, Fankhauser, Nejdl) | 2010 | block classification with shallow text features | background; feature ideas for page-type classification |
| CETR (Weninger, Hsu, Han) | 2010 | content extraction via text-to-tag ratios | a cheap signal for our sufficiency check |
| jusText (Pomikálek) | 2011 | paragraph classification with stop-word density; boilerplate and duplicate removal for corpora | background |
| Readability (Mozilla) | — | the reader-view heuristics | a comparison baseline |
| trafilatura (Barbaresi) | 2021 | heuristic cascade with metadata extraction; strong across languages | **default main-content extractor** (Apache-2.0 since v1.8.0) |
| WCXB benchmark | 2026 | per-page-type evaluation across 7 page types | evaluate our extraction by page type |
| MinerU-HTML / MainWebBench (AICC) | 2025 | a model-based extractor and benchmark | a comparison point; cost to be measured |
| ReaderLM-v2 | 2025 | a 1.5B model for HTML→Markdown/JSON | an optional local-tier experiment |
| PACE (Liu & Srikanth) | 2026 | agentic, publisher-adaptive extraction specifications | supports our site-recipe design |

## Verified facts vs vendor claims

- **Figures reported by the creators of the competing systems:**
  - A post by the WCXB author reports F1 of about 0.79 for trafilatura, 0.74 for ReaderLM-v2 (much slower) and 0.83 for MinerU-HTML on WCXB.
  - The AICC paper, from the MinerU-HTML team, reports ROUGE-N F1 of 0.818 for MinerU-HTML against 0.636 for trafilatura on its own MainWebBench.

  Both are self-reported by authors with a stake in the result. We found no independent head-to-head on one shared dataset.
- **Verified on PyPI and in the trafilatura docs:** trafilatura moved from GPLv3+ to Apache-2.0 at version 1.8.0.

## Implications for us

- **trafilatura is the default** main-content extractor, with `extruct` for structured data and `htmldate` for dates (design §5).
- **Per-type scoring.** The eval harness scores extraction separately per page type, so a regression on forums is not hidden by gains on news (design §6).
- **Alternatives earn their place on measurements.** ReaderLM-v2 and MinerU-HTML are candidates for the optional local-model tier, adopted only if they beat trafilatura on our corpus by more than their cost.
- **Page-type classification is worth doing**, because it selects extraction strategy (design §5.2).

## Open questions

- How much does trafilatura's quality vary across our page types, and where is it weakest?
- Is a learned per-site specification (PACE-style) better treated as a kind of site recipe, or as a separate mechanism?

## Sources

- Kohlschütter, C., Fankhauser, P. & Nejdl, W. "Boilerplate Detection using Shallow Text Features." *WSDM* 2010. Code: https://github.com/kohlschutter/boilerpipe (accessed 2026-11-30)
- Weninger, T., Hsu, W. H. & Han, J. "CETR: Content Extraction via Tag Ratios." *WWW* 2010. (accessed 2026-11-30)
- Pomikálek, J. *Removing Boilerplate and Duplicate Content from Web Corpora.* PhD thesis, Masaryk University, 2011. Code: https://github.com/miso-belica/jusText (accessed 2026-11-30)
- Mozilla Readability: https://github.com/mozilla/readability (accessed 2026-11-30)
- Barbaresi, A. "Trafilatura: A Web Scraping Library and Command-Line Tool for Text Discovery and Extraction." *ACL* 2021 demos: https://aclanthology.org/2021.acl-demo.15/ (accessed 2026-11-30)
- trafilatura on PyPI (license history): https://pypi.org/project/trafilatura/ (accessed 2026-11-30)
- trafilatura evaluation page: https://trafilatura.readthedocs.io/en/latest/evaluation.html (accessed 2026-11-30)
- WCXB benchmark (preprint): https://arxiv.org/html/2605.21097v1 (accessed 2026-11-30)
- WCXB author's comparison post: https://dev.to/murroughfoley/rs-trafilatura-page-type-aware-web-content-extraction-in-rust-2ppf (accessed 2026-11-30)
- AICC / MainWebBench: https://arxiv.org/html/2511.16397v1 (accessed 2026-11-30)
- WebMainBench: https://github.com/opendatalab/WebMainBench (accessed 2026-11-30)
- PACE: Publisher-Adaptive Content Extraction via Agentic Automation: https://arxiv.org/pdf/2608.27466 (accessed 2026-11-30)
- Bevendorff, J. et al. "An Empirical Comparison of Web Content Extraction Algorithms." *SIGIR* 2023. (accessed 2026-11-30)
