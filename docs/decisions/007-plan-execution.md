# 007 · Execute the shared schedule locally and mask before copying

**Status** · Accepted for Phase 2.5

[System map](../architecture.md) · [Rendering guide](../render.md) · [Time and space](002-time-and-space.md)

## Context

A validated plan can still fail when an editor binds it to the wrong recording or independently converts frame intervals to audio seconds. A corner camera can overlap the screen. Blurring only the displayed desktop leaves other copies unprotected. A mute applied before a sound cue can also leave audible content.

## Decision

Bind local media through an explicit CLI command. Validate the plan and the oriented dimensions, normalized clock and optional expected source digest. Use the inspection schedule for every track. Decode original-resolution frames and apply all active source masks before deriving either view. Share one crop transform between the screen and its outlines. Maintain one caption timeline for visible text and the SRT.

Use exact 1,600-sample output frame intervals. Protect muted source audio before speech processing, mix known local effects and mute the final PCM again. Keep the Phase 1 encoder and reuse its verification path. Stage results privately and retain the resolved plan and schedule. Require human review before distribution.

## Alternatives considered

- Separate FFmpeg time expressions for each effect would duplicate the schedule and make rounding around cuts harder to check.
- Applying masks after resizing would require projecting them independently through all screen, zoom and camera transforms.
- Running a model to fill missing subtitles or choose a replacement layout during rendering would introduce unreviewed changes and extra dependencies.

## Consequences

Full-resolution CPU compositing and temporary PCM require time and disk space. Silent sources require a duration check before allocating a track. A hash binds bytes only when the operator supplies a trusted expected value. Masks are static over their requested intervals. A moving label can appear outside a sampled rectangle even when the renderer follows the plan exactly. Cover transitions explicitly and check the encoded output. Automated review is a separate stage.
