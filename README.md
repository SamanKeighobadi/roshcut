# RoshCut

RoshCut is a Python command-line tool that turns short Persian talking-head videos and screen tutorials into vertical clips. It trims long pauses, cleans up speech, and highlights each Persian word as the speaker says it.

RoshCut runs locally on your CPU using [faster-whisper](https://github.com/SYSTRAN/faster-whisper) and [FFmpeg](https://ffmpeg.org/). The default export is a 1080 × 1920 MP4 at 30 fps with mono audio.

## Architecture and editing plans

Follow the **[phase journal](docs/phases.md)** for the reasoning, evidence and remaining gaps from Phase 1 onward. Start with the **[architecture guide](docs/architecture.md)** for diagrams of the pipeline from analysis through rendering. The [Director guide](docs/director.md) follows a screen tutorial from measured observations to a validated draft.

| Read or try | Purpose |
| --- | --- |
| [Edit Plan](docs/edit-plan.md) · [1.0 schema](schemas/edit-plan-v1.json) · [1.1 schema](schemas/edit-plan-v1.1.json) | Understand the eight editing commands, coordinates and validation rules. |
| [Local video analysis](docs/analysis.md) | Find screen changes, camera positions, possible private text and quiet intervals. |
| [Model adapters](docs/providers.md) | Compare a deterministic mock, a local vision model and the opt-in OpenAI adapter. |
| [AI Director](docs/director.md) · [Synthetic report](examples/director/desktop.json) | Request evidence, propose several actions, correct conflicts and inspect a draft. |
| [Render an Edit Plan](docs/render.md) | Run all eight actions locally and verify a synthetic 27-second export. |
| [Review an edit](docs/review.md) · [Synthetic popup](examples/review/popup.json) | Reproduce a two-frame leak, inspect a correction and verify both encoded views. |
| [Editing profiles](docs/preferences.md) | Save a template, apply one-time settings and compare two revisions locally. |
| [Tutorial plan](examples/plans/tutorial.json) · [Talking-head plan](examples/plans/talking-head.json) | Inspect how cuts affect later actions. |
| [Architecture decisions](docs/decisions/README.md) · [Roadmap](docs/roadmap.md) | See why the system works this way and what remains planned. |
| [Contributing](CONTRIBUTING.md) | Keep the implementation and documentation in sync. |

Phase 2 supports local media analysis, single-request region suggestions and bounded multi-step editing proposals. Use `roshcut render` to apply a reviewed plan. The original `roshcut clip.mp4` shortcut still runs Phase 1.

## Install on Ubuntu or Debian

Use Python 3.10 or later. You also need FFmpeg with `libx264`, `ffprobe`, and a font that supports Persian.

```bash
sudo apt install git ffmpeg fonts-noto-core python3-venv
git clone https://github.com/SamanKeighobadi/roshcut.git
cd roshcut
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
roshcut --help
```

Check that Pillow supports right-to-left text shaping. This command should print `True`.

```bash
python -c "from PIL import features; print(features.check('raqm'))"
```

If it prints `False`, install a Pillow build with libraqm support before rendering Persian captions.

## Try an Edit Plan without a video

Run these commands from the repository root. No model download or API key is required.

```bash
roshcut plan validate examples/plans/tutorial.json
roshcut plan inspect examples/plans/tutorial.json
```

The example keeps 810 of 900 frames. Its Wi-Fi zoom starts at output frame 585, after a privacy mask begins at frame 570. See the [plan reference](docs/edit-plan.md) to create a plan or import cuts from a Phase 1 timeline.

## Analyze a screen recording

Install the optional analysis dependencies in the same environment. For a first run without OCR or speech recognition, use the following commands.

```bash
python -m pip install -e '.[vision]'
roshcut analyze clip.mp4 --ocr off --max-frames 16 -o review.roshcut
```

Open `review.roshcut/analysis.json` for timestamped observations. The [analysis guide](docs/analysis.md) explains how to add English and Persian OCR and align existing words. The default report omits screenshots and recognized text. Review the original for sensitive data before sharing. Analysis leaves the video unchanged.

## Try a model adapter offline

Run the built-in desktop example after the base installation. A deterministic mock proposes a blur and returns an Edit Plan. This check uses no network, API key or model weights.

```bash
roshcut provider check -o sample.plan.json
roshcut plan inspect sample.plan.json
```

See the [provider guide](docs/providers.md) for a local llama.cpp experiment, the opt-in hosted adapter and how to preview the exact observations selected from an analysis report. Real images require explicit selection. Review every proposed interval against the original.

## Build a Director draft

Try the included ten-second desktop example with the deterministic offline provider.

```bash
roshcut director examples/director/desktop.json -o tutorial.roshcut
roshcut plan inspect tutorial.roshcut/draft.plan.json
```

Open `tutorial.roshcut/director.json` to see which tools ran and why the host stopped. Use `--preview` to inspect possible evidence without contacting any provider. See the [Director guide](docs/director.md) for a local model, an explicit hosted budget and human review requirements.

## Reuse your editing choices

Profiles are optional. Try the mock Director with a saved camera position and a single-job pause setting.

```bash
roshcut profile create my.profile.json --template tutorial --set camera_position=left --set accent=mint
roshcut director examples/director/desktop.json --profile my.profile.json --set pacing=keep -o styled.roshcut
roshcut plan inspect styled.roshcut/draft.plan.json
```

This draft keeps all 300 frames and the original privacy mask. The host writes the resolved choices to Edit Plan 1.1. The [profile guide](docs/preferences.md) covers corrections, deletion and restyling an existing plan. Without style options, the Director continues to write 1.0 plans.

## Render a reviewed plan

Use a draft made for your own recording and its original word timestamps. The synthetic report above describes a different source. To try the whole rendering step without personal footage, follow the [synthetic example](docs/render.md#run-a-reproducible-example-without-a-recording).

```bash
roshcut render clip.mp4 --plan draft.roshcut/draft.plan.json \
  --words preview.roshcut/words.json -o rendered.roshcut
```

Open `rendered.roshcut/video.mp4` and check every private label during transitions. The renderer follows the supplied rectangles. It cannot tell when a moving label escapes them. Keep the executed plan, manifest and captions private.

## Check moving masks

With the vision extra installed, try a one-second synthetic example from the repository root.

```bash
python examples/review/generate.py
roshcut review popup.mkv --plan examples/review/popup.json -o check.roshcut
```

Open `check.roshcut/review.json` to compare the original gaps and the corrected attempt. The [local reviewer](docs/review.md) can add masks once and recheck a full-resolution candidate. Review every result manually before sharing.

## Preview a clip

Choose a clip with the speaker near the center. RoshCut crops the frame to 9:16 and uses the first audio track. Replace `clip.mp4` with the path to your recording.

```bash
roshcut clip.mp4 -o preview.roshcut --width 540
```

The first transcription downloads the multilingual `small` model from Hugging Face and caches it locally. Your recording stays on your machine. To try the editing workflow without downloading a model, add `--no-captions`.

Open `preview.roshcut/video.mp4` to check the framing, cuts, and spelling. Use a new output directory for each run. RoshCut refuses to overwrite an existing one.

| Output | What it contains |
| --- | --- |
| `video.mp4` | H.264 video with AAC audio and burned-in captions when enabled |
| `words.json` | Editable words with start and end times in seconds in the **original recording** |
| `captions.srt` | Grouped subtitles timed to the **edited video** |
| `timeline.json` | Frame rate, output duration, and the source frame ranges kept after trimming |

With `--no-captions`, RoshCut writes only `video.mp4` and `timeline.json`.

## Correct the transcript and export

Edit the `text` fields in `preview.roshcut/words.json`. Keep the original timestamps when fixing spelling. If you adjust timing, keep words in chronological order with no overlaps.

```json
[
  {"text": "Hello", "start": 0.1, "end": 0.45},
  {"text": "everyone", "start": 0.45, "end": 0.98}
]
```

The example illustrates the file format. Automatic transcription uses Persian.

Run the next command on the **original recording**. RoshCut skips transcription, recalculates the cuts, and uses the corrected words for both the on-screen captions and the SRT file.

```bash
roshcut clip.mp4 --words preview.roshcut/words.json -o final.roshcut --preset medium
```

## Tune the edit

| Goal | Option |
| --- | --- |
| Try a different transcription model | `--model large-v3-turbo` or `--model /path/to/local/model` |
| Preserve quieter speech | `--threshold -55` lowers the silence threshold from −45 to −55 dBFS |
| Keep more pauses | `--silence 0.6` trims only pauses lasting at least 0.6 seconds |
| Keep all pauses | `--no-cuts` |
| Disable the alternating 10% zoom after cuts | `--zoom 1` |
| Use a specific Persian font | `--font /path/to/Vazirmatn-Bold.ttf` |
| Skip audio cleanup | `--no-clean` |

### Timing and audio

RoshCut measures audio levels every 10 ms. By default, it shortens quiet intervals of at least 350 ms, leaving about 100 ms of padding next to speech. Timestamped words are protected from cuts. Review quiet phrases and names before publishing.

Each span in `timeline.json` includes the source frame `first`, excludes the source frame `stop`, and starts at frame `offset` in the output.

Audio cleanup applies a high-pass filter, noise reduction, compression, and loudness normalization targeting −14 LUFS. Use a recording with synchronized audio and video. When the video duration is available, RoshCut rejects tracks that differ in length by more than 250 ms.

## Run the tests

From the repository root with the virtual environment active, run the following commands.

```bash
python -m pip install -e '.[dev]'
pytest -q
ruff check .
```

The tests run without downloading a speech model. They cover silence trimming, word timing, right-to-left highlighting, and audio/video synchronization in a generated test clip. The analysis tests generate a synthetic desktop recording. Install Tesseract with English data to run the moving-label test.
