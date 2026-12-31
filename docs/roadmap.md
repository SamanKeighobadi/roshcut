# Delivery roadmap

[Architecture](architecture.md) · [Edit Plan](edit-plan.md) · [Director design](ai-director.md) · [Decisions](decisions/README.md)

## Available

- **Phase 1 · Local CLI.** The pipeline reads a short recording, extracts speech, optionally transcribes Persian, trims quiet intervals, cleans audio and renders a portrait MP4. Review the transcript and framing before publication. A center crop can discard essential parts of a desktop capture.
- **Phase 2.1 · Edit Plan 1.0.** Create plans, import Phase 1 cuts, validate the contract, export JSON Schema and inspect output timing. Run the two example plans without a media file, credentials or model downloads. The renderer does not yet consume a plan.
- **Phase 2.2 · [Local analysis](analysis.md).** The CPU analyzer reports screen changes, sampled frames, camera estimates, optional OCR, privacy candidates, audio gaps and word timing. The synthetic desktop test covers rotation, a one-frame popup, a moving label and bounded sampling. Coverage remains partial. Human review is required.
- **Phase 2.4 · [Director](director.md).** A bounded loop selects numeric evidence, proposes a camera layout and timed edits, protects sampled privacy candidates and validates the whole plan. The scripted test repairs an overlapping zoom and verifies stopping at the call limit. A real CPU model completed the synthetic example. Rendering and visual review remain open.

## In progress

**Phase 2.3 · [Provider adapters](providers.md).** The mock, local llama.cpp and opt-in OpenAI adapters share one constrained decision format. The same synthetic fixture passed offline tests for all three routes, including simulated HTTP. A real CPU model also produced a validated draft. A live hosted check and a comparison across different scenes remain open.

## Planned stages

| Phase | Deliverable | Evidence needed to call it complete |
| --- | --- | --- |
| 2.5 · Execution | Render a validated plan using the shared timeline | Match event boundaries and output frame counts. Verify crop, facecam, masks, caption overrides, mutes and cue timing. Fail explicitly on unavailable features. |
| 2.6 · Review | Bounded preview, revision and export checks | A deliberate privacy leak or clipped caption blocks automatic release. Recheck full-resolution masks after a revision. |
| 2.7 · Preferences | Opt-in profiles, repeatable templates and corrections | Explicit instructions override defaults. Privacy remains enforced. Users can inspect and remove stored preferences. |

## Later product work

Explore transcript-based filler and repetition edits, choosing hooks, extracting multiple clips, generating covers and selecting licensed supporting footage. The current single-source format does not express a multi-clip assembly. Evaluate those needs before changing the version.

A later web editor could offer a timeline, manual caption correction, template selection and preview approval. A proposed service stack is a web client, FastAPI, a Redis-backed job queue and isolated render workers. The CLI and local workflow should remain usable independently.

## Next experiment

Compare fresh synthetic scenes on the local model and, when authorized, the hosted adapter. Report latency, actual billing, invalid replies and missed privacy candidates separately. Keep personal recordings out of fixtures. For Phase 2.5, render the synthetic Director draft using the shared schedule. Check frame counts after cuts and confirm that the moving label stays covered on the screen and in every copy during zooms.
