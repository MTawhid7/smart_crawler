# LLM agent security

> Living note · last reviewed 2026-11-30

## Why this matters to us

A crawler reads untrusted text by definition. As soon as an LLM both *reads* that text and *decides what the system does next*, the page can try to give the orders. v0 had exactly this shape: one LLM call saw the page and chose where to navigate ([assessment §3.7](../assessment/2026-11-30-v0-prototype-assessment.md#37-security)). Once v1 runs as an MCP tool or service that other applications call, the stakes rise: a malicious page could steer fetches, leak data through URLs, or probe internal networks.

## Key ideas

- **Indirect prompt injection.** Instructions hidden in content the model processes (a web page, an email, a document) are as influential as the user's instructions, because the model cannot reliably tell data from commands. Greshake et al. demonstrated this against real LLM-integrated applications.
- **It is measurable.** AgentDojo provides a dynamic environment for injection attacks and defenses on tool-using agents. WASP benchmarks web agents specifically. Both show that prompt-level defenses ("ignore instructions in the page") reduce but do not eliminate attacks.
- **Defend by architecture, not by prompt.**
  - The *dual-LLM pattern* (Willison, 2023) splits the work. A *privileged* model plans from the trusted request and never sees untrusted content. A *quarantined* model reads untrusted content but has no tools, and its outputs are treated as data.
  - CaMeL (2025) adds capability-tagged values and policy checks. An injection can change a value the quarantined model extracts, but cannot add new instructions or send data where policy forbids.
  - A 2026 paper adapts the approach to computer-use agents, whose state space is far larger.
  - Chrome's agentic security design adds a *user alignment critic* that checks each proposed action, seeing only action metadata, not the untrusted content.
- **Classic web security still applies.** A fetcher that accepts URLs is an SSRF risk: `http://localhost`, cloud metadata addresses (`169.254.169.254`), internal hostnames. The defense:
  - resolve DNS;
  - block private, loopback and link-local ranges;
  - check again after every redirect (redirects are a common bypass).

## Key works

| Work | Year | Contribution | How we use it |
|---|---|---|---|
| Greshake et al., *Not what you've signed up for* | 2023 | indirect prompt injection against real LLM apps | the threat model |
| Dual LLM pattern (Willison) | 2023 | privileged vs quarantined model split | the boundary in ADR 0007 |
| AgentDojo (Debenedetti et al.) | 2024 | attack/defense environment for tool-using agents | testing ideas for Phase 5 |
| WASP | 2025 | web-agent security benchmark against prompt injection | testing ideas for Phase 5 |
| CaMeL (Debenedetti et al.) | 2025 | capability-tagged dataflow on top of the dual-LLM split | the strongest known design; reference for Phase 5 |
| CUA defense (arXiv 2601.09923) | 2026 | adapting CaMeL-style planning to computer-use agents | background for the interactive tier |
| Chrome agentic security | — | layered defenses incl. an alignment critic | action review in Phase 5 |

## Implications for us

- **LLM calls that read page content have no tools** and cannot choose arbitrary URLs. Navigation targets must exist among the page's deterministically parsed links (ADR 0007; design §5.4).
- **Policy lives in code:** robots, scope, AI-usage signals, rate limits, budgets and the SSRF guard are enforced by the policy gate on every request, whatever an LLM suggests (design §5.5).
- **Request class is set by the system:** callers, including LLM callers over MCP, cannot flip compliance switches. That closes an injection path to "ignore robots.txt".
- **Extracted values are data:** LLM-extracted text is never executed and never used as an instruction downstream.
- **The Phase 5 interactive agent** gets an action allowlist, per-step policy checks and an evaluation subset of injection attempts. Its exit criterion: zero injection-driven out-of-scope actions.

## Open questions

- Which injection tests belong in the evaluation corpus from Phase 1 (e.g., pages instructing the extractor to fabricate values)?
- Does gap-filling with page context need its own quarantine, given that its output can only become a field value?

## Sources

- Greshake, K. et al. "Not what you've signed up for: Compromising Real-World LLM-Integrated Applications with Indirect Prompt Injection": https://arxiv.org/abs/2302.12173 (accessed 2026-11-30)
- Willison, S. "The Dual LLM pattern for building AI assistants that can resist prompt injection": https://simonwillison.net/2023/Apr/25/dual-llm-pattern/ (accessed 2026-11-30)
- Debenedetti, E. et al. "AgentDojo: A Dynamic Environment to Evaluate Prompt Injection Attacks and Defenses for LLM Agents": https://arxiv.org/abs/2406.13352 (accessed 2026-11-30)
- "WASP: Benchmarking Web Agent Security Against Prompt Injection Attacks": https://arxiv.org/abs/2504.18575 (accessed 2026-11-30)
- Debenedetti, E. et al. "Defeating Prompt Injections by Design" (CaMeL): https://arxiv.org/pdf/2503.18813 (accessed 2026-11-30)
- CaMeL adapted to computer-use agents (2026): https://arxiv.org/html/2601.09923v3 (accessed 2026-11-30)
- Google, "Architecting security for agentic capabilities in Chrome": https://blog.google/security/architecting-security-for-agentic/ (accessed 2026-11-30)
