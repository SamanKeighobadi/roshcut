# Model adapters

[Architecture](architecture.md) · [Local analysis](analysis.md) · [Decision 005](decisions/005-provider-boundary.md) · [Director design](ai-director.md)

Phase 2.3 connects an operator-selected observation to one model request and a validated draft. The operator chooses the source frame, the affected interval and any image to share. The host supplies the coordinates and allowed choices. The model picks a choice for each region. RoshCut binds those choices to the supplied source and runs the existing [Edit Plan validator](edit-plan.md).

## Try a complete offline round trip

Use the [base installation](../README.md#install-on-ubuntu-or-debian). The default mock runs in process without sockets, credentials, a recording or a model download.

```bash
roshcut provider check --preview
roshcut provider check -o sample.plan.json
roshcut plan validate sample.plan.json
roshcut plan inspect sample.plan.json
```

The [synthetic example](../roshcut/ai/evidence.py) shows a fictional address in a desktop popup at frame 8. The label moves at frame 15 in the [desktop fixture](../tests/test_analysis.py), so this exercise covers only frames 8 through 14. The expected action is a blur on region `r0`. The mock always marks privacy candidates for blur and skips everything else. It tests the interface without evaluating the image.

Each successful check writes a plan to standard output or a new file selected with `-o`. Standard error carries a JSON measurement record. A valid plan with `expected_blur: false` means the provider skipped the test label. Check the measurement as well as the process exit code. A rejected request or invalid response exits with an error. Plan files can contain private metadata. Use a private working directory.

## Use a local model

Start a trusted [llama.cpp server](https://github.com/ggml-org/llama.cpp/tree/master/tools/server) with a local model, its matching vision projector and support for structured Chat Completions. This example uses the [SmolVLM 256M Q8 weights](https://huggingface.co/ggml-org/SmolVLM-256M-Instruct-GGUF) from the CPU experiment below. Obtain the files separately and run the first command in their directory.

```bash
llama-server --offline --host 127.0.0.1 --port 8080 --no-webui --alias local \
  -m SmolVLM-256M-Instruct-Q8_0.gguf \
  --mmproj mmproj-SmolVLM-256M-Instruct-Q8_0.gguf -c 2048 -np 1 -t 2
```

In another terminal with RoshCut installed, run the same check.

```bash
roshcut provider check --provider local --port 8080 -o local.plan.json
roshcut plan validate local.plan.json
```

RoshCut connects only to IPv4 loopback on the selected port and sends no API key. It uses `local` as the default server alias. Set `--model` to a different alias if needed. Keep this server private and stop it after use. A process listening on loopback can itself have network access or retain logs. Run a trusted offline server and restrict its network access when remote transfer is forbidden. RoshCut never launches that process or switches to another provider on failure.

## Select evidence from an analysis report

Start with [local analysis](analysis.md). Find a sample with a privacy candidate, an observed camera or a local change. The commands below assume the synthetic example's frame numbers. Substitute actual frame IDs from your report.

```bash
roshcut provider propose review.roshcut/analysis.json --frame 8 --stop 15 --preview
roshcut provider propose review.roshcut/analysis.json --frame 8 --stop 15 \
  --provider local -o region.plan.json
roshcut plan inspect region.plan.json
```

- `--frame` must match one sample. `--start` defaults to that frame. `--stop` is exclusive. The interval must contain the sample and stay inside the source.
- `--preview` prints the selected metadata and image byte count without connecting, reading a key or writing a plan. The operator must inspect the actual image separately.
- The [selector](../roshcut/ai/evidence.py) constructs a fresh packet containing width, height, frame count, frame rate, sample time, interval and up to eight numbered regions. It excludes the source ID, audio, transcript, OCR strings, filenames, report image references and all other samples. The source ID returns only when the host builds the local plan.
- A report can contain saved frames. The selector never opens paths from the report. To attach a picture, supply `--image reviewed.png` yourself. Use a manually redacted, oriented RGB image of the selected frame with the same aspect ratio. RoshCut can check dimensions but cannot verify the picture's identity or that all sensitive pixels are covered.
- One frame provides no evidence of what happens between samples. Compare the selected interval with the original. Make separate drafts for moving labels and verify every position before combining decisions. The default center crop in the plan is a schema default. The adapter does not choose framing or perform rendering.

## Enable the hosted adapter deliberately

The OpenAI adapter uses [Chat Completions](https://platform.openai.com/docs/api-reference/chat/create) with a strict JSON Schema, a default model of `gpt-4.1-mini` and `store: false`. Use a model with support for the requested image and structured output formats. Supply `OPENAI_API_KEY` through the process environment or a secret manager. Keep keys out of files, plans and command arguments.

The following check sends **one synthetic image** and its metadata to OpenAI and may incur charges. It requires both permissions.

```bash
roshcut provider check --provider openai --allow-remote --allow-image-upload -o hosted.plan.json
```

For `propose`, inspect the preview first. Selecting `--provider openai` and `--allow-remote` authorizes one request with the selected metadata. An attached image additionally requires `--allow-image-upload`. Even metadata can expose sensitive information. Review provider retention and billing terms before use. Disabling storage for Chat Completions does not establish zero retention. No remote request occurs in the default configuration, during preview or in the automated tests.

## Contract and limits

The [prompt and wire format](../roshcut/ai/providers/chat.py) are versioned as `region-choice-v1`. Every supplied region must have exactly one choice.

| Observation | Permitted choices | Host behavior |
| --- | --- | --- |
| Privacy candidate | `blur`, `skip` | Bind a static blur or list a skipped candidate in the metrics. |
| Local change | `highlight`, `skip` | Bind a highlight to the supplied box or omit it. |
| Repeated camera observed at the sample | `skip` | Provide framing context. Layout decisions remain outside this task. |

A possible reply for a privacy region and a camera follows.

```json
{"r0":"blur","r1":"skip"}
```

The [host](../roshcut/ai/providers/__init__.py) rejects unknown or duplicate IDs, missing choices, unsupported actions, free text, incomplete replies, refusals and tool calls. It supplies action IDs, intervals, source and boxes. It then parses the assembled JSON as Edit Plan 1.0 locally. An empty action list can be valid. The metrics always require review. An empty `unmasked_candidates` list says only that each **selected** privacy candidate received a blur proposal. Missed detections, geometry errors and inadequate blur strength remain possible.

| Resource | Current limit |
| --- | --- |
| Analysis file | 32 MiB, report version 1.0 |
| Explicit picture | One PNG or JPEG up to 8 MiB and 4096 pixels per side, re-encoded as JPEG without source metadata, maximum long edge 768 pixels |
| Request | One attempt, at most 1 MiB of JSON, no redirects, retries, tool calls or fallback |
| Network | Fixed HTTPS host for OpenAI or fixed loopback address for llama.cpp, 60-second socket timeout per blocking operation |
| Response | 256 requested completion tokens, 64 KiB HTTP body, 4096 bytes of decision JSON |

A socket timeout is not a total job deadline. Output tokens alone cannot cap input or image charges. The separate [Director command](director.md#limits-corrections-and-stopping) sets call, tool and repair limits for multi-step runs.

## CPU experiment and remaining checks

The synthetic check ran on a Linux CPU worker with two inference threads. The local process used llama.cpp build 13866, SmolVLM 256M Instruct Q8_0 and its Q8_0 projector. The 13,608-byte JPEG and selected metadata produced a 19,145-byte local request. The model reported 366 input tokens and 12 output tokens. Peak resident memory of the server was about 481 MiB, excluding the client. The first request took 10.93 seconds after server startup. Repeated inputs benefited from caching.

| Route | Repeated checks | Median adapter latency | Invalid plans | API charge |
| --- | --- | --- | --- | --- |
| In-process mock | 3 | 0.01 ms | 0 | USD 0 |
| Local model, warm cache | 3 | 247 ms | 0 | USD 0 |
| OpenAI | Simulated HTTP contract only | Unmeasured | Live rate unknown | Unmeasured |

Both offline routes suggested the expected blur in all three repetitions. The tests supply a marked privacy region, so success demonstrates transport, constrained output and validation. It cannot measure independent recognition or editorial quality. Treat repeated identical inputs as a cache experiment. Measure new scenes separately before sizing hardware.

The CLI reports serialized request size even for the mock, which sends no bytes. Latency measures the adapter exchange, excluding evidence preparation and validation. Missing token counts and unavailable hosted cost are `null`. For live comparisons, record actual billing, prompt version, model, cold and warm timings, rejected replies and incorrect choices separately. A live hosted comparison remains open.
