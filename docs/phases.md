# RoshCut phase journal

[System map](architecture.md) · [Roadmap](roadmap.md) · [Architecture decisions](decisions/README.md)

Read this journal in order to see why each component exists. The roadmap tracks delivery status. Each entry here records a problem, the interface introduced to solve it, evidence and the remaining gap. Examples use synthetic inputs. Private experiments are described without recordings, transcripts, screen text or identifiers.

## Phase 1 · Local editing

A presenter wants a vertical clip with fewer pauses and timed Persian words. The [local CLI](../README.md#preview-a-clip) extracts mono audio, optionally recognizes speech and uses one list of kept spans for audio, video and captions. This keeps edits synchronized on a 30 fps clock. A corrected word file avoids another transcription.

[Timeline tests](../tests/test_timeline.py) cover silence and word boundaries. A centered crop works for a presenter. A desktop tutorial exposed a different need. The presenter, control and private label may occupy three different parts of the frame. The first custom tutorial used human choices for framing, zoom and masking.

## Phase 2.1 · Write down the edit

A custom script made those choices difficult to inspect. [Edit Plan 1.0](edit-plan.md) names the source, layout, regions and eight timed actions. The validator rejects conflicting intervals. The scheduler removes cuts once and projects every other action into output time. A human or a model can propose the same document. See [decisions 001 and 002](decisions/README.md).

The [tutorial plan](../examples/plans/tutorial.json) keeps 810 of 900 frames. Inspection needs no recording. The plan cannot establish what appears in the pixels, which motivated analysis.

## Phase 2.2 · Measure the source

The [analyzer](analysis.md) scans low-resolution frames, selects detailed samples, checks audio and optionally runs local OCR. It writes observations separately from editing choices. Only the operator can decide which evidence to send elsewhere. [Decision 004](decisions/004-local-analysis.md) explains the sampling budget.

[Synthetic desktop tests](../tests/test_analysis.py) cover rotation, a short popup and motion. A skipped frame can still expose a label. A candidate is evidence for an edit and needs verification.

## Phase 2.3 · Connect a model

[Adapters](providers.md) separate the editing protocol from the provider. A mock, a local llama.cpp server and an opt-in hosted route can choose actions from a finite list. The host supplies coordinates and validates the result. [Decision 005](decisions/005-provider-boundary.md) records transfer permissions.

[Tests](../tests/test_providers.py) simulate HTTP failures, malformed choices and the offline round trip. A real CPU model produced a draft. Live hosted billing and cross-scene comparisons remain open. A single exchange depends on the operator selecting the right interval.

## Phase 2.4 · Plan more than one edit

The [Director](director.md) builds a catalog from numeric observations, requests evidence under a call limit and can correct rejected choices. The host retains mandatory masks when optional choices are skipped. The result is a draft with a private trace. [Decision 006](decisions/006-director-loop.md) defines the stopping rules.

[Scripted tests](../tests/test_director.py) reject overlapping zooms, accept a corrected plan and stop at the request limit. The Director has no access to the actual frame pixels through this loop. A valid proposal still needs a renderer.

## Phase 2.5 · Execute the schedule

The [executor](render.md) turns an explicit plan and recording into an MP4, a manifest, the resolved plan and optional subtitles. All views are derived from the same masked source frame. Mutes are enforced again after cues. [Decision 007](decisions/007-plan-execution.md) explains the order.

The 27-second synthetic tutorial exercises all eight actions. [Render tests](../tests/test_render.py) inspect encoded frames and audio. On a private tutorial, a static mask fit the resting panel but missed its entrance. A human adjusted the transition masks, headings and framing. This exposed the need to inspect both ends of a moving label and every copy in the encoded result.

## Phase 2.6 · Review the encoded result

The [reviewer](review.md) uses local computer vision to track small masked regions, compares source detail with the encoded copies and records exact findings. It may add masks once. The host validates the changed plan, renders again and rechecks the same evidence. Layout and text checks use deterministic geometry. [Decision 008](decisions/008-local-review.md) explains why automatic publication stays disabled.

The [reproduction](review.md#reproduce-a-two-frame-leak) deliberately leaves two frames exposed during a zoom. The reviewer finds them on the screen and camera, adds one mask and measures the revised MP4. [Tests](../tests/test_review.py) also hold an overflowing caption and an ineffective repair. A static area, partial crop, changed text or missing mask can escape tracking. Human inspection remains essential.

A private screen-recording exercise exposed a distinction between detail and meaning. The reviewer added two transition masks to an unchanged Director draft. On the second encode the matched screen patches no longer triggered the contrast check. Some controls shared the same row as the sensitive label, so a detail warning alone could not establish that private text was readable. A separate human-edited version used wider transition masks, headings and revised framing. Larger regions still needed manual inspection.

## Next question

How should an editor save preferences for pacing or framing without weakening mandatory masks? Phase 2.7 will explore inspectable, opt-in profiles. No preferences are saved by the reviewer.
