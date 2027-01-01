# Render an Edit Plan

[Architecture](architecture.md) · [Plan reference](edit-plan.md) · [Director guide](director.md) · [Decision 007](decisions/007-plan-execution.md)

The local renderer accepts Edit Plan 1.0 and [1.1](edit-plan.md#style-and-compatibility). It uses FFmpeg, Pillow and NumPy from the [base installation](../README.md#install-on-ubuntu-or-debian). Rendering makes no provider requests, loads no speech model and downloads no assets. The original video, approved plan and any source word timestamps are separate explicit inputs.

## From draft to MP4

Review the draft and inspect its output clock before rendering. Keep the original draft and save any adjustments in a separate plan. This example assumes a Director job called `draft.roshcut`, an original recording called `clip.mp4` and an existing transcript.

```bash
roshcut plan validate draft.roshcut/draft.plan.json
roshcut plan inspect draft.roshcut/draft.plan.json
roshcut render clip.mp4 --plan draft.roshcut/draft.plan.json \
  --words preview.roshcut/words.json -o final.roshcut
```

Open `final.roshcut/video.mp4`. Watch every edit at normal speed and step through the privacy-sensitive transitions at full resolution. The command creates a new directory and refuses to overwrite a previous result. Without `-o`, `clip.mp4` produces `clip.render.roshcut/`.

| File | Purpose |
| --- | --- |
| `video.mp4` | Portrait H.264 video at 30 fps with mono AAC at 48 kHz. |
| `executed.plan.json` | Validated plan with defaults resolved, preserving the original source clock. |
| `render.json` | Source SHA-256, logical ID, decoded frame count, audio availability, output settings, review flag and the exact schedule. |
| `captions.srt` | Edited subtitle groups with overrides. Omitted when captions are off. |

Plan and manifest files reveal editorial and source metadata. Keep the directory private. The executor stages work beside the destination, checks the encoded streams and moves completed artifacts into place together. Input or rendering errors return status 1. Argument errors return 2.

## Run a reproducible example without a recording

Generate a synthetic 30-second source for the [tutorial plan](../examples/plans/tutorial.json). Use a new working directory or choose fresh paths. The test pattern exercises coordinates and timing without including personal data. It has no actual camera or network panel.

```bash
ffmpeg -v error -n -f lavfi -i testsrc2=size=1280x720:rate=30:duration=30 \
  -f lavfi -i sine=frequency=250:sample_rate=48000:duration=30 \
  -c:v libx264 -preset ultrafast -c:a pcm_s16le demo.mkv
roshcut render demo.mkv --plan examples/plans/tutorial.json \
  --source-id offline_demo -o tutorial-render.roshcut
```

The plan exercises all eight commands and leaves **810 frames, or 27 seconds**. It contains an explicit caption, so a word file is optional for this demonstration. Only that phrase appears without a transcript. For a faster check, run `pytest -q tests/test_render.py` with the development dependencies.

## Input and clock checks

- The plan sets both output dimensions, the caption mode, layout and speech cleanup. The CLI accepts `--preset veryfast`, `fast` or `medium` for H.264 encoding. Use `--font` for an installed font file with appropriate script coverage. It takes precedence over the plan font. Use the same override during review.
- The executor verifies dimensions after right-angle display rotation and uses the first non-cover video stream. The plan describes the FFmpeg-normalized 30 fps source. Variable frame rate inputs use this same clock.
- For audio, the first track is aligned to zero and converted to mono 48 kHz PCM. The plan frame count must equal the rounded PCM length divided by 1,600. Missing video frames fail. Up to seven extra normalized video frames beyond the audio clock are discarded and the measured count is recorded.
- For video-only inputs the normalized frame count must match exactly. A silent track carries any requested effects. The executor checks the duration before allocating silence.
- An optional `--source-id` checks the logical name against the plan. Two recordings can share dimensions, duration and a name. To bind a job to a specific recording, pass `--source-sha256` with a trusted digest saved when selecting the original. The executor hashes the input before and after rendering. A plan alone cannot authenticate file identity.
- Use `--words` with timestamps from the original recording. For `word` and `plain` the command requires either this file or at least one surviving caption override. A plan with `captions` set to `off` rejects a word file.

## How actions are applied

The [executor](../roshcut/planning/executor.py) calls the same scheduler as `plan inspect`. A kept span maps source frame `n` to `offset + n - first`. Only surviving intervals reach the compositor and mixer. A removed action remains in `schedule.fully_cut`. Each interval includes its start and excludes its stop. A zoom or sound crossing a cut continues on the edited clock.

| Command | Behavior |
| --- | --- |
| `cut` | Drop video and matching PCM together. Fade up to 10 ms inside each retained side of the join. |
| `blur` | Gaussian blur inside the exact source rectangle, before producing the screen or any camera copy. The radius is in original pixels. |
| `zoom` | Ease into and out of the specified scale over up to six output frames per side by default. A 1.1 style can change the ramp. Pan toward the target center while constraining the viewport to the available source. |
| `highlight` | Clip the rectangle to the current viewport and project the visible part through the same transform as the screen. A region outside a particular crop has no visible outline. |
| `title` | Fit a heading at the top. Excessively long text that cannot fit fails the render. |
| `caption` | Replace regular caption groups during the interval in both the burned track and SRT. Split words at the boundary when only part of a word is overridden. Audio stays unchanged. |
| `sfx` | Generate a deterministic click, pop, whoosh or thump at the first surviving sample. Apply the specified gain and stop at the cue's natural end or the surviving interval end, whichever comes first. |
| `mute` | Silence the matching PCM before cleanup and again after effects. Lossy AAC can introduce small boundary transients. Verify sensitive audio with extra timing margin. |

The [compositor](../roshcut/planning/composite.py) fills a center crop or fits the declared screen above a separate circular or rectangular camera. The two-panel layout uses a dark gradient, a voice meter derived from the edited mix and a right-to-left progress track. If the declared screen already contains the presenter, that inset will remain visible. Review the screen bounds to avoid duplicating a baked-in webcam. A zoom or highlight completely outside the declared screen is rejected.

The [subtitle track](../roshcut/planning/subtitles.py) reuses the Persian word grouper and renders active words or static plain phrases. The [mixer](../roshcut/planning/mix.py) runs optional speech cleanup before adding effects. Loudness normalization applies to speech. Cues can raise the final level. Check the mix for clipping.

## Review a moving label

A privacy box that fits a stationary panel can miss the first two frames of its opening animation. Pause before the control appears, then inspect each position until the panel settles. Check the closing animation too. Measure the label in original oriented pixels and add short overlapping blur actions covering the path. Review the main screen, zoomed view and camera crop in the encoded result. Keep the previous plan for comparison.

A structural pass verifies neither legibility nor complete coverage. Newly typed titles, captions and the SRT can also expose information. All renders require manual review. The [local reviewer](review.md) can check existing label masks, record revisions and hold a failed candidate. Use it with the original recording and plan.
