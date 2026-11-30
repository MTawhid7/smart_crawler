# Document parsing

> Living note · last reviewed 2026-11-30

## Why this matters to us

Research papers, reports, manuals and books mostly live in PDFs. A PDF stores glyphs at positions, not paragraphs, headings and tables, so recovering reading order and structure is a hard problem of its own. v0 sent whole PDFs to Gemini, with no size handling, no page-level provenance and no fallback ([assessment §3.10](../assessment/2026-11-30-v0-prototype-assessment.md#310-smaller-issues)). v1 needs PDFs parsed deterministically into Documents with page and section provenance.

## Key ideas

- **Born-digital vs scanned.** Born-digital PDFs contain text, and the challenge is layout: columns, reading order, tables, formulas, headers and footers. Scanned PDFs contain images and need OCR first. Different tools specialize in different cases.
- **Pipeline vs model-based parsers.**
  - Pipeline parsers chain layout detection, table structure recognition and OCR models.
  - Vision-language-model parsers read page images end to end. They are often more accurate on hard layouts and much slower and costlier.
- **Benchmarks disagree.** Rankings change with the benchmark, the document mix and who ran the benchmark. The only trustworthy comparison is one run on our own corpus.
- **Scholarly documents have better sources than the PDF:**
  - arXiv offers source files and an API.
  - OpenAlex, Crossref and Semantic Scholar provide metadata, references and open-access links.
  - Many publishers serve HTML or XML versions.

  GROBID turns scholarly PDFs into structured TEI XML, with header metadata and parsed references.
- **Provenance for documents** means a page number and, ideally, a section path for every quote, so a citation can point to "p. 7, §3.2", not just "the PDF".

## Key works

| Work | Year | Contribution | How we use it |
|---|---|---|---|
| Docling (IBM) | 2025 | open-source document conversion toolkit (MIT) with layout and table models | **default PDF/document parser** |
| Marker (Datalab) | 2024– | PDF → Markdown pipeline; model weights need a paid license above a revenue threshold | candidate adapter; license must be checked |
| MinerU (OpenDataLab) | 2024– | pipeline and VLM backends for PDF parsing | candidate adapter; license must be checked |
| olmOCR (Ai2) and olmOCR-Bench | 2025 | VLM-based PDF linearization and a third-party benchmark | candidate for scanned documents |
| READoc | 2024 | unified benchmark for realistic document structured extraction | background on evaluation |
| GROBID | 2008– | scholarly PDF → TEI XML with metadata and references | scholarly documents (Phase 3) |
| arXiv, OpenAlex, Crossref, Semantic Scholar APIs | — | metadata, references and open-access links without scraping | open-source discovery for `research`, and the preferred route to papers |

## Verified facts vs vendor claims

- **Vendor-run (Datalab, Marker's maker), on Ai2's third-party olmOCR-Bench:** Marker 2 "balanced" scores 76.0% overall, MinerU's pipeline backend 72.7%, and Docling 50.3%. The harness is public, but every number in that comparison was produced by Datalab.
- **Older independent comparisons differ:** READoc (2024) ranked MinerU best on average, with Marker and Docling weaker on formulas.
- **Licenses:** Docling is MIT. Marker and MinerU have revenue-threshold license terms, reported in secondary coverage that we have not checked against their license files *(unverified)*.

## Implications for us

- **Docling is the default document parser,** behind a parser port so alternatives can be swapped in after measurement (design §5).
- **Papers go through APIs first:** arXiv, OpenAlex, Crossref and Semantic Scholar are tried before the PDF route. These are also open sources that need no keys, so `research` works without an LLM (design §5.3).
- **Page-level provenance:** every Document from a PDF keeps page numbers on its blocks.
- **Long documents and books are chunked, never truncated** (Phase 3).

## Open questions

- How large is the quality gap between Docling and the alternatives on our own PDFs, and is it worth a GPU or a license?
- When a paper exists as arXiv source, HTML and PDF, which version should be the canonical snapshot?

## Sources

- Docling: An Efficient Open-Source Toolkit for AI-driven Document Conversion: https://arxiv.org/abs/2501.17887 (accessed 2026-11-30)
- Docling repository: https://github.com/docling-project/docling (accessed 2026-11-30)
- Marker repository: https://github.com/datalab-to/marker (accessed 2026-11-30)
- MinerU repository: https://github.com/opendatalab/MinerU (accessed 2026-11-30)
- olmOCR repository: https://github.com/allenai/olmocr (accessed 2026-11-30)
- Datalab's Marker v2 benchmark breakdown (vendor-run): https://www.marktechpost.com/2026/07/24/datalab-marker-v2-vs-mineru-docling-and-liteparse-benchmark-breakdown/ (accessed 2026-11-30)
- READoc benchmark: https://arxiv.org/pdf/2409.05137 (accessed 2026-11-30)
- GROBID: https://github.com/kermitt2/grobid (accessed 2026-11-30)
- arXiv API: https://info.arxiv.org/help/api/index.html; OpenAlex: https://openalex.org/; Crossref REST API: https://www.crossref.org/documentation/retrieve-metadata/rest-api/; Semantic Scholar API: https://www.semanticscholar.org/product/api (accessed 2026-11-30)
