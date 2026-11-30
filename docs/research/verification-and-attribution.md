# Verification and attribution

> Living note · last reviewed 2026-11-30

## Why this matters to us

The point of a retrieval layer for LLM apps is that its outputs can be *checked*. "This value came from that page" must be true, not plausible. v0's evidence quotes were never verified ([assessment §3.2](../assessment/2026-11-30-v0-prototype-assessment.md#32-anti-hallucination-exists-only-in-the-prompt)). This note collects how the field defines and measures attribution, and how cheaply it can be checked. It is the background for the honesty rules in [design §5.4](../design/2026-11-30-v1-platform-design.md#54-api-and-data-contracts).

## Key ideas

- **Attributable to identified sources (AIS).** A statement is attributable if a general reader, given the source, would agree "according to this source, the statement is true". AIS turned "grounded" from a feeling into an annotation standard.
- **Citations in generated text.** ALCE built a benchmark for LLMs that answer with citations. It measures *citation recall* (is every statement supported by its citations?) and *citation precision* (is every citation relevant?).
- **Post-hoc revision.** RARR researches an LLM's draft after generation: it finds evidence for each claim and revises unsupported ones, with attribution reports.
- **Atomic facts.** FActScore splits long text into atomic facts and checks each against a knowledge source. SAFE automates this with search. Checking one atomic statement at a time is far more reliable than judging a paragraph.
- **Self-verification.** Chain-of-Verification has the model plan verification questions, answer them independently, and revise. It helps, but the verifier shares the generator's blind spots.
- **Small, cheap checkers.** MiniCheck trained small models on synthetic data to decide whether a document supports a sentence. Its 770M-parameter model reaches GPT-4-level accuracy on the LLM-AggreFact benchmark at roughly 400× lower cost, which makes entailment checking affordable locally.
- **The cheapest check of all.** If a value comes with a verbatim quote, verifying the quote is string matching: normalize whitespace and Unicode, find the quote in the stored text, record the character span. No model needed. Paraphrases need entailment; quotes do not.

## Key works

| Work | Year | Contribution | How we use it |
|---|---|---|---|
| AIS (Rashkin et al.) | 2021 | definition and annotation of attribution | our meaning of `verified` |
| ALCE (Gao et al.) | 2023 | citation recall/precision benchmark | metrics for `research` (citation precision, support rate) |
| RARR (Gao et al.) | 2023 | research-and-revise for attribution | inspiration for Phase 4 claim checking |
| FActScore (Min et al.) | 2023 | atomic-fact precision | claim splitting before corroboration |
| SAFE (Wei et al.) | 2024 | search-augmented long-form factuality evaluation | evaluation of generated answers |
| Chain-of-Verification (Dhuliawala et al.) | 2023 | self-verification by independent questions | rejected as a sole check (shared blind spots) |
| MiniCheck (Tang, Laban, Durrett) | 2024 | small fact-checkers ≈ GPT-4 at ~400× lower cost; LLM-AggreFact | **entailment check** in the local tier |

## Implications for us

- **Span grounding is mandatory and deterministic** (design §5.4; ADR 0005):
  - A value is `verified` only if its quote is found in the processed snapshot text and its numbers and dates appear in the quote.
  - Approximate matches are `fuzzy`.
  - Everything else is `unverified`.
- **Entailment is a tier, not a requirement.** A MiniCheck-class model in the local tier, or an LLM judge in the API tier, checks paraphrased claims. Without them, paraphrases stay `unverified` rather than being guessed (design §5.3).
- **Generated answers cite evidence per sentence.** Evaluation reports citation precision and support rate, ALCE-style (design §6).
- **Corroboration:** atomic claims are clustered across sources and agreement is counted. Conflicts are surfaced, not resolved silently (Phase 4).

## Open questions

- What normalization makes quote matching robust without accepting quotes that aren't really there (hyphenation, smart quotes, whitespace inside tables)?
- How often do LLM extractors produce correct values with imperfect quotes, and should those be re-quoted automatically from the matched span?

## Sources

- Rashkin, H. et al. "Measuring Attribution in Natural Language Generation Models": https://arxiv.org/abs/2112.12870 (accessed 2026-11-30)
- Gao, T. et al. "Enabling Large Language Models to Generate Text with Citations" (ALCE): https://arxiv.org/abs/2305.14627 (accessed 2026-11-30)
- Gao, L. et al. "RARR: Researching and Revising What Language Models Say, Using Language Models": https://arxiv.org/abs/2210.08726 (accessed 2026-11-30)
- Min, S. et al. "FActScore: Fine-grained Atomic Evaluation of Factual Precision in Long Form Text Generation": https://arxiv.org/abs/2305.14251 (accessed 2026-11-30)
- Wei, J. et al. "Long-form factuality in large language models" (SAFE): https://arxiv.org/abs/2403.18802 (accessed 2026-11-30)
- Dhuliawala, S. et al. "Chain-of-Verification Reduces Hallucination in Large Language Models": https://arxiv.org/abs/2309.11495 (accessed 2026-11-30)
- Tang, L., Laban, P. & Durrett, G. "MiniCheck: Efficient Fact-Checking of LLMs on Grounding Documents": https://arxiv.org/html/2404.10774v2 (accessed 2026-11-30)
- LLM-AggreFact leaderboard: https://llm-aggrefact.github.io/ (accessed 2026-11-30)
