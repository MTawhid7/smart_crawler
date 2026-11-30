# Evaluation

How we know whether Smart Crawler works. The project is evaluation-driven ([ADR 0010](../decisions/0010-evaluation-driven-development.md)): a feature counts as done only after it has run end to end on the evaluation corpus, and quality targets are set from measured baselines rather than invented.

| Document | What it defines |
|---|---|
| [Methodology](methodology.md) | capability tiers, run modes, metrics per operation, invariants, reporting |
| [Annotation guidelines](annotation-guidelines.md) | how gold data is written, checked and reviewed |
| [Corpus](corpus.md) | which pages are in the corpus, how they are recorded, and what may be committed |

Results are published as dated reports in `docs/evaluation/results/`:

| Report | Question |
|---|---|
| [2026-11-30 fetch baseline](results/2026-11-30-fetch-baseline.md) | how well `fetch` (tier D) keeps main content, drops boilerplate and reads metadata, per page type |

The commands that record the corpus, draft gold and run the measurements are in the [harness reference](../reference/evaluation-harness.md).
