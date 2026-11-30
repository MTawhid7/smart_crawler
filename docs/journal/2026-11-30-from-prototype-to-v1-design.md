# 2026-11-30 — From prototype to v1 design

## What happened

The project began as a prototype built in a single session of about 45 minutes with Google Antigravity: an LLM-guided browser crawler that read each page with Gemini and decided, step by step, what to extract and where to go next. It produced a convincing result on one page (NASA's list of planets), and a roadmap — now preserved at tag `v0-prototype` — that marked five milestones of further features as "Implemented".

A critical review of that prototype ([assessment](../assessment/2026-11-30-v0-prototype-assessment.md)), a survey of research and tools ([research notes](../research/README.md)), and a design session with the project owner produced the [v1 platform design](../design/2026-11-30-v1-platform-design.md), its [decisions](../decisions/README.md), and an [evaluation methodology](../evaluation/methodology.md). Phase 0 put all of this, and the prototype itself, under version control.

## What we learned

- **"Implemented" is not "validated".** Every feature added after the first demo run was written but never executed against a real site; the tests covered only helper functions. A green test suite said nothing about whether the crawler worked.
- **A prompt is not a mechanism.** The prototype's anti-hallucination measures were instructions to the model. Nothing checked that a quoted piece of evidence actually appeared on the page. Guarantees have to live in code.
- **Putting the LLM at every step inverts the cost model.** The most expensive and least deterministic component was doing the most routine work — fetching, finding the main text, listing links — while the decisions that genuinely benefit from judgment got no special treatment.
- **Rules become robust when they are managed.** The project owner's first instinct was to avoid "brittle, hardcoded extraction rules"; the second was to require a deterministic layer that works without an LLM. Both are right. Brittleness comes from hand-written, untested, per-site selectors; generic algorithms plus validated, versioned, regenerable recipes are deterministic without being fragile — and decades of web information-extraction research show how.
- **Measure before setting targets.** Much of the published evidence in this field is vendor-reported. The honest path is our own corpus, our own baselines, and targets set from them.
- **The decisions that matter most were the project owner's.** Owning the core rather than adopting a framework; requiring graceful degradation without LLMs; the compliance policy; the license. The design work was mostly making the consequences of those choices explicit.

## What we will do differently

- No feature is "done" until it has run end to end on the evaluation corpus.
- Every guarantee claimed in the docs is enforced in code and covered by a test.
- Deterministic paths are built first, so they are exercised from the start rather than kept as rarely-run fallbacks.
- Every significant decision gets an ADR, and every phase ends with an entry here.
