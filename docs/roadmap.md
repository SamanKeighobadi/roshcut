# Delivery roadmap

[Architecture](architecture.md) · [Edit Plan](edit-plan.md) · [Director design](ai-director.md) · [Decisions](decisions/README.md)

## Available

- **Phase 1 · Local CLI.** The pipeline reads a short recording, extracts speech, optionally transcribes Persian, trims quiet intervals, cleans audio and renders a portrait MP4. Review the transcript and framing before publication. A center crop can discard essential parts of a desktop capture.
- **Phase 2.1 · Edit Plan 1.0.** Create plans, import Phase 1 cuts, validate the contract, export JSON Schema and inspect output timing. Run the two example plans without a media file, credentials or model downloads. The renderer does not yet consume a plan.
- **Phase 2.2 · [Local analysis](analysis.md).** The CPU analyzer reports screen changes, sampled frames, camera estimates, optional OCR, privacy candidates, audio gaps and word timing. The synthetic desktop test covers rotation, a one-frame popup, a moving label and bounded sampling. Coverage remains partial. Human review is required.

## Planned stages

| Phase | Deliverable | Evidence needed to call it complete |
| --- | --- | --- |
| 2.3 · Provider adapters | A common multimodal interface, mock provider, first hosted adapter and a local option | The same fixture passes local validation through each supported adapter. Offline jobs make no remote calls. Compare latency, cost and error rates. |
| 2.4 · Director | Host-controlled tool calling and a candidate plan | A scripted provider requests more evidence, corrects an invalid proposal and stops on a budget limit. Screen text cannot change host policy. |
| 2.5 · Execution | Render a validated plan using the shared timeline | Match event boundaries and output frame counts. Verify crop, facecam, masks, caption overrides, mutes and cue timing. Fail explicitly on unavailable features. |
| 2.6 · Review | Bounded preview, revision and export checks | A deliberate privacy leak or clipped caption blocks automatic release. Recheck full-resolution masks after a revision. |
| 2.7 · Preferences | Opt-in profiles, repeatable templates and corrections | Explicit instructions override defaults. Privacy remains enforced. Users can inspect and remove stored preferences. |

## Later product work

Explore transcript-based filler and repetition edits, choosing hooks, extracting multiple clips, generating covers and selecting licensed supporting footage. The current single-source format does not express a multi-clip assembly. Evaluate those needs before changing the version.

A later web editor could offer a timeline, manual caption correction, template selection and preview approval. A proposed service stack is a web client, FastAPI, a Redis-backed job queue and isolated render workers. The CLI and local workflow should remain usable independently.

## Next experiment

Start Phase 2.3 with a mock provider and the synthetic desktop fixture. Give the adapter a minimal, explicitly selected observation set. Verify offline operation, reject malformed responses through the existing validator and measure request size. Establish the privacy boundary before enabling a hosted adapter. Continue comparing sample coverage against manually annotated layouts and keep personal recordings out of fixtures.
