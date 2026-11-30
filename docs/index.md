# Smart Crawler documentation

Smart Crawler is being rebuilt as a reusable acquisition layer for LLM applications: it finds, fetches, extracts and verifies information from the web and returns it with full provenance, and it keeps working — with lower quality, never silently — when no LLM is available. These docs explain what it does, how it works, and **why** it is built this way.

## Map

| Folder | What you'll find |
|---|---|
| [assessment/](assessment/2026-11-30-v0-prototype-assessment.md) | the critical review of the v0 prototype that motivated the rebuild |
| [design/](design/2026-11-30-v1-platform-design.md) | the approved v1 platform design: goals, architecture, data contracts, strategy |
| [decisions/](decisions/README.md) | architecture decision records (ADRs): each decision, its alternatives and consequences |
| [research/](research/README.md) | living notes on the research, standards and tools behind the design |
| [concepts/](concepts/README.md) | explanations of how the system works (written alongside the code), and the [glossary](concepts/glossary.md) |
| [evaluation/](evaluation/README.md) | how quality is measured: methodology, annotation guidelines, corpus |
| [roadmap.md](roadmap.md) | the phases, their status and exit criteria |
| [plans/](plans/README.md) | implementation plans, one per phase |
| [guides/](guides/README.md) | task-oriented how-tos (from Phase 1) |
| [reference/](reference/README.md) | API, CLI, configuration and schemas (from Phase 1) |
| [journal/](journal/README.md) | dated lessons learned |

## Reading paths

**New to the project?**
1. The repository [README](../README.md)
2. The [v0 assessment](assessment/2026-11-30-v0-prototype-assessment.md) — where the project started and what was wrong with it
3. The [v1 design](design/2026-11-30-v1-platform-design.md) — where it is going
4. The [glossary](concepts/glossary.md) — the vocabulary

**Working on the code?**
1. The [v1 design](design/2026-11-30-v1-platform-design.md), especially §5 (architecture) and §5.4 (data contracts)
2. The [ADRs](decisions/README.md) for the decisions you must respect
3. The [concept docs](concepts/README.md) for the parts already built
4. The [roadmap](roadmap.md) and the current phase's [plan](plans/README.md)

**Here to learn the field?**
1. The [research notes](research/README.md), in their suggested reading order
2. The [evaluation methodology](evaluation/methodology.md) — how claims are tested
3. The [journal](journal/README.md) — what the project learned along the way
