# Edit Plan 1.0 and 1.1

[Architecture](architecture.md) · [1.0 schema](../schemas/edit-plan-v1.json) · [1.1 schema](../schemas/edit-plan-v1.1.json) · [Python models](../roshcut/planning/schema.py)

An Edit Plan describes edits for one source. The planning commands validate the document and compute a schedule without opening a recording. [Phase 2.5](render.md) applies that schedule to a local video with `roshcut render`. The existing `roshcut clip.mp4` command still runs Phase 1.

[Phase 2.6](review.md) can add blur actions to a separate revision of this same contract. Findings and integrity metadata live outside the plan.

## Inspect a plan

After [installation](../README.md#install-on-ubuntu-or-debian), run these commands from the repository root.

```bash
roshcut plan validate examples/plans/tutorial.json
roshcut plan inspect examples/plans/tutorial.json
roshcut plan inspect examples/plans/talking-head.json
```

The [tutorial](../examples/plans/tutorial.json) includes all eight action types. Its nine decisions leave **810 frames, or 27 seconds**. The [talking-head example](../examples/plans/talking-head.json) keeps a title visible across a pause. Its 90-frame title becomes 60 frames long.

## Author a plan

```bash
roshcut plan init --source-id demo --width 1280 --height 720 --frames 900 > demo.plan.json
roshcut plan validate demo.plan.json
roshcut plan schema > /tmp/roshcut-schema.json
```

Use a new filename when redirecting stdout. The shell can overwrite an existing file. The dimensions describe the oriented **input**. The width on the Phase 1 render command instead refers to the **output**.

A minimal document for a ten-second source looks like this.

```json
{
  "version": "1.0",
  "source": {"id": "clip", "width": 1280, "height": 720, "frames": 300, "fps": 30},
  "actions": [
    {"type": "cut", "id": "trim", "start_frame": 0, "end_frame": 30}
  ]
}
```

### Import existing cuts

If a Phase 1 run already produced a timeline, supply the original normalized frame count and dimensions. For a 30-second source at 30 fps, use the following command.

```bash
roshcut plan init --width 1280 --height 720 --frames 900 \
  --timeline preview.roshcut/timeline.json > imported.plan.json
roshcut plan inspect imported.plan.json
```

The importer converts gaps between kept spans into explicit cuts, including leading and trailing trims. It verifies the clock, ordered bounds, continuous offsets and duration. Adjacent spans can merge when they have no gap. A timeline does not store titles, crop decisions, ASR text or the original tail length. Only the cuts can be recovered. An incorrect source length can create an incorrect tail cut.

Use the 30 fps editing clock even for a 24 fps recording. Phase 1 calculates the full frame count with `round(len(pcm) / 1600)` after aligning the audio at 48 kHz. A native video frame count can disagree with that value. Keep the original media and metadata together.

## Document contract

| Field | Rule |
| --- | --- |
| `version` | Required string `"1.0"` or `"1.1"`. Unknown versions fail. |
| `source` | Required `id`, positive pixel `width` and `height`, positive `frames`, and `fps` of 30. |
| `output` | Optional. Defaults to 1080 × 1920 at 30 fps, `captions: "word"` and `clean_audio: true`. Other dimension pairs are 540 × 960 and 720 × 1280. Set both dimensions when overriding. Caption modes are `word`, `plain` and `off`. |
| `regions` | Up to 128 named, static rectangles. Defaults to an empty list. |
| `layout` | Defaults to `{"type":"center_crop"}`. The tutorial layout requires declared screen and webcam regions. |
| `style` | Required in 1.1 and rejected in 1.0. Only display choices are allowed. |
| `actions` | Required list of up to 1,000 decisions. An empty list keeps all frames. |

Identifiers start with a lowercase ASCII letter and contain at most 64 lowercase letters, digits, underscores or hyphens. Region IDs and action IDs are unique within their own collections. Dimensions, coordinates and frame indices are integers up to 2,147,483,647.

### Style and compatibility

Version 1.1 adds one required object. The eight action types, source geometry, time mapping and validation rules remain unchanged. The following minimal styled plan uses the same source as the 1.0 example.

```json
{
  "version": "1.1",
  "source": {"id": "clip", "width": 1280, "height": 720, "frames": 300, "fps": 30},
  "actions": [{"type": "cut", "id": "trim", "start_frame": 0, "end_frame": 30}],
  "style": {"accent": "mint", "font": "auto", "camera_position": "center", "zoom_ramp_frames": 8}
}
```

An empty `style` object uses legacy defaults of gold, automatic font selection, center alignment and six ramp frames. [Profile settings](preferences.md#settings) list the supported values. Alignment only affects a facecam layout. The zoom scale belongs to individual actions. The shape stays in the layout. Pacing is resolved into actual cuts. No profile filename or lookup is needed at playback.

Use `roshcut profile apply my.plan.json --template custom -o upgraded.plan.json` to upgrade with unchanged presentation. Older clients reject 1.1. Removing the style would lose display choices. Preserve the original plan for legacy clients. Use `roshcut plan schema --version 1.1` to export the new schema. The command without a version still exports 1.0.

### Geometry

A region has `id`, `x`, `y`, `width` and `height`. The origin is the top left of the oriented source. X increases rightward and Y increases downward. Coordinates are nonnegative and sizes are positive. Right and bottom edges are exclusive. Rectangles must fit completely inside the source.

```json
{
  "type": "screen_with_facecam",
  "screen": "desktop",
  "facecam": "camera",
  "shape": "circle"
}
```

The two IDs must be different and declared in `regions`. The webcam shape is `circle` by default or `rectangle`. An ID is a reference to a measured box. A string such as `wifi_switch` cannot locate a button by itself. Use separate time ranges and boxes for a moving target, then review coverage.

### Editing commands

All actions require `id`, `type`, `start_frame` and `end_frame`. An optional `reason` can explain an editorial choice. Use nonblank text of up to 240 characters for reasons and display strings. Never record the sensitive value being masked in a reason.

| Type | Additional fields | Effect at execution |
| --- | --- | --- |
| `cut` | None | Remove source video and audio together. |
| `zoom` | `target`, `scale` greater than 1 and at most 4 | Magnify the main view around the region center. |
| `blur` | `target`, optional `radius_px` from 1 to 128, default 12 | Blur source pixels before generating any view. Flag for privacy review. |
| `highlight` | `target` | Outline the transformed source region without revealing masked pixels. |
| `title` | `text` | Display a heading in the title area. |
| `caption` | `text` | Override the visible subtitle as one phrase for this interval. No change to speech or word timestamps. Requires captions enabled. |
| `mute` | None | Silence the final mix for the interval, including effects. |
| `sfx` | `effect` from `click`, `pop`, `whoosh`, `thump`. Optional `gain_db` from −60 to 0, default −18. | Request a known sound cue limited to the surviving interval. |

The schedule describes **when** an action is active. The validated plan retains its parameters. No sound assets, external URLs, code, plugin names or FFmpeg filter strings are accepted as executable instructions.

### Time and conflicts

- Every interval is half-open on the original timeline. Frame 30 belongs to `[30, 60)`, frame 60 does not. Use `0 <= start_frame < end_frame <= source.frames`.
- Convert a timestamp in seconds to the normalized clock before writing a plan. For privacy coverage, round the start down and the end up. Clamp to valid source bounds and review neighboring frames.
- Input order does not set priority. Overlaps within each of the cut, zoom, title and caption tracks fail. Touching intervals are valid. Overlapping masks, mutes, highlights and sound cues may coexist. Separate tracks can overlap.
- Cuts cannot remove every frame. A cut clips other actions to their surviving frames. Surviving segments join on the edited clock. An action removed completely appears under `fully_cut`. Inspection sorts events by original start frame and then ID.
- `privacy_review_required` is true if the plan contains any blur, even a fully cut one. The flag cannot establish that the source is safe.

### Output and failure handling

`init`, `schema` and `inspect` print JSON. `validate` prints a short confirmation. Exit codes are 0 for success, 1 for invalid data or file errors and 2 for CLI usage errors. Diagnostics go to stderr. Plan tools read UTF-8 JSON with a 2 MiB limit and reject duplicate keys, non-finite numbers, unknown fields and unknown action types.

The exported schema catches structural mistakes in editors and integrations. Run the Python validator for semantic checks, including references, conflicts, geometry and total duration. It validates the supplied metadata without probing the video. The [executor](render.md#input-and-clock-checks) checks the actual recording against the oriented dimensions and normalized clock. Supply a trusted `--source-sha256` to distinguish recordings with identical metadata.

| Symptom | Fix |
| --- | --- |
| Unknown region | Add the measured rectangle or correct the target ID. |
| Overlapping zoom actions | Split at a frame boundary or merge the camera decision. |
| Output must be 9:16 | Use a supported matching width and height. |
| Invalid timeline bounds, order or offset | Check the original frame count and import the unmodified timeline. |

## Python API

```python
from pathlib import Path
from roshcut.planning import inspect_plan, kept_spans, load_plan

plan = load_plan(Path("examples/plans/tutorial.json"))
schedule = inspect_plan(plan)
assert schedule["output_frames"] == 810
assert kept_spans(plan)[1].offset == 240
```

For model responses, pass the original JSON string or bytes to `parse_plan` so duplicate keys are caught before conversion to a dictionary. On a version mismatch, stop and request a supported plan. No implicit migration runs.
