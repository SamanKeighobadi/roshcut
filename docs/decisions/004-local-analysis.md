# 004 · Collect local observations before asking for decisions

**Status** · Accepted for Phase 2.2

[System map](../architecture.md) · [Analysis guide](../analysis.md) · [Time and space](002-time-and-space.md)

## Context

A tutorial can contain a tiny network label, a persistent corner camera and a brief change of state. Sending a recording to a model for initial discovery would expose raw content and make a repeated measurement depend on a provider. Periodic thumbnails alone can miss short interactions. Checking every full-resolution frame with OCR is expensive on a CPU.

## Decision

Use an independent local command. Scan the full normalized video at low resolution, then select a bounded set of frames for more expensive analysis. Preserve frame IDs, selection reasons, geometry and the meaning of each score. Use FFmpeg for the source clock and OpenCV for image changes and face localization. Use an optional Tesseract subprocess with locally installed language data. Keep OpenCV out of the base editing and plan validation dependencies.

Reuse original word timestamps and PCM extraction. Require a local model directory for new transcription in this command. Allow video-only observations. Write a separate report that omits recognized values and screenshots by default. Every result requires human review. Keep instructions from a transcript or screen outside the host control path.

## Alternatives considered

- **Uniform samples only** cost less to locate but can skip a one-frame popup between samples.
- **OCR on every frame** gives denser measurements but spends most of its time re-reading unchanged desktop content. It can still miss a private label.
- **Immediate plan generation** would mix observations, creative choices and permission to execute. The separate report lets an editor compare different proposals against the same source.
- **Hosted vision as a first pass** could provide semantic interpretations while introducing a remote data boundary before sensitive locations have been reviewed.

## Consequences

The source is decoded twice. Sampled OCR cannot certify privacy, and repeated face detections cannot establish identity or continuous tracking. Keep private artifacts local. Future provider adapters need their own approved input selection and redaction policy. Passing this report directly to a hosted model is outside this decision. The Edit Plan schema and renderer remain unchanged.
