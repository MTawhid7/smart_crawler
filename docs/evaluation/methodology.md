# Evaluation methodology

> Status: defined in Phase 0; implemented for `fetch` in Phase 1B ([harness reference](../reference/evaluation-harness.md), [first baseline](results/2026-11-30-fetch-baseline.md)). The other operations' metrics arrive with their milestones.

## What we evaluate

Every evaluation run takes a **corpus version** (see [corpus](corpus.md)), a **configuration** (code version, settings, models and prompt versions), and a **capability tier**, and produces metrics per operation plus a check of the invariants.

## Capability tiers and the degradation curve

Every case runs in three tiers ([ADR 0012](../decisions/0012-capability-tiers-graceful-degradation.md)):

| Tier | What is enabled |
|---|---|
| **D** | deterministic floor only: no models, no keys |
| **D+L** | plus optional local models |
| **D+L+A** | plus API services (LLM, search) |

The difference in each metric between tiers is the **degradation curve**: how much quality drops when a capability is unavailable. Phase 1 records it for D vs D+A; Phase 3 adds the L tier.

## Run modes

- **Replay** (CI, deterministic): fetches are served from recorded fixtures, so results do not depend on the live web. LLM calls are disabled (tier D) or answered from a response cache keyed on model, prompt version and input. Replay needs no API keys and runs on every change.
- **Live** (periodic, costs money): real fetches, real API calls. Used to refresh fixtures, measure cost and latency, and detect drift between the corpus and today's web.

## Metrics per operation

| Operation | Metrics |
|---|---|
| `fetch` / `ingest` | main-content **inclusion recall** (share of gold `must_include` sentences present) and **exclusion precision** (share of gold `must_exclude` boilerplate absent); metadata accuracy (title, dates, authors, language, canonical URL; only fields the page states); **unstated dates** (cases where a publication or modification date was reported that the page does not state); outcome accuracy (the expected access state or denial); fetch-tier accuracy (did we escalate exactly when needed) |
| `extract` | field-level **precision and recall** against gold records, reported **per page type**; share of values `verified` / `fuzzy` / `unverified` |
| `research` | **citation precision** (cited passages that support their sentence), **support rate** (answer sentences supported by at least one citation), extractive-answer hit rate (gold answer among candidates), share of low-credibility sources |
| `watch` | change-class accuracy (`unchanged` / `minor` / `major`) against gold change pairs |
| all | cost per page (tokens, API spend, browser seconds), latency, LLM calls per page, and the share of steps that ran degraded |

Metrics are reported together with the gold status they rest on (`human-verified` only, or all gold); see [annotation guidelines](annotation-guidelines.md).

## Invariants (Phase 1 exit criteria)

These hold in every tier and every run, verbatim from the [design](../design/2026-11-30-v1-platform-design.md#6-development-strategy):

- all five operations run end to end **in D mode and in full mode**;
- 100% of outputs carry snapshot provenance;
- 0 policy violations (robots on autonomous requests, AI-usage signals, rate limits, paywall rule);
- 100% of `verified` labels confirmed by an independent checker;
- no committed data lost on a crash;
- a forced mid-job LLM failure degrades without aborting;
- a baseline **degradation curve** (D vs D+A) is recorded, and targets are then set by ADR.

The independent checker re-runs span grounding from the stored snapshot with its own implementation, so a bug in the verifier cannot certify itself.

## Targets

No numeric quality targets exist before the Phase 1 baseline. After it, targets are proposed per metric and per page type and recorded in an ADR; later phases must not regress below them without a superseding ADR.

## Reporting

Each run that informs a decision is written up as `docs/evaluation/results/YYYY-MM-DD-<experiment>.md` with:

- the question the run answers;
- corpus version, configuration, tier, and run mode;
- the metrics table, with gold status;
- invariant results;
- what changed since the previous comparable run, and the decision it informs (with a link to the ADR, if any).
