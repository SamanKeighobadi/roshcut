# Review an Edit Plan locally

[Phase journal](phases.md) · [Architecture](architecture.md) · [Render guide](render.md) · [Decision 008](decisions/008-local-review.md)

Phase 2.6 checks whether a previously masked label moves beyond its box and whether high-contrast detail survives in each encoded copy. It can add transition masks and try once more. This is a deterministic computer vision workflow. It uses no language model, provider credentials, OCR or network connection.

## Reproduce a two-frame leak

After the [base installation](../README.md#install-on-ubuntu-or-debian), run the following from the repository root with fresh output paths.

```bash
python -m pip install -e '.[vision]'
python examples/review/generate.py
roshcut review popup.mkv --plan examples/review/popup.json -o check.roshcut
cat check.roshcut/review.json
```

The [generator](../examples/review/generate.py) draws a synthetic label for 18 frames. The [plan](../examples/review/popup.json) removes three leading frames. The main view zooms while a circular camera shows the same area. Source frames 6 and 7 place the label below its resting box. They become output frames 3 and 4.

| Evidence | First attempt | Revised attempt |
| --- | --- | --- |
| Source coverage | Gap on [6, 8) | One extra blur covers the movement |
| Screen and camera | Residual detail on [3, 5) in each view | 18 attenuated patches per view |
| Result | Discard preview | Keep a 27-frame candidate for manual review |

Compare `revision-0.plan.json` with `revision-1.plan.json` and inspect `candidate.roshcut/video.mp4`. Intervals include their first frame and exclude their last. Run the same command with `--max-revisions 0 -o held.roshcut` to reproduce a blocked result with exit code 3 and no retained video.

## Review a real recording

Use the original recording and the plan made for it. Supply the same word file and font used for rendering. Omit the word file when captions are off.

```bash
roshcut review clip.mp4 --plan draft.roshcut/draft.plan.json \\
  --words preview.roshcut/words.json -o inspection.roshcut
```

The default output is `clip.review.roshcut/`. Supply `--source-sha256` with a trusted digest to bind the job to a specific recording. A reviewed candidate already has the requested output resolution. Any later change to source, text, font, timing, layout or encoding requires a fresh review.

| Exit | Result | What to do |
| --- | --- | --- |
| 0 | `manual_review` | Read warnings and check the private candidate at full size. No automatic approval. |
| 3 | `blocked` | Inspect the findings and revise a copy of the plan. No candidate survives. |
| 1 | Input or execution error | Check the supplied files, dependencies and output path. |
| 2 | Invalid CLI arguments | Check `roshcut review --help`. |

A new directory contains a private `review.json`, resolved revision plans and at most one candidate directory with the [standard render artifacts](render.md#from-draft-to-mp4). Each attempt records a SHA-256 digest of its plan and, when encoded, the MP4. The report also identifies the source and any supplied word and font files by digest. These identifiers support comparison. They do not authenticate the reviewer. Report IDs, plans, subtitles and media can contain private information. Keep the whole directory local.

## How to read findings

- `mask_gap` means a tracked patch was outside every individual active source mask. The source and output intervals identify where to step through the video. A union of adjacent rectangles can trigger a conservative finding.
- `residual_detail` means a visible encoded patch retained contrast aligned with the source. It can come from the screen, the camera or an overlay. This signal cannot determine whether a person can read a name.
- `text_overflow` blocks a title or caption that fails the renderer's fit check. The reviewer keeps the original wording. Shorten it or split the action in a new revision. For generated plain phrases the action ID may be unavailable.
- `possible_duplicate_camera` warns that the declared screen contains the entire camera rectangle. `zoom_target_cropped` warns that the peak viewport clips its target. These warnings leave the framing unchanged.
- `tracking_incomplete` or `no_patch_evidence` requires extra attention. Check each action's `tracking` record. It shows unsupported dimensions, budget skips, low contrast or matched frame counts. Unmatched source intervals can include frames where the panel was absent. They may also hide a missed detection.

## Algorithm and bounds

1. Validate Edit Plan 1.0 or 1.1 and preflight explicit display text. A review accepts up to 9,000 normalized frames and a source area up to 3,840 × 2,160 pixels. The executor checks media and the shared schedule. Each attempt renders a full-resolution preview into private temporary storage.
2. Use each surviving blur's midpoint as its reference. Consider up to eight labels, each 12–512 pixels wide and 8–96 high. Include six frames on either side, with at most 360 frames per window and 600 summed across windows. Large transition masks can still protect a match even when excluded as tracking references.
3. Select up to two high-detail grayscale patches per reference, each at most 96 × 32. Search within 160 horizontal and 200 vertical pixels using normalized template correlation of at least 0.75. Skip cut frames. Keep the pixels in memory. Newly introduced private items without a matching blur are outside this check.
4. Project the matched patch through the actual zoom and camera transforms. Decode the MP4 over at most 64 grouped windows. For a fully visible, sufficiently large patch, compare the high-frequency component of source and output. A retained contrast coefficient of 0.18 or more triggers a finding. These thresholds are heuristics. The `patches` counts are per patch and view. Partial, uncertain and off-screen samples are separate from measured attenuation.
5. For consecutive gaps, translate the original box along the observed path. Add four pixels of spatial margin and one frame at each end, clipped to source bounds. Add at most 16 new blur actions with radius at least 16. Revalidate the entire plan and recheck the same matches on a new encode. Existing actions remain intact.
6. Stop on text overflow, residual detail without a geometric repair, exhausted budget or plan limits. The only possible retained media is a candidate for human review. Failed encodes and unresolved previews are removed on normal job exit.

## Reviewing styled plans

The [profile command](preferences.md) records presentation choices in the plan. Review uses the same camera placement and zoom ramp as the renderer. The automatic revision retains those choices. A change to a profile on disk has no effect on a pending review. Apply the profile to a new plan to test a different presentation.

## Human review checklist

Inspect both ends of each motion and all duplicate views, including partial crops. Look for text introduced by captions, titles and the SRT. Listen for private speech and abrupt cuts. Verify framing, spelling, reading speed and the meaning of the edit. The reviewer cannot infer intent, track arbitrary deformations, certify audio redaction or discover all unmarked content. A quiet report is no guarantee of privacy.
