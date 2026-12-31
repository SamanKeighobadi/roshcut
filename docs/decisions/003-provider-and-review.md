# ADR 003 · Keep tools and review under host control

**Status** · Proposed for Phases 2.2–2.7

## Context

A hosted model can reason about visible events on modest hardware. Sending full recordings is expensive and can reveal private material. A model can also miss brief events or misunderstand on-screen instructions.

## Proposed decision

Keep analysis, evidence selection, policy checks and rendering local. Use an opt-in provider adapter for approved evidence. Offer a local model for offline constraints. Begin with a mock provider and synthetic fixtures. Authorize a small set of typed tools per job and enforce budgets in the host. Require manual review when privacy, timing or meaning remains uncertain. Recheck full-resolution output after any edit.

## Alternatives and consequences

An entirely local model avoids external data transfer and requires suitable hardware. Hosting the entire pipeline simplifies some deployments but centralizes sensitive data and makes offline use harder. Training a specialized model needs reviewed examples and evaluation infrastructure. Adapters introduce integration work and capability differences. A common plan, bounded tools and provider-specific tests keep those differences out of the renderer.

## Acceptance criteria

Demonstrate offline isolation, bounded calls, rejection of untrusted instructions embedded in media, mask coverage across a zoom, and human escalation when verification fails. Record measured cost and latency before selecting a default provider.
