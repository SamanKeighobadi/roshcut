# ADR 001 · A provider-independent Edit Plan

**Status** · Accepted in Phase 2.1

## Context

The same change can originate from a user, an analyzer or a multimodal model. A renderer coupled to one provider's reply format would need changes each time the provider changes. Free-form shell commands would also give a proposal far more authority than it needs.

## Decision

Represent edits as versioned data with fixed action types and logical IDs. Keep Pydantic models as the source of truth. Generate a JSON Schema for tools and examples. Check references, geometry, overlap and source bounds in Python. Unknown versions and capabilities must fail explicitly.

## Alternatives and consequences

A free-form script is flexible but hard to audit. A schema-only validator catches shape errors but cannot reliably check relationships between arbitrary regions and actions. Typed models add a dependency and a schema synchronization step. The benefit is one local acceptance path, reproducible inspection and a testable boundary for multiple providers.

The first version covers one source, a fixed frame clock, static rectangles and two layouts. Extending an existing action incompatibly requires a new plan version, compatibility notes and migration tests. Older readers reject new action types.
