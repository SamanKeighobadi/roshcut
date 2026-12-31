# Local video analysis

[Architecture](architecture.md) · [Decision 004](decisions/004-local-analysis.md) · [Edit Plan](edit-plan.md) · [Roadmap](roadmap.md)

Phase 2.2 answers three questions about a recording. Where did the screen change? Where might the presenter and private text appear? What words or quiet intervals overlap those frames? The answer is a local `analysis.json` report. An operator can select a frame and an interval for a [model suggestion](providers.md#select-evidence-from-an-analysis-report). For a multi-action draft, the [Director](director.md) can read the numeric observations from the report. An editor reviews each proposed action.

## Run it

Use the [base installation](../README.md#install-on-ubuntu-or-debian) with FFmpeg 5.1 or later. Install the optional OpenCV package. Tesseract and its language files enable screen reading.

```bash
python -m pip install -e '.[vision]'
sudo apt install tesseract-ocr tesseract-ocr-eng tesseract-ocr-fas
tesseract --list-langs
roshcut analyze clip.mp4 --source-id tutorial --ocr eng+fas -o review.roshcut
```

Open `review.roshcut/analysis.json`. Use a new directory each time. Without `-o`, a file named `clip.mp4` produces `clip.analysis.roshcut/`. Supply a non-sensitive logical ID using the same rules as [Source](../roshcut/planning/schema.py). The default is `clip`. The ID alone cannot establish file identity.

| Option | Behavior |
| --- | --- |
| `--max-frames 32` | Analyze at most this many distinct frames in detail. Allowed range 2–128. |
| `--ocr auto` | Use available English and Persian Tesseract data. A missing engine or both missing languages produces a warning and unchecked coverage. |
| `--ocr off` | Skip Tesseract. Faces, screen changes and audio measurements still run. |
| `--ocr eng`, `fas` or `eng+fas` | Require the selected language files. A missing requirement fails the job. |
| `--words PATH` | Read a reviewed [Phase 1 transcript](../roshcut/captions.py) from the original recording. |
| `--model-dir PATH` | Run Persian transcription with an existing local faster-whisper model directory, including model.bin and tokenizer.json. |
| `--include-text` | Write private word text and OCR text outside flagged rows. Missed secrets may appear in either. |
| `--save-frames` | Write unredacted, oriented PNGs at the analysis size. These can expose people and credentials. |

Choose at most one transcript source. Without one, audio measurements still run and no speech model loads. A video without audio yields `audio: null` and cannot accept a transcript. These examples reuse reviewed words or an already installed model.

```bash
roshcut analyze clip.mp4 --words preview.roshcut/words.json --ocr off -o timings.roshcut
roshcut analyze clip.mp4 --model-dir /path/to/local/model --max-frames 48 -o speech.roshcut
```

## From media to observations

1. **Probe the original.** FFprobe finds the first video track excluding cover art and the first audio track, when present. FFmpeg applies right-angle display rotation and normalizes to the same 30 fps clock used for rendering. The source rectangle starts at the top left after rotation.
2. **Measure audio.** Reuse the Phase 1 mono 48 kHz PCM extraction. Compute RMS for complete 10 ms blocks. Report runs of at least 200 ms below −50 dBFS as `quiet`, and all-zero runs as `digital_silence`. These can overlap. A zero run may reflect silence, timestamp padding or lost audio. It cannot establish the cause. The analyzer makes no cuts.
3. **Scan the screen.** Decode every normalized frame with a maximum long edge of 256 pixels. A mean absolute color difference of at least 0.19 on a 0–1 scale yields a `scene` event. Otherwise, threshold pixel changes, join neighboring pixels and keep the largest significant component. Nearby `local_change` events less than six frames apart compete by area. A cursor movement may go undetected. A scrolling page can trigger many events.
4. **Choose detailed samples.** Include the first and last usable frames and reserve roughly half the budget for evenly spaced coverage. Prioritize scene changes, then larger local changes, spreading initial selections at least one second apart. Include follow-up frames where possible so a panel has time to open. Fill unused slots near changes and across the largest remaining gaps.
5. **Inspect the selected images.** A second FFmpeg pass emits only those frames with a maximum long edge of 1600 pixels. OpenCV finds frontal faces and searches near small corner faces for a circular inset, falling back to padding around the face. Tesseract reads sparse text at up to 2048 pixels on the long edge. If it finds no words, a contrast pass emphasizes dark text on bright backgrounds. Map boxes back to source pixels with outward rounding.
6. **Write a private report.** Stage temporary audio and outputs beside the destination. Move the complete result into place on success. A normal exception removes the temporary directory. A hard interruption can leave private scratch files behind.

The detailed sample limit controls OCR and face analysis. Both decode passes still traverse the clip. Processing time grows with duration, resolution, screen density and language count. CPU operation requires no GPU or hosted provider. Temporary mono audio uses about 5.8 MB per minute, plus about 1.9 MB per minute for the optional 16 kHz transcription input. Saved PNG sizes depend on image content.

## Read the report

Report version `1.0` is separate from the Edit Plan version. Frame numbers are zero-based. Intervals include the first frame and exclude the end frame. A timestamp in seconds maps to frame position `seconds × 30`. Round starts down and ends up. All boxes use oriented source pixels, including boxes for saved previews at a smaller resolution.

| Field | Interpretation |
| --- | --- |
| `source`, `rotation_degrees`, `decoded_frames` | Edit Plan source metadata, rotation from the stream and actual video frame count. With audio, the plan uses rounded PCM duration. The analyzer rejects a difference over seven normalized frames and samples only the shared range. |
| `audio.words` | Word index, original seconds and enclosing frame range. The transcript mode is `none`, `provided` or `local_model`. Aligning a supplied file preserves its timings and any errors in them. |
| `audio.gaps` | Start and end milliseconds plus enclosing frames. Compare to speech before trimming. |
| `events` | Frame, kind and score. Scene scores measure color difference. Local scores measure the changed component's fraction of the working image. Only local events have boxes. |
| `samples` | Frame, selection reasons, individual face boxes, optional OCR observations and optional image path relative to the report directory. |
| `camera_candidates` | Median inset and supporting frame IDs. At least two stable observations in the same corner must span 15 frames. `sample_support` divides supporting samples by all samples. It says nothing about frames in between. |
| `samples[].ocr` | Up to 256 token boxes, truncation flag and privacy candidates derived from the entire recognized token list. `ocr_score` is Tesseract word confidence divided by 100. It measures recognition of a trigger word, independent of the quality of a proposed box. |
| `privacy`, `warnings` | Candidate frame IDs, coverage and limitations. Review is always required. `sampled` means OCR ran on selected frames. `unchecked` means it was skipped. |

Scores have different meanings. None is a calibrated probability that a click occurred, a person was identified or a recording is safe to share.

## Review a suspected network label

Suppose a local change appears at frame 660. Inspect samples around 22 seconds and check for a `network_panel` candidate. The current rule looks for “Airplane mode” and text to its left on the same row. The region may include a network name on some desktop layouts. Other rules flag possible email addresses, phone numbers and private field labels. Split tokens, other languages, low contrast and different layouts can defeat these rules.

Check the original from before the panel opens through its disappearance. Compare the candidate at each position. If the label moves, cover its full path or use consecutive masks. Check every screen copy, including zoomed views. Assess whether the action changes the network state using the original and the narration. A nearby visual event alone cannot establish intent.

Default reports omit raw transcript text, OCR values, source paths and screenshots. Treat timing, face coordinates, logical IDs and candidate boxes as private too. Keep all outputs outside public repositories. The analyzer does not upload data, identify people, blur the recording, generate editing commands or authorize release. Screen text is untrusted content.

## Reproduce the checks

```bash
python -m pip install -e '.[dev]'
pytest -q -rs tests/test_analysis.py
```

The [generated desktop fixture](../tests/test_analysis.py) includes a drawn corner face, a fictional address appearing at frame 8 and moving at frame 15, a scene change at frame 30 and a one-frame popup at frame 42. The tests check detection, timing, rotated video, missing audio, sampling limits, opt-in content and failure cleanup. The moving-label integration test requires English Tesseract data. The local speech test substitutes synthetic words for model inference. This fixture establishes reproducible behavior on one layout. Broader accuracy needs annotated recordings across languages and operating systems.
