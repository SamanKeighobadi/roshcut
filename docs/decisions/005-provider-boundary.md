# 005 · Bind model choices to host-selected regions

**Status** · Accepted for the Phase 2.3 adapter interface

[System map](../architecture.md) · [Provider guide](../providers.md) · [Local analysis](004-local-analysis.md) · [Proposed review policy](003-provider-and-review.md)

## Context

The local analyzer can return thousands of OCR boxes, optional screenshots and private transcripts. A model needs only a small portion of this information to suggest a region edit. A provider can reject an unsupported schema or return malformed data. A local model can also misunderstand a prompt.

## Decision

Use an in-process mock by default. Allow an explicit local llama.cpp server and an opt-in OpenAI adapter. Normalize the two HTTP requests around Chat Completions with a small schema. Supply the model with synthetic region IDs, typed observations and one operator-selected interval. Require a separate image selection for real reports and separate permission for image transfer to OpenAI.

The model returns one constrained choice per ID. The host owns the source, timing, coordinates, action types and file paths. It builds and validates a version 1.0 plan locally. Every candidate requires human review. Keep rejection terminal for this single attempt. The caller must explicitly start any further request.

## Alternatives considered

- Sending the entire report would couple the wire format to the analyzer and expose unnecessary text, images and paths.
- Generating every field of a full plan would give the model control of already measured values and require broader provider support for JSON Schema. Constrained choices keep the initial integration test small enough for a CPU model.
- Automatic fallback from local inference to a hosted model would cross a data boundary after an operational failure. Explicit selection makes the operator responsible for that decision.

## Consequences

The adapters support one narrowly scoped proposal per call. They cannot choose a timeline, invoke tools, schedule revisions or determine whether the recording is safe to publish. The mock provides reproducible decisions without measuring intelligence. The synthetic and real local checks exercise the contract. Hosted service behavior and cost still require an authorized live test. The broader review policy in decision 003 remains proposed.
