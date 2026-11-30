# Deterministic QA and weak supervision

> Living note · last reviewed 2026-11-30

## Why this matters to us

Two parts of the design need techniques that predate LLMs:

1. **Research without an LLM.** When no LLM is available, `research` must still answer questions with cited evidence ([design §5.3](../design/2026-11-30-v1-platform-design.md#53-how-the-llm-complements-and-each-fallback)). Before generative models, question answering systems did exactly this: retrieve passages, find candidate answers of the right type, and pick the best supported one.
2. **Combining extractor votes.** The deterministic layer will have many extractors that each give a candidate value with some reliability. Turning those votes into one value with an honest confidence is the problem *weak supervision* solves.

## Key ideas

### Question answering without generation

- **Question analysis → answer type.** Simple rules map question forms to the kind of answer expected:
  - "when" → a date
  - "how many" → a number
  - "who" → a person or organization
  - "where" → a place

  The typed recognizers we need for extraction (dates, quantities, prices) double as answer-type detectors.
- **Passage retrieval.** Rank passages by lexical relevance to the question. BM25 remains a strong baseline. It scores a passage by the query terms it contains, weighted by how rare each term is (inverse document frequency) and normalized for passage length.
- **Candidate extraction and scoring.**
  1. Within top passages, find spans of the expected answer type.
  2. Score each candidate by the passage's relevance, the candidate's proximity to question terms, and its agreement across passages.
- **Redundancy beats cleverness.** AskMSR (2002) showed that on the web, the same fact appears in many phrasings. Its pipeline:
  1. Rewrite the question into likely answer statements ("Where is the Louvre?" → "the Louvre is located in").
  2. Mine frequent n-grams from search results.
  3. Filter them by answer type.

  Even with simple machinery, this did well. Agreement across independent sources is both an answer selector and a credibility signal.
- **Evidence merging.** IBM's DeepQA (Watson) generated many candidate answers, scored each with hundreds of independent scorers, and combined the scores with a learned model into a calibrated confidence. Its lesson for us is architectural: many simple, independent scorers plus principled merging can beat one complex judgment.

### Weak supervision

- **Labeling functions.** Heuristics, patterns and existing resources each label data noisily and incompletely, and they can conflict.
- **Label model.** Snorkel learns how accurate and how correlated the labeling functions are from their *agreements and disagreements alone*, with no ground truth, and outputs probabilistic labels. Those can then train a cheaper model.
- **Generated labeling functions.** Evaporate applies the idea to extraction. An LLM writes many candidate extraction functions from a few sample documents, and weak supervision combines their outputs, so the LLM sees a small sample rather than every document.

## Key works

| Work | Year | Contribution | How we use it |
|---|---|---|---|
| TREC Question Answering track (Voorhees) | 1999–2007 | the shared task that defined factoid QA evaluation | evaluation ideas for `research` |
| AskMSR (Brill, Dumais, Banko) | 2002 | web redundancy + answer-type filtering | deterministic research mode (Phase 4) |
| BM25 (Robertson & Zaragoza) | 2009 (survey) | the probabilistic relevance framework behind BM25 | passage ranking and frontier priority |
| DeepQA / Watson (Ferrucci et al.) | 2010 | many scorers + evidence merging + calibrated confidence | the shape of our confidence aggregation |
| Snorkel (Ratner et al.) | 2017 | label models over noisy labeling functions | combining deterministic extractors' votes |
| Evaporate (Arora et al.) | 2023 | LLM-generated extraction functions aggregated by weak supervision | the teaching loop (see LLM extraction economics) |

## Implications for us

- **The extractive answerer is the deterministic research path:**
  1. BM25 passage ranking
  2. answer typing with our typed recognizers
  3. candidate scoring with cross-source agreement
  4. verbatim passages as evidence

  Every answer it gives is verified by construction, because it *is* a quote (design §5.3).
- **Field mapper as a merger.** The field mapper (design §5.2) is a small evidence-merging system:
  - each extractor (structured data, table, key-value, record segmentation, recipe, LLM) is a scorer;
  - precedence rules are the fallback when no learned merger exists;
  - a label-model approach is a Phase 3 option once enough labeled outputs accumulate.
- **Training data from the LLM.** Verified LLM outputs are labels. Collected over time, they can train small local classifiers (page type, link class) and calibrate the merger: the "teaching" role in design §5.3.

## Open questions

- How good is purely extractive answering on our gold question set, and on which question types does it fail?
- Is a Snorkel-style label model worth its complexity over well-tuned precedence rules at our scale?

## Sources

- Voorhees, E. M. "The TREC-8 Question Answering Track Report." *TREC* 1999. (accessed 2026-11-30)
- Brill, E., Dumais, S. & Banko, M. "An Analysis of the AskMSR Question-Answering System." *EMNLP* 2002. (accessed 2026-11-30)
- Robertson, S. & Zaragoza, H. "The Probabilistic Relevance Framework: BM25 and Beyond." *Foundations and Trends in Information Retrieval* 3(4), 2009. (accessed 2026-11-30)
- Ferrucci, D. et al. "Building Watson: An Overview of the DeepQA Project." *AI Magazine* 31(3), 2010. (accessed 2026-11-30)
- Ratner, A. et al. "Snorkel: Rapid Training Data Creation with Weak Supervision." *PVLDB* 11(3), 2017. Code: https://github.com/snorkel-team/snorkel (accessed 2026-11-30)
- Arora, S. et al. "Language Models Enable Simple Systems for Generating Structured Views of Heterogeneous Data Lakes." *PVLDB* 17(2), 2023. Code and paper pointer: https://github.com/HazyResearch/evaporate (accessed 2026-11-30)
