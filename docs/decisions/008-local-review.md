# 008 · Review the encoded file with a bounded local correction

**Status** · Accepted for Phase 2.6

[System map](../architecture.md) · [Review guide](../review.md) · [Earlier review proposal](003-provider-and-review.md)

## Context

A correct encoder can reproduce an incorrect mask exactly. A moving label can cross a rectangle between observations. In a split layout it can also appear twice. Sending a failed preview to a model for inspection would expose the very data under review.

## Decision

Run an explicit local review job. Keep source patches in memory. Use the same FFmpeg clock and viewport as the executor. Check source containment and compare projected detail in the encoded copies separately. Render each attempt at the requested resolution. Preserve the plan, hashes, numeric findings and warnings for every attempt. Keep the candidate private and discard failing previews when the job ends.

Allow at most one additive correction to the original plan. Apply only host-generated blur actions to consecutive gaps, then validate, render and measure again. A repair cannot delete actions, change text, alter cuts or move the camera. Leave uncertain matches, text wording and composition choices to a person.

## Alternatives considered

- Reviewing only the plan misses leaks introduced by compositing and compression.
- A low-resolution preview can hide readable details. Full-resolution checks cost more CPU time and disk space.
- A hosted visual reviewer would require a separate disclosure decision and a justified evaluation of accuracy.
- Repeating automatic revisions could progressively hide useful controls. A second failed check stops the job.

## Consequences

The same matched patches remain comparable because every correction preserves timing and layout. The technique depends on an existing mask, a stable midpoint template and measurable contrast. It cannot certify privacy, editorial meaning or audio safety. Human review is required even if there are no findings. A later semantic reviewer must preserve these controls.
