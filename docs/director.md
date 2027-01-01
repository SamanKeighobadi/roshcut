# Running the Director

[System map](architecture.md) · [Decision 006](decisions/006-director-loop.md) · [Analysis](analysis.md) · [Model setup](providers.md) · [Future design](ai-director.md)

Phase 2.4 turns a local analysis report into a candidate Edit Plan 1.0. The host identifies possible edits and protects every reported privacy candidate. A provider requests numeric observations and chooses edits within those bounds. A local validator checks the complete result before RoshCut writes a plan. The operator reviews the proposal. This command never renders, uploads media or publishes a video.

## Run the offline example

After the [base installation](../README.md#install-on-ubuntu-or-debian), run these commands from the repository root. Choose a new output directory for each run.

```bash
roshcut director examples/director/desktop.json --preview
roshcut director examples/director/desktop.json -o tutorial.roshcut
roshcut plan validate tutorial.roshcut/draft.plan.json
roshcut plan inspect tutorial.roshcut/draft.plan.json
```

The [example report](../examples/director/desktop.json) is a compact synthetic input for a ten-second screen tutorial. The in-process mock asks for all three tools, requests a draft, then chooses a zoom on the smallest change, all eligible cuts and the camera layout. It uses no sockets or model weights and accepts only the default brief. The mock makes five calls in this example.

| Observation | Host decision or provider choice | Result |
| --- | --- | --- |
| Quiet frames [20, 55) | Host retains six frames at each end. Mock chooses the cut. | Source [26, 49) is removed. 277 frames remain. |
| A label moves from y=260 to y=300 between samples 93 and 126 | Host covers both positions and the space between them. | A 210 × 70 blur spans source [78, 142) and output [55, 119). |
| A small screen change at frame 90 | Mock picks the first focus region for a 1.5× zoom. | Source [81, 126) becomes output [58, 103). |
| Another control changes at frame 122 | The proposed window ends at the scene boundary at 150. | The mock skips this second focus. Using both zooms would create a conflict. |
| A silent interval contains an all-zero run | Host excludes the interval from possible cuts. | It stays intact for human review. |
| A repeated corner inset | Mock selects the measured camera. | The plan requests a screen with a separate circular facecam. |

## Apply local preferences

The default draft uses 1.0. With [profile options](preferences.md), the host applies settings only after the provider's proposal validates. For example, `--set pacing=keep` prevents pause cuts even if the provider chooses them. A profile can change a selected camera's presentation. It cannot supply observations or force an unsupported layout. The final plan uses 1.1. The provider protocol remains `director-v1` because no provider fields changed.

`--preview` lists the local settings separately from the evidence. In a saved run, `director.json` retains provider decisions and the local origin of each resolved preference. Read `draft.plan.json` and `inspection.json` for the actual result.

## Read a run

| File | Contents |
| --- | --- |
| `director.json` | Protocol version, provider, requested model or alias, limits, usage, selected observations, allowed decisions, validation errors and stop reason. |
| `draft.plan.json` | Locally validated candidate in original frames. Includes source ID, layout, regions and actions. |
| `inspection.json` | Schedule after cuts, produced by the same scheduler as `roshcut plan inspect`. |

The output directory defaults to `analysis.director.roshcut` for `analysis.json`. The process stages results in a private directory. By default the trace excludes the brief, keys, raw replies, OCR text, transcript, file paths and images. Numeric geometry and timing can still be sensitive. Store all three files privately.

Exit code 0 means a valid draft was written or a preview was printed. A valid plan can contain no optional edits. Exit code 1 indicates an input, configuration or file error. An interrupted or declined planning run returns 2 with only the trace, provided the destination is writable. Argument parsing errors can also return 2. Every completed run requires human review, including a run without detected text.

## Use your own recording

Generate a [local analysis report](analysis.md). When available, use reviewed original word timestamps so the host can protect speech. The example uses an existing transcript.

```bash
roshcut analyze clip.mp4 --words preview.roshcut/words.json -o review.roshcut
roshcut director review.roshcut/analysis.json --preview
roshcut director review.roshcut/analysis.json --provider local --port 8080 \
  --brief "Keep the camera visible. Emphasize the control change. Leave pauses intact." \
  -o local-draft.roshcut
```

Start a trusted [local llama.cpp server](providers.md#use-a-local-model) first. Use a context size sufficient for all selected evidence. A 4096-token context worked in the small CPU trial. The local adapter uses loopback only. The brief is an editorial preference. Check whether the model followed it. In particular, a request to keep all pauses is not a hard cut prohibition.

The Director reads the report once and never follows a path inside it. The model receives the operator's brief of up to 500 characters, source dimensions and clock, evidence counts, the available choices and numeric observations already requested. It receives no media, original source ID, recognized words or raw screen text. Use `--preview` to see the brief and the maximum set of observations that can be shared. Preview makes no model calls.

A hosted run sends that metadata and brief to OpenAI and can incur multiple charges. Use an environment-provided key as described in the [adapter guide](providers.md#enable-the-hosted-adapter-deliberately). The CLI requires `--provider openai`, `--allow-remote` and an explicit `--max-calls`. Review the preview before authorizing a hosted run. No image upload option exists for the Director. A hosted failure never triggers another provider.

## How evidence is selected

The [catalog](../roshcut/ai/tools.py) validates a projection of analysis version 1.0. It accepts a file up to 32 MiB with at most 128 samples, 10,000 events, four cameras, 50,000 words and 5,000 gaps. The host computes options locally before the model asks for them. Tool calls release only the requested subset. They never decode new frames or start another analysis job.

| Read-only tool | Candidates | Available decisions |
| --- | --- | --- |
| `read_screen` | Up to four local changes separated by at least 30 frames. Exclude boxes covering over 40% of the screen and changes centered inside active privacy boxes. Prefer small changes near a masked interaction, then larger changes elsewhere. | Zoom at 1.5×, highlight or skip. A window starts nine frames before the event and ends 36 frames after it, clipped at scene and source boundaries. |
| `analyze_audio` | Up to four longest qualifying pauses. Require word timing. Trim six frames from each edge and require at least six removable frames. Exclude overlaps with words, digital silence, privacy intervals, proposed focus windows and visual event frames. | Cut or skip. |
| `detect_faces` | The most frequently observed camera, with at least two supporting sample frames spanning 15 frames. | Use the full screen with a circular facecam or keep the plan's default center crop. |

**Privacy belongs to the host.** Consecutive positive samples form a run. Pad each run by 15 frames on either side. When every sample in the run has one candidate, use their enclosing rectangle throughout the run. With multiple candidates, retain every distinct measured box for that interval. More than 120 mask regions stops the job. A provider cannot skip a mask or change its coordinates.

A static rectangle can obscure unrelated content or miss a moving item between samples. A false positive can hide valid content. A negative sample cannot establish safety. Confirm each mask and its duration against the original before using the draft. No verification of rendered pixels exists yet.

## Limits, corrections and stopping

The [host loop](../roshcut/ai/director.py) uses `director-v1`. Each turn has a new strict JSON schema. The provider can request one available tool, ask to draft after receiving evidence, or return `review`. A tool can be used once. At the draft step a provider must choose one allowed value per disclosed ID. The host supplies all coordinates, times, action IDs and mask requirements.

| Flag | Default | Range | Scope |
| --- | --- | --- | --- |
| `--max-calls` | 6 for offline routes | 1–8 | Every provider exchange, including correction attempts and the decision to draft |
| `--max-tools` | 3 | 0–3 | Distinct evidence requests. Reaching the limit removes unused tools from the schema. |
| `--max-repairs` | 1 | 0–2 | Additional calls after rejected choices or invalid plans, counted across the run |

The shared transport requests at most 256 output tokens per call, with a 60-second socket timeout per blocking operation. These bounds do not guarantee a total runtime or dollar spend. The trace records per-turn request bytes, latency and available token counts. A rejected HTTP response, missing content, timeout or refusal ends the run without a transport retry.

For example, the [scripted test](../tests/test_director.py) requests `read_screen`, asks to draft and selects two overlapping zooms. The Edit Plan validator rejects them. The host returns the code `overlapping_zooms` and the previous allowed choices. The provider changes the second zoom to a highlight. Only the corrected plan reaches disk. An unrecognized value or arbitrary instruction never enters the next prompt as free text.

To exercise the budget stop, run this command and inspect `limited.roshcut/director.json`. The expected exit code is 2.

```bash
roshcut director examples/director/desktop.json --max-calls 2 -o limited.roshcut
```

| Stop reason | Meaning |
| --- | --- |
| `validated`, `masks_only` | Valid draft. A report with just privacy evidence needs no model calls. |
| `call_limit`, `repair_limit`, `tool_limit` | Insufficient budget for an accepted draft. A zero tool limit blocks evidence requests. |
| `provider_review`, `provider_error`, `no_evidence` | The model requested human review, the exchange failed or no supported observations were available. |

## Experiment and limitations

A real CPU run with SmolVLM 256M Instruct Q8_0 and llama.cpp build 13866 selected three tools, requested a draft and returned a valid proposal for the synthetic report. It chose a camera layout, one zoom, one highlight and one cut. The host added the mask. The five exchanges took about 4.6 seconds in total on a warm local server.

A small model can favor the first listed option. Reordering candidates can change its choice without changing the source. Keep model validity, editing quality and privacy coverage as separate checks. Test hosted behavior separately before relying on its latency or cost. Direct pixel inspection, semantic transcript interpretation and model-based editorial review remain future work.

## Render after review

Inspect the source at the start and end of each proposed blur. A popup may travel farther than the sampled positions suggest. Look for an embedded camera inside the proposed screen bounds. Save corrections to a separate plan so the original decisions remain available for comparison. Run the [local executor](render.md) with the original recording and the reviewed plan. For bounded mask correction use the [local reviewer](review.md). The Director cannot start a render or approve publication.
