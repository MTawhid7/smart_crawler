# Source credibility

> Living note · last reviewed 2026-11-30

## Why this matters to us

The project owner wants authoritative sources preferred, and tabloids, low-quality sites and unverified posts filtered out. The research is clear that this is harder than it sounds, and that the obvious shortcut — ask an LLM "is this source reliable?" — is biased in a specific, measurable way. This note shapes the credibility engine of Phase 4 and the "Quality" stage of the [design](../design/2026-11-30-v1-platform-design.md#5-target-architecture).

## Key ideas

- **Credibility is fitness for purpose, not a global score.**
  - A tabloid can be the primary source of a celebrity's quote.
  - A government agency's social-media post can be the primary source of an announcement.
  - A peer-reviewed paper can be outdated.

  A useful assessment says *why* a source is or isn't suitable *for this question*.
- **Signals, not verdicts.** Credibility research and practice combine several kinds of signal:
  - *Source-level:* publisher identity, domain-level ratings, editorial standards, corrections policy, a site's history.
  - *Document-level:* named author, publication and update dates, citations to primary sources, ClaimReview markup, primary vs secondary reporting.
  - *Cross-source:* whether independent sources corroborate the claim.
- **Domain ratings exist but are partial.** Expert lists (Media Bias/Fact Check, the commercial NewsGuard, Wikipedia's community-maintained "perennial sources" list) cover mostly English-language, Western, news sites. A 2026 benchmark notes MBFC is limited to Western sources.
- **LLMs as raters are skewed.** One study had six LLMs rate news domains. They agreed with experts on unreliable sources, but labeled about 77% of the sources humans rated reliable as unreliable. AuthorityBench (2026) found LLMs overestimate domain authority from the domain alone, and that giving them the page text reduces the overestimation. So an LLM verdict is one input, to be calibrated, never the decision.
- **Label, then distill.** Large data pipelines (FineWeb-Edu, DCLM) use an LLM to label a sample, then train a small classifier that applies the judgment cheaply at scale. The same pattern can turn verified judgments into a local credibility model.
- **Trust reports.** The TREC 2025 DRAGUN track asks systems to produce *trustworthiness reports* about news articles: explanations, not scores. One participant filtered sources with domain-trust thresholds and gave unlisted domains a default of zero, which shows the cold-start problem of list-based approaches.

## Key works

| Work | Year | Contribution | How we use it |
|---|---|---|---|
| LLM credibility ratings study (arXiv 2502.04426) | 2025 | LLMs flag unreliable domains well; ~77% of human-rated reliable domains rated unreliable | LLM signal is optional and calibrated |
| AuthorityBench | 2026 | benchmark of LLM authority perception over 10K PageRank-scored domains | evaluation ideas; use page text, not domain alone |
| TREC 2025 DRAGUN track | 2025 | trustworthiness reports; domain trust thresholds in practice | report-style output with reasons |
| Source coverage and citation bias in LLM vs traditional search | 2025 | compares which sources LLM-based and traditional search engines cite *(findings not yet reviewed)* | motivates measuring source diversity in bundles |
| Wikipedia: Reliable sources / Perennial sources | — | community consensus on frequently discussed sources, with reasons | seed policy list (with its own biases) |
| schema.org ClaimReview | — | markup for published fact-checks | a document-level signal |
| FineWeb-Edu | 2024 | LLM-labeled sample → small classifier at scale | label-then-distill for a local credibility model |

## Implications for us

- **Credibility is a transparent profile, not a number** (design §6, challenged assumptions). Each source in an `EvidenceBundle` carries its signals and the user's policy flags (allow and deny lists, per-domain priors). Any score is derived from those, with the reasons visible.
- **Deterministic signals first:** publisher identity, dates, authorship, citations, ClaimReview, primary-source indicators and corroboration all work without an LLM (design §5.3).
- **The LLM judgment is optional,** reading page text rather than the domain alone, calibrated against human-reviewed gold and logged as one signal among several.
- **Policies are fitness-for-purpose:** a job can require primary sources or exclude categories, but there is no hard-coded global blocklist.

## Open questions

- Which signals predict "the gold answer's supporting source" best on our question set?
- How should credibility work for non-news sources (documentation, forums, datasets) where news-oriented ratings don't apply?

## Sources

- "How LLMs Assess News Credibility and Bias" (also published as "The simulation of judgment in LLMs"): https://arxiv.org/pdf/2502.04426 (accessed 2026-11-30)
- AuthorityBench: https://arxiv.org/html/2603.25092 (accessed 2026-11-30)
- From Questions to Trust Reports: A LLM-IR Framework for the TREC 2025 DRAGUN Track: https://arxiv.org/html/2603.23125 (accessed 2026-11-30)
- Source Coverage and Citation Bias in LLM-based vs. Traditional Search Engines: https://arxiv.org/html/2512.09483v1 (accessed 2026-11-30)
- WildSEEK (MBFC limitations noted for non-Western sources): https://arxiv.org/pdf/2608.30683 (accessed 2026-11-30)
- Wikipedia: Reliable sources/Perennial sources: https://en.wikipedia.org/wiki/Wikipedia:Reliable_sources/Perennial_sources (accessed 2026-11-30)
- schema.org ClaimReview: https://schema.org/ClaimReview (accessed 2026-11-30)
- FineWeb-Edu dataset card: https://huggingface.co/datasets/HuggingFaceFW/fineweb-edu (accessed 2026-11-30)
