# 009 · Resolve optional profiles into a versioned plan

**Status** · Accepted for Phase 2.7

[System map](../architecture.md#local-preferences) · [Profile guide](../preferences.md) · [Original plan boundary](001-plan-boundary.md)

## Context

The same author may prefer left-aligned presenters and slower zooms across tutorials. Screen coordinates, private labels and pauses vary from one source to the next. Replaying a mutable profile during rendering could change an already reviewed edit.

## Decision

Use an explicit, typed local file for reusable choices. Resolve individual fields from the template, stored settings and job overrides. Apply them locally after the provider returns a valid proposal. Preserve source regions and all blur and mute actions. Only a fresh Director draft can reduce pause trimming. Validate the entire result again.

Keep Edit Plan 1.0 and its schema intact. Version 1.1 adds a required style object for the palette, font selection, camera alignment and zoom ramp. Existing fields hold scale, shape, caption mode and audio cleanup. Pacing becomes concrete cuts. Old readers reject 1.1. New readers render both versions. The reviewer preserves the version and uses the compositor's crop calculation for verification.

A comparison between two explicitly selected plans proposes a small set of portable changes. Only an explicit save writes those fields. No content or profile data enters a provider request through this feature.

## Alternatives considered

- A global automatically loaded profile would let one project's defaults affect unrelated jobs.
- A separate style file at render time could drift between preview and export.
- Inferring preferences from every edit could turn one privacy fix into an inappropriate default for a different source.

## Consequences

The edited plan survives profile deletion. It still requires the source, any word times and the selected local font. Profiles cannot edit privacy policy or guarantee that a crop looks good. A changed zoom can reveal previously unnoticed content, so each new plan requires review. A language brief remains a model input. Typed overrides enforce exact operator choices.
