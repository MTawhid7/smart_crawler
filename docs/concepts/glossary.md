# Glossary

The project's working vocabulary. Each entry links to the section of the [v1 platform design](../design/2026-11-30-v1-platform-design.md) where the term matters most.

**Access state.** What a document's text reflects: `open`, `paywall-stripped` (paywalled parts removed), `paywall-withheld`, `ai-use-withheld`, `blocked` (a challenge or payment wall, never bypassed), `http-error` or `unsupported`. See [data model](data-model-and-provenance.md).

**ADR (architecture decision record).** A short document recording one significant decision: its context, the decision, the alternatives and the consequences. Decisions are never silently changed; a new ADR supersedes an old one. See [documentation system](../design/2026-11-30-v1-platform-design.md#7-documentation-system).

**AI-usage signal.** An explicit statement by a publisher about AI use of its content, via Content Signals or aipref's `Content-Usage`. A "no" for AI input denies every request, user-initiated or autonomous. See [fetch pipeline](fetch-pipeline.md).

**AI preferences (aipref).** An IETF working group defining a vocabulary that lets publishers state how their content may be used by AI systems, attached via robots.txt or HTTP headers. Still an Internet-Draft. See [compliance policy](../design/2026-11-30-v1-platform-design.md#55-compliance-policy-project-owner-decision-rfc-only).

**Autonomous request.** A request whose URL the system chose: discovered links, sitemap entries, search results, scheduled re-fetches. Autonomous requests obey robots.txt. Contrast *user-initiated request*. See [compliance policy](../design/2026-11-30-v1-platform-design.md#55-compliance-policy-project-owner-decision-rfc-only).

**Block.** A span `markdown[start:end]` of a document's Markdown with a kind (heading, paragraph, list, table, code, quote). Blocks keep structure without carrying a DOM, and give evidence a place to point. See [data model](data-model-and-provenance.md).

**Capability tier.** One of three levels of machinery the system can use: **D** (deterministic rules and algorithms, always on), **L** (local models, optional, no keys) and **A** (API services such as LLMs and search). See [capability tiers](../design/2026-11-30-v1-platform-design.md#51-capability-tiers--graceful-degradation).

**Conditional GET.** An HTTP request carrying `If-None-Match` (ETag) or `If-Modified-Since`, so the server can answer `304 Not Modified` instead of resending an unchanged page. The cheapest way to check freshness. See [research synthesis](../design/2026-11-30-v1-platform-design.md#4-research-synthesis--design-implications).

**Content Signals.** Lines in robots.txt (`Content-Signal: search=yes, ai-input=no, ai-train=no`) by which a site states whether its content may be used for search, as AI input (retrieval, grounding) or for AI training. Every job here is `ai-input`. See [compliance policy](../design/2026-11-30-v1-platform-design.md#55-compliance-policy-project-owner-decision-rfc-only).

**Degradation curve.** The measured drop in quality when a capability tier is unavailable, e.g. extraction accuracy with LLMs (D+L+A) versus without (D). It makes "graceful degradation" a number rather than a promise. See [development strategy](../design/2026-11-30-v1-platform-design.md#6-development-strategy).

**Degraded output.** An output produced while some capability was unavailable. It is flagged `degraded` and lists `capabilities_used`, and can be re-enriched later from stored snapshots. See [capability tiers](../design/2026-11-30-v1-platform-design.md#51-capability-tiers--graceful-degradation).

**Document.** The processed form of a snapshot: clean Markdown with block offsets, metadata, structured data, tables, links and typed entities. See [data contracts](../design/2026-11-30-v1-platform-design.md#54-api-and-data-contracts).

**Drift.** A site's layout changing so that a site recipe stops extracting what it used to. Detected by falling field coverage or a changed template fingerprint. See [deterministic layer](../design/2026-11-30-v1-platform-design.md#52-deterministic-layer-three-levels-of-specificity).

**Evidence.** The link between an extracted value and its source: document id, URL, verbatim quote, character span, snapshot hash and verification status. See [data contracts](../design/2026-11-30-v1-platform-design.md#54-api-and-data-contracts).

**Evidence bundle.** The output of a research question: ranked passages with evidence, extractive answer candidates, an optional generated answer whose every sentence cites evidence, source signals and warnings. See [data contracts](../design/2026-11-30-v1-platform-design.md#54-api-and-data-contracts).

**Fixture.** A recorded copy of one fetch, used to replay the evaluation harness offline and deterministically: every HTTP exchange (robots.txt, redirects, the page) with its body exactly as the server sent it and a short list of response headers. Only redistributable fixtures are committed. See [corpus](../evaluation/corpus.md#fixtures-and-licensing).

**Frontier.** The queue of URLs waiting to be fetched, with priorities, per-host politeness and recrawl schedules. See [target architecture](../design/2026-11-30-v1-platform-design.md#5-target-architecture).

**Gold (gold data).** The correct answers the evaluation harness compares against: expected main text, field values, supporting quotes and change classes. Drafted by Claude, spot-checked by the project owner. See [development strategy](../design/2026-11-30-v1-platform-design.md#6-development-strategy).

**Loophole guard.** The rule that more than 10 user-initiated requests to one host within 10 minutes are treated as autonomous, so one-off fetches cannot be looped into a crawl that ignores robots.txt. See [fetch pipeline](fetch-pipeline.md).

**`llm_policy`.** A per-job setting for how much the LLM is used: `off`, `gap_fill` (default), `verify` or `full`. See [capability tiers](../design/2026-11-30-v1-platform-design.md#51-capability-tiers--graceful-degradation).

**Policy decision.** The record the policy gate writes before every page request, allowed or denied: request class, reason, robots verdict and AI-usage signals. Denials are recorded so that compliance can be audited. See [data model](data-model-and-provenance.md).

**Politeness.** Limiting how hard the crawler hits any one host: minimum delays, crawl-delay, concurrency caps and backing off on errors. See [target architecture](../design/2026-11-30-v1-platform-design.md#5-target-architecture).

**Provenance.** The recorded origin of every output: which request, which snapshot, which method and model produced it. See [data contracts](../design/2026-11-30-v1-platform-design.md#54-api-and-data-contracts).

**Record segmentation.** Finding the repeated records on a listing page (product cards, search results) by detecting repeated DOM subtrees, as in the MDR and DEPTA algorithms. See [deterministic layer](../design/2026-11-30-v1-platform-design.md#52-deterministic-layer-three-levels-of-specificity).

**Reference text.** A recorded page's full visible text, produced by the evaluation harness's own HTML walk, never by the pipeline it measures. Gold quotes must exist in it verbatim. See [annotation guidelines](../evaluation/annotation-guidelines.md#the-verbatim-rule).

**Request class.** Whether a request is *user-initiated* or *autonomous*. The system decides it from the operation, never from a caller flag, and records it in every policy decision and snapshot. See [data model](data-model-and-provenance.md).

**robots.txt (RFC 9309).** The standard file in which a site tells crawlers which paths they may fetch. Here it governs autonomous requests. See [compliance policy](../design/2026-11-30-v1-platform-design.md#55-compliance-policy-project-owner-decision-rfc-only).

**SimHash.** A fingerprint in which similar documents get similar bit patterns, so near-duplicates and small edits can be detected by counting differing bits. See [research synthesis](../design/2026-11-30-v1-platform-design.md#4-research-synthesis--design-implications).

**Site recipe.** A declarative, versioned set of rules for one site or page template (link patterns, pagination, field selectors), hand-written, induced from examples or LLM-generated, and always validated before use. See [deterministic layer](../design/2026-11-30-v1-platform-design.md#52-deterministic-layer-three-levels-of-specificity).

**Snapshot.** The immutable record of one fetch: headers, redirect chain, status, time, fetch tier and request class, with the raw bytes stored under their SHA-256 hash. The record has its own time-ordered id ([data model](data-model-and-provenance.md#content-addressing)). Everything else is derived from snapshots. See [data contracts](../design/2026-11-30-v1-platform-design.md#54-api-and-data-contracts).

**Span grounding.** Checking that a quoted piece of evidence actually occurs in the processed snapshot text and recording its character offsets. A value is only `verified` if this succeeds. See [data contracts](../design/2026-11-30-v1-platform-design.md#54-api-and-data-contracts).

**Template fingerprint.** A compact signature of a page's structure, used to tell whether two pages share a template (so one recipe fits both) and to detect drift. See [deterministic layer](../design/2026-11-30-v1-platform-design.md#52-deterministic-layer-three-levels-of-specificity).

**User-initiated request.** A one-off fetch of a URL the caller supplied, with no link-following and no scheduling. Exempt from robots.txt (like a browser visit) but still subject to AI-usage signals, rate limits and the paywall rule. See [compliance policy](../design/2026-11-30-v1-platform-design.md#55-compliance-policy-project-owner-decision-rfc-only).

**Verified / fuzzy / unverified.** The three verification statuses of evidence: the quote was found verbatim (after normalization), found only approximately, or not found. See [data contracts](../design/2026-11-30-v1-platform-design.md#54-api-and-data-contracts).

**Walking skeleton.** A thin end-to-end implementation of every operation on the real architecture, built first so that each layer is exercised from day one. See [development strategy](../design/2026-11-30-v1-platform-design.md#6-development-strategy).

**Wrapper induction.** Learning extraction rules for a site from a few example pages and the values wanted from them, instead of writing the rules by hand. See [deterministic layer](../design/2026-11-30-v1-platform-design.md#52-deterministic-layer-three-levels-of-specificity).
