# 0015. Evaluation gold: production and review

## Status

Accepted (2026-11-30). Decided by: project owner (design session).

## Context

Every quality number in the project is measured against gold data: the correct main text, field values, supporting quotes and change classes for each corpus page ([ADR 0010](0010-evaluation-driven-development.md)). Labeling by hand is slow; labeling with the same model family the pipeline uses risks shared blind spots that the evaluation cannot detect.

## Decision

- **Claude drafts the gold** following the annotation guidelines (`docs/evaluation/annotation-guidelines.md`). Claude is a different model family from the Gemini-based pipeline, which reduces shared blind spots.
- **Scripts verify** that every gold quote and value exists verbatim (after normalization) in its fixture.
- **The project owner reviews** a stratified ~20% sample — chosen per page type with a fixed random seed — plus every disputed item.
- Each gold item has a status: `draft`, `human-verified` or `disputed`.
- **When a pipeline configuration uses a Claude model, only the `human-verified` subset decides its scores.**
- Gold is versioned together with the corpus.

## Consequences

- About one to two hours of review per corpus version.
- Reported metrics state which gold status they rest on.
- The human-verified subset grows over time into a trustworthy core.

## Alternatives considered

- **The project owner labels everything by hand:** most trustworthy and most educational, but the slowest step of every phase.
- **Claude drafts without review:** fastest, but errors shared by Claude and the pipeline would go unnoticed until real use exposed them.
