# 0001. Record architecture decisions

## Status

Accepted (2026-11-30). Proposed in design, approved by project owner.

## Context

This is a learning project as much as an engineering one: a reader of the repository should be able to find out *why* the system is built the way it is, not only how. The v0 prototype recorded no decisions; its roadmap listed features as "Implemented" without saying what had been chosen over what ([assessment §3.1](../assessment/2026-11-30-v0-prototype-assessment.md#31-features-marked-implemented-were-never-run-end-to-end)). Decisions that live only in chat history or in someone's memory get re-litigated or silently reversed.

## Decision

We will record every significant decision as an architecture decision record (ADR) in `docs/decisions/`, in a lightweight MADR-style format: **Status, Context, Decision, Consequences**, plus **Alternatives considered** where there were real alternatives (see the [template](0000-template.md)).

- ADRs are numbered with four digits, in order, and never renumbered.
- After acceptance an ADR's content is not rewritten; a changed decision gets a new ADR that supersedes the old one, and the old one's status points to it.
- An ADR is required when we choose or replace a core dependency, change a data contract or a policy (compliance, LLM usage, storage), pick between architectural alternatives, or deviate from the approved design.
- Each ADR links to its evidence: design sections, research notes, evaluation results.
- The docs conventions test checks that every ADR has the four required sections in order.

## Consequences

- Decisions become traceable and reviewable; disagreements start from the recorded reasoning.
- Writing an ADR costs minutes, and is part of the definition of done for any change that needs one ([design §7](../design/2026-11-30-v1-platform-design.md#7-documentation-system)).
- The decisions index ([README](README.md)) is the map of the system's reasoning.

## Alternatives considered

- **Decisions only in the design document:** a single document is good for the big picture but grows stale; individual decisions need their own history and status.
- **Heavier templates (full MADR, arc42):** more structure than a project of this size needs.
