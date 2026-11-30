# Classic web information extraction

> Living note · last reviewed 2026-11-30

## Why this matters to us

The project owner wants extraction to keep working when no LLM is available ([design §5.2](../design/2026-11-30-v1-platform-design.md#52-deterministic-layer-three-levels-of-specificity)). That is not a new problem. Between the late 1990s and the late 2000s, web information extraction was an active research field, and it produced algorithms that turn semi-structured pages into records without any language model. This note collects what we reuse.

## Key ideas

- **Most of the web is generated from templates.** A product page, a search-results page or a news article is a database record poured into an HTML template. Extraction is the inverse: recover the record by finding what varies between pages built from the same template. Everything else is template.
- **Wrapper induction.** A *wrapper* is a program that extracts records from one site's pages. Wrapper induction learns it from a few labeled examples instead of hand-writing it:
  - Kushmerick's LR and HLRT wrappers learn left and right delimiters around each field.
  - STALKER learns hierarchical rules that handle nested and optional fields.
  - Modern descendants (Scrapely, AutoScraper) learn from "here is a page and here are the values I want".
- **Unsupervised template inference.** RoadRunner and ExAlg need no labels at all. They compare several pages from the same site and infer the template: the parts that are equal are template, the parts that differ are data.
- **Record segmentation on one page.** Listing pages repeat a record template many times on one page: product grids, result lists. MDR finds *data regions*, runs of similar sibling subtrees, by comparing DOM subtrees with string edit distance. DEPTA aligns those subtrees with *partial tree alignment* to line up the fields across records. VIPS segments the page using visual cues (position, separators) instead of the DOM alone.
- **Tables are data.** WebTables showed that the web holds hundreds of millions of relational tables, and that headers and column types can be recovered at scale.
- **Structured data is the cheapest win.** Many sites embed machine-readable records:
  - schema.org in JSON-LD, microdata or RDFa;
  - OpenGraph and Twitter cards.

  Where present, it is the most reliable deterministic source. `extruct` extracts all of these formats.
- **Typed-value recognition.** Many fields have a recognizable shape, and mature rule-based parsers normalize them:
  - dates and prices (`dateparser`, `htmldate`, `price-parser`)
  - quantities with units (`quantulum3`, `pint`)
  - phone numbers (`phonenumbers`), postal addresses (`usaddress`)
  - identifiers such as DOI, ISBN and arXiv IDs
- **Learned extraction, for contrast.** Neural systems like FreeDOM (2020) learn transferable node representations and generalize to unseen sites, at the cost of training data and models. They are the "local model" direction, not the deterministic floor.

## Key works

| Work | Year | Contribution | How we use it |
|---|---|---|---|
| Kushmerick, Weld, Doorenbos, *Wrapper Induction* | 1997 | learning delimiter-based wrappers from examples | example-driven recipe induction (Phase 3) |
| STALKER (Muslea, Minton, Knoblock) | 1999/2001 | hierarchical wrapper induction | handling nested and optional fields |
| RoadRunner (Crescenzi, Mecca, Merialdo) | 2001 | unsupervised template inference by page comparison | template fingerprints and drift detection |
| ExAlg (Arasu & Garcia-Molina) | 2003 | template extraction from equivalence classes of tokens | same |
| MDR (Liu, Grossman, Zhai) | 2003 | data-region and record detection by subtree similarity | **record segmentation** for listing pages |
| VIPS (Cai, Yu, Wen, Ma) | 2003 | vision-based page segmentation | background; possible browser-tier feature |
| DEPTA (Zhai & Liu) | 2005 | partial tree alignment of records | aligning fields across segmented records |
| WebTables (Cafarella et al.) | 2008 | tables on the web at scale | table extraction and header detection |
| Chang et al., survey | 2006 | taxonomy of web IE systems | reading |
| Ferrara et al., survey | 2014 | applications and techniques of web data extraction | reading |
| SWDE (Hao, Cai, Pang, Zhang) | 2011 | benchmark: 80 sites, 8 verticals, 124,291 pages, one record per page | external extraction benchmark (license permitting) |
| FreeDOM (Lin et al.) | 2020 | transferable neural extraction on web documents | contrast; local-tier direction |
| PLAtE | 2022 | list-page extraction dataset (~52.9k products from ~6.7k pages) | external benchmark for record segmentation |
| WebSRC (Chen et al.) | 2021 | reading comprehension over web page structure | background |
| LiveWeb-IE, AXE | 2026 | recent benchmarks of online and cross-domain web IE | to review |

**Libraries:**
- *Scrapely* (wrapper induction from examples; its training code is described as a reference implementation)
- *AutoScraper* (learns rules from sample values)
- the `mdr` and `sde` ports of MDR and DEPTA

All appear to be unmaintained *(status checked by repository activity, not by asking maintainers)*. We read them as references and implement our own.

## Implications for us

The three levels of the deterministic layer in [design §5.2](../design/2026-11-30-v1-platform-design.md#52-deterministic-layer-three-levels-of-specificity) map directly onto this field:
1. **Generic heuristics** are structured data first (extruct), then tables, key-value patterns, record segmentation (MDR/DEPTA-style) and typed recognizers.
2. **Schema-guided mapping** scores candidates from all extractors against the user's field types and aliases.
3. **Site recipes** are wrappers. They can be induced from examples, taught by an LLM, or hand-written, and template inference (RoadRunner-style) gives them fingerprints and drift detection (ADR 0013).

We evaluate on SWDE and PLAtE subsets where their licenses allow, alongside our own corpus (design §6).

## Open questions

- Which similarity measure for subtree comparison works best on modern, deeply nested, class-heavy DOMs: tag-sequence edit distance, tree edit distance, or visual layout?
- How few examples does example-driven induction need on our corpus before a recipe validates?

## Sources

- Kushmerick, N., Weld, D. S. & Doorenbos, R. "Wrapper Induction for Information Extraction." *IJCAI* 1997. (accessed 2026-11-30)
- Muslea, I., Minton, S. & Knoblock, C. A. "Hierarchical Wrapper Induction for Semistructured Information Sources." *Autonomous Agents and Multi-Agent Systems* 4, 2001. (accessed 2026-11-30)
- Crescenzi, V., Mecca, G. & Merialdo, P. "RoadRunner: Towards Automatic Data Extraction from Large Web Sites." *VLDB* 2001. (accessed 2026-11-30)
- Arasu, A. & Garcia-Molina, H. "Extracting Structured Data from Web Pages." *SIGMOD* 2003. (accessed 2026-11-30)
- Liu, B., Grossman, R. & Zhai, Y. "Mining Data Records in Web Pages." *KDD* 2003. Project page: https://www.cs.uic.edu/~liub/WebDataExtraction/dataExtract.html (accessed 2026-11-30)
- Zhai, Y. & Liu, B. "Web Data Extraction Based on Partial Tree Alignment." *WWW* 2005: https://archives.iw3c2.org/www2005/proceedings/docs/p76.pdf (accessed 2026-11-30)
- Cai, D., Yu, S., Wen, J.-R. & Ma, W.-Y. "VIPS: a Vision-based Page Segmentation Algorithm." Microsoft Research technical report MSR-TR-2003-79, 2003. (accessed 2026-11-30)
- Cafarella, M. J., Halevy, A., Wang, D. Z., Wu, E. & Zhang, Y. "WebTables: Exploring the Power of Tables on the Web." *PVLDB* 1(1), 2008. (accessed 2026-11-30)
- Chang, C.-H., Kayed, M., Girgis, M. R. & Shaalan, K. F. "A Survey of Web Information Extraction Systems." *IEEE TKDE* 18(10), 2006. (accessed 2026-11-30)
- Ferrara, E., De Meo, P., Fiumara, G. & Baumgartner, R. "Web data extraction, applications and techniques: A survey." *Knowledge-Based Systems* 70, 2014. (accessed 2026-11-30)
- Hao, Q., Cai, R., Pang, Y. & Zhang, L. "From One Tree to a Forest: a Unified Solution for Structured Web Data Extraction." *SIGIR* 2011. Dataset: https://academictorrents.com/details/411576c7e80787e4b40452360f5f24acba9b5159 (accessed 2026-11-30)
- Lin, B. Y. et al. "FreeDOM: A Transferable Neural Architecture for Structured Information Extraction on Web Documents." *KDD* 2020. (accessed 2026-11-30)
- PLAtE list-page extraction dataset: https://ar5iv.labs.arxiv.org/html/2205.12386 (accessed 2026-11-30)
- Chen, X. et al. "WebSRC: A Dataset for Web-Based Structural Reading Comprehension." *EMNLP* 2021. (accessed 2026-11-30)
- LiveWeb-IE (2026): https://arxiv.org/pdf/2603.13773 (accessed 2026-11-30)
- AXE (2026): https://arxiv.org/pdf/2602.01838 (accessed 2026-11-30)
- Scrapely: https://github.com/scrapy/scrapely (accessed 2026-11-30)
- AutoScraper: https://github.com/alirezamika/autoscraper (accessed 2026-11-30)
- MDR port: https://github.com/scrapinghub/mdr and DEPTA implementation: https://github.com/seagatesoft/sde (accessed 2026-11-30)
- extruct: https://github.com/scrapinghub/extruct and schema.org: https://schema.org/ (accessed 2026-11-30)
- dateparser: https://github.com/scrapinghub/dateparser; htmldate: https://github.com/adbar/htmldate; price-parser: https://github.com/scrapinghub/price-parser (accessed 2026-11-30)
- quantulum3: https://github.com/nielstron/quantulum3; pint: https://github.com/hgrecco/pint; phonenumbers: https://github.com/daviddrysdale/python-phonenumbers; usaddress: https://github.com/datamade/usaddress (accessed 2026-11-30)
