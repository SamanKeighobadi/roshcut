# ADR 002 · Preserve source coordinates

**Status** · Accepted in Phase 2.1

## Context

A pause near the beginning changes every later output timestamp. A crop can move a visible network label to another part of the output. Attaching decisions to a preview can make redactions stale after a revision.

## Decision

Use half-open integer frame intervals on the normalized 30 fps source clock. Use integer pixel rectangles after orientation and before layout. Resolve edits using Phase 1 spans. Keep source annotations stable and derive each output schedule afresh.

## Alternatives and consequences

Seconds are convenient for transcription. Floating-point comparisons at cuts can assign a frame to two decisions or neither. Output-relative positions simplify drawing but require repeated edits whenever a user changes pacing. Source coordinates require explicit conversion at analysis and display boundaries. The same source mask can then protect multiple copies.

This version does not support retiming, multiple frame rates within a plan or continuous region tracks. Future support requires explicit mapping, sample-alignment tests and privacy coverage checks. See the [time mapping example](../architecture.md#how-a-cut-changes-time).
