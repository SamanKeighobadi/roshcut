# Delivery roadmap

[Phase journal](phases.md) · [Architecture](architecture.md) · [Edit Plan](edit-plan.md) · [Director design](ai-director.md) · [Decisions](decisions/README.md)

## Available

- **Phase 1 · Local CLI.** The pipeline reads a short recording, extracts speech, optionally transcribes Persian, trims quiet intervals, cleans audio and renders a portrait MP4. Review the transcript and framing before publication. A center crop can discard essential parts of a desktop capture.
- **Phase 2.1 · Edit Plan 1.0.** Create plans, import Phase 1 cuts, validate the contract, export JSON Schema and inspect output timing. Run the two example plans without a media file, credentials or model downloads.
- **Phase 2.2 · [Local analysis](analysis.md).** The CPU analyzer reports screen changes, sampled frames, camera estimates, optional OCR, privacy candidates, audio gaps and word timing. The synthetic desktop test covers rotation, a one-frame popup, a moving label and bounded sampling. Coverage remains partial. Human review is required.
- **Phase 2.4 · [Director](director.md).** A bounded loop selects numeric evidence, proposes a camera layout and timed edits, protects sampled privacy candidates and validates the whole plan. The scripted test repairs an overlapping zoom and verifies stopping at the call limit. A real CPU model completed the synthetic example.
- **Phase 2.5 · [Execution](render.md).** Render all eight actions on the inspection schedule. Tests decode synthetic exports to check frame boundaries, protected copies, captions, sound cues and mutes. The tutorial example produces 810 frames. Every render needs human review.
- **Phase 2.6 · [Local review](review.md).** Check moving labels against full-resolution encoded copies and allow one additive revision. A synthetic two-frame exposure appears in both views and clears after correction. Oversized text and ineffective revisions block the candidate. Semantic review and automatic approval remain outside this milestone.
- **Phase 2.7 · [Profiles and corrections](preferences.md).** Use local templates, typed overrides and opt-in learning from two plan revisions. The host resolves settings into Edit Plan 1.1. Tests cover two distinct source layouts, protected edits, provider isolation, deletion and a styled re-render.

## In progress

**Phase 2.3 · [Provider adapters](providers.md).** The mock, local llama.cpp and opt-in OpenAI adapters share one constrained decision format. The same synthetic fixture passed offline tests for all three routes, including simulated HTTP. A real CPU model also produced a validated draft. A live hosted check and a comparison across different scenes remain open.

## Later product work

Explore transcript-based filler and repetition edits, choosing hooks, extracting multiple clips, generating covers and selecting licensed supporting footage. The current single-source format does not express a multi-clip assembly. Evaluate those needs before changing the version.

A later web editor could offer a timeline, manual caption correction, template selection and preview approval. A proposed service stack is a web client, FastAPI, a Redis-backed job queue and isolated render workers. The CLI and local workflow should remain usable independently.

## Next experiment

Compare fresh synthetic scenes on the local model and, when authorized, the hosted adapter. Report latency, actual billing, invalid replies and missed privacy candidates separately. Keep personal recordings out of fixtures.

A proposed local interface could start with a single task. Let an editor compare a baseline and a styled plan, override a preference, see which privacy checks need attention and choose a revision for manual review. Preserve the existing CLI as the execution boundary.
