# RoshCut architecture

**Reading guide** · [Profiles](preferences.md) · [Phase journal](phases.md) · [Review](review.md) · [Rendering](render.md) · [Director guide](director.md) · [Model adapters](providers.md) · [Local analysis](analysis.md) · [Edit Plan reference](edit-plan.md) · [AI Director design](ai-director.md) · [Decision records](decisions/README.md) · [Roadmap](roadmap.md)

An editor needs to decide **what should happen** and **how to produce the frames and sound**. RoshCut records the first part in a versioned Edit Plan. The renderer owns the second part. A human, a deterministic rule, and a multimodal model can all propose the same plan.

A typical example is a tutorial where the speaker turns off Wi-Fi. A viewer needs to see the toggle change. The network name must stay private. A center crop can lose the pointer, the toggle and the presenter at once. The plan names each source region and says exactly when to zoom and mask. Those decisions can be inspected before any pixels change.

## What runs today

All editing commands share a normalized 30 fps source clock. Profiles store reusable settings independently of any recording. An operator starts execution explicitly with a recording and a plan. The same schedule drives inspection and rendering.

```mermaid
flowchart TD
    subgraph Local_edit["Phase 1 · Local edit"]
        V[Video file] --> E[Probe and extract audio]
        E --> W[Whisper or corrected words]
        E --> Q[Silence detection]
        W --> Q
        Q --> K[Kept spans]
        K --> R[Audio cuts and frame rendering]
        W --> R
        R --> F[MP4 and optional captions]
        K --> T[timeline.json]
    end
    subgraph Planning["Phase 2.1 · Offline planning"]
        T -->|Optional import with source metadata| I[plan init]
        I --> P[Edit Plan JSON]
        H[Handwritten plan] --> P
        P --> C[Validate version, geometry and conflicts]
        C --> S[Derive kept spans and output events]
        S --> D[Inspection JSON]
    end
    subgraph Analysis["Phase 2.2 · Local analysis"]
        V --> Scan[Scan all frames at low resolution]
        Scan --> Pick[Bounded sample selection]
        Pick --> Vision[Face boxes and optional OCR]
        V --> Sound[PCM gaps and optional word timing]
        Scan --> Report[Private analysis.json]
        Vision --> Report
        Sound --> Report
        Report --> Review[Human review]
    end
    Review -.->|Manual decisions| H
    subgraph Adapters["Phase 2.3 · One proposal"]
        Review -->|Selected frame and interval| Selection[Allowlisted region observations]
        Selection --> Adapter[Mock or local or opt-in hosted model]
        Adapter --> Bind[Check choices and bind host coordinates]
        Bind --> P
    end
    subgraph DirectorJob["Phase 2.4 · Director"]
        Report --> Catalog[Build evidence catalog and required masks]
        Catalog --> Loop[Budgeted requests and corrections]
        Brief[Operator brief] --> Loop
        Loop -->|Default draft| P
        Loop --> Trace[Private director.json]
    end
    subgraph Execution["Phase 2.5 · Local render"]
        S -->|Explicit render command| Run[Verify media and execute schedule]
        V --> Run
        Words[Optional original word times] --> Run
        Run --> Output[MP4, optional SRT, executed plan and manifest]
        Output --> CheckOutput[Human review of encoded result]
    end
    subgraph LocalReview["Phase 2.6 · Local review"]
        S -->|Explicit review command| Attempt[Private full-resolution render]
        V --> Attempt
        Words --> Attempt
        Attempt --> Measure[Track labels and check encoded copies]
        Measure -->|One additive revision| Attempt
        Measure --> Record[Report and revision plans]
        Measure -->|No blocking findings| Candidate[Private candidate for manual review]
    end
    subgraph LocalPreferences["Phase 2.7 · Opt-in preferences"]
        Profile[Local profile and template] --> Resolve[Resolve per-job settings]
        Override[Typed job overrides] --> Resolve
        Loop -->|Accepted draft with preferences| Style[Apply host settings]
        Resolve --> Style
        H -->|Explicit restyling| Style
        Style -->|Validate version 1.1| P
        Style -->|Director jobs| Trace
    end
```

| Responsibility | Code today | Output or boundary |
| --- | --- | --- |
| Local orchestration | [cli.py](../roshcut/cli.py) | Routes edit, plan, analyze, provider, director, profile, render and review commands |
| Decode, filter and encode | [media.py](../roshcut/media.py) | FFmpeg subprocesses, 48 kHz mono audio, H.264 and AAC |
| Word timestamps and Persian text | [captions.py](../roshcut/captions.py) | Faster-Whisper or reviewed JSON, Pillow + RAQM, SRT |
| Shared clock | [timeline.py](../roshcut/timeline.py) | Kept spans, remapped words, PCM cuts with fades |
| Contract and validation | [schema.py](../roshcut/planning/schema.py) | Typed, versioned data with cross-field checks |
| File boundary and timeline import | [io.py](../roshcut/planning/io.py) | Bounded JSON input and explicit cuts |
| Schedule | [schedule.py](../roshcut/planning/schedule.py) | Output frames, active intervals, fully removed actions, review flag |
| Planning CLI | [planning/cli.py](../roshcut/planning/cli.py) | Offline commands, no provider key or video required |
| Analysis job | [analyze.py](../roshcut/vision/analyze.py) | Private report assembly, optional frame output and cleanup |
| Sampling | [frames.py](../roshcut/vision/frames.py) | Oriented display coordinates, low-resolution changes and detailed frame selection |
| Visual evidence | [faces.py](../roshcut/vision/faces.py), [screen.py](../roshcut/vision/screen.py) | OpenCV face and camera estimates, optional local Tesseract OCR and privacy candidates |
| Sound evidence | [audio.py](../roshcut/vision/audio.py) | Quiet intervals, all-zero intervals and optional word timing |
| Evidence selection | [evidence.py](../roshcut/ai/evidence.py) | A sample, up to eight regions, an interval and an optional operator-supplied image |
| Provider dispatch and plan binding | [providers](../roshcut/ai/providers/__init__.py) | Host-controlled mapping from choices to Edit Plan 1.0, local validation and measurements |
| HTTP boundary | [chat.py](../roshcut/ai/providers/chat.py) | One local or hosted Chat Completions exchange with explicit permissions and limits |
| Director evidence | [tools.py](../roshcut/ai/tools.py) | Typed report projection, protected intervals, mask envelopes and optional actions |
| Director loop | [director.py](../roshcut/ai/director.py) | Dynamic choice schema, bounded evidence requests, whole-plan validation and corrections |
| Director output | [director_cli.py](../roshcut/ai/director_cli.py) | Private trace on a normal stop, validated plan and inspection on success |
| Source geometry | [geometry.py](../roshcut/geometry.py) | Shared display orientation for analysis and execution |
| Render job | [executor.py](../roshcut/planning/executor.py) | Media checks, frame mapping, staged output and manifest |
| Visual composition | [composite.py](../roshcut/planning/composite.py) | Source masks, crop, zoom, projected highlights, camera and titles |
| Timed text | [subtitles.py](../roshcut/planning/subtitles.py) | Shared caption groups for burned text and SRT |
| Audio mix | [mix.py](../roshcut/planning/mix.py) | Cut and clean speech, add local cues, enforce mutes and measure levels |
| Profile resolution | [memory.py](../roshcut/ai/memory.py), [profile_cli.py](../roshcut/ai/profile_cli.py) | Local settings, portable corrections and a validated 1.1 plan |
| Review host | [reviewer.py](../roshcut/ai/reviewer.py) | Bounded correction, findings, private staging and stop decisions |
| Label tracking | [tracking.py](../roshcut/vision/tracking.py) | Source patches and shifts on the kept timeline |
| Encoded verification | [verification.py](../roshcut/vision/verification.py) | Per-view detail measurements after compression |

Phase 1 uses the first audio track, derives the frame count from PCM length and normalizes video to 30 fps. It protects timestamped words while shortening silence. When captions are disabled, the silence detector has no word boundaries. Phase 1 can alternate zoom levels after cuts and center-crop a talking head. A screen recording with a corner webcam needs a separate layout.

### How observations become decisions

A screen change records a time and sometimes a rectangle. A repeated corner face suggests where to look for a camera. OCR can flag a row near a network control. These observations may coincide with a word in the transcript. The one-shot adapter takes an operator-selected interval and can suggest blurs or highlights. The Director can instead consider several measured intervals from one report and ask for evidence before choosing actions. A human must still verify that the mask covers every affected frame and decide whether a zoom helps. The [analysis report](analysis.md#read-the-report) can inform an authored plan. It has no execution privileges.

The analyzer uses local files, FFprobe, FFmpeg and optionally Tesseract. Raw images travel to Tesseract over a local pipe. Model loading is optional and uses an existing local directory for this command. The first implementation keeps sample IDs and scores to support review. Continuous tracking, click classification and automatic redaction remain future work. [Decision 004](decisions/004-local-analysis.md) explains the sampling and privacy trade-offs.

### Single-request model boundary

```mermaid
flowchart LR
    A[Private analysis report] --> S[Select one frame and interval]
    S --> E[Numeric observations and generated IDs]
    J[Explicitly reviewed image] -.-> E
    E --> Route{Provider}
    Route -->|Default| Mock[In-process mock]
    Route -->|Loopback only| Local[Local llama.cpp]
    Route -->|Explicit remote permission| Gate{Image absent or separately approved?}
    Gate -->|No| Stop[Stop before connecting]
    Gate -->|Yes| Cloud[OpenAI over HTTPS]
    Mock --> Choices[Validate choices]
    Local --> Choices
    Cloud --> Choices
    Choices -->|Valid| Bind[Bind local source and times]
    Choices -->|Invalid| Reject[Reject without retry]
    Bind --> Parse[Edit Plan validator]
    Parse -->|Valid| Draft[Private draft for review]
    Parse -->|Invalid| Reject
```

Only the operator can supply an image path. The selector ignores all paths and recognized strings in the report. The host generates a strict schema with one field per observed region. An adapter may suggest a blur, highlight or skip according to region type. The host supplies the logical source ID, timing, coordinates and action IDs. The model has no file or tool access through this interface. A skipped privacy candidate appears in the run metrics. See [decision 005](decisions/005-provider-boundary.md) for the reasoning and the [provider guide](providers.md) for limits and measured behavior.

### Director loop and trust boundary

The Director uses the same provider transports with a separate protocol, `director-v1`. Its tools select data from an in-memory catalog. The host can always inspect the entire local report. The model sees the brief and a numerical overview first, followed by only the tool results it requested. The single-request adapter's image option is unavailable in this loop.

```mermaid
flowchart TD
    Input[Local analysis report] --> Project[Validate numeric observations]
    Project --> Masks[Required privacy masks]
    Project --> Catalog[Screen, audio and camera options]
    Catalog --> Budget{Call budget remaining?}
    Budget -->|No| Hold[Trace only and human review]
    Budget -->|Yes| Turn[Mock, loopback or approved hosted request]
    Turn -->|Failure or review| Hold
    Turn -->|Tool request| Tool{Unused and allowed?}
    Tool -->|Yes| Observe[Add selected numeric evidence]
    Observe --> Budget
    Tool -->|No| Fix
    Turn -->|Ready to draft| Schema[Constrain the next reply to disclosed options]
    Schema --> Budget
    Turn -->|Choices| Bind[Bind intervals, layout and actions]
    Masks --> Bind
    Bind --> Validate{Edit Plan valid?}
    Validate -->|Yes| Write[Private draft, inspection and trace]
    Validate -->|No| Fix{Correction available?}
    Turn -->|Malformed decision| Fix
    Fix -->|No| Hold
    Fix -->|Yes| Code[Return a safe error code]
    Code --> Budget
```

For example, the [synthetic report](../examples/director/desktop.json) contains two nearby changes. Zooming on both produces overlapping actions. The host rejects that draft, gives the provider a bounded chance to revise it and writes only a validated result. The host retains masks even when the provider skips all optional edits. The [Director guide](director.md) documents exact bounds, file formats and stop reasons. [Decision 006](decisions/006-director-loop.md) records the trade-offs.

## Local preferences

The [profile command](preferences.md) stores only explicit fields and a template name. A Director job can select this file before inference. The provider receives exactly the same choices, brief and numeric evidence as a job without preferences. Only the local host applies the settings after it has a valid proposal. A free-form brief guides the provider. A typed job override determines the exact value.

```mermaid
flowchart TD
    Template[Built-in template] --> Resolve[Resolve each field and record its origin]
    File[Explicit profile] --> Resolve
    Job[One-time settings] --> Resolve
    Draft[Validated Director proposal] --> Pace[Keep or shorten selected cuts]
    Resolve --> Pace
    Pace --> Apply[Apply presentation choices]
    Existing[Existing plan with fixed cuts] --> Apply
    Resolve --> Apply
    Apply --> Gate{Protected actions and regions unchanged?}
    Gate -->|No| Reject[Stop]
    Gate -->|Yes| Plan[Revalidate Edit Plan 1.1]
    Plan --> Check[Review using stored crop and style]
    Pair[Two selected revisions] --> Diff[Compare portable settings]
    Diff -->|Preview| Operator[Operator]
    Operator -->|Explicit save| File
```

A profile cannot request a new cut, change a mask, move a source box or grant publication rights. Display choices can still change which content is visible. The renderer and reviewer share one crop function, including the resolved zoom ramp. The reviewer keeps the style when it adds masks. [Decision 009](decisions/009-profile-resolution.md) explains why style travels with the plan. Profile updates never modify existing plans.

## Target architecture

The following diagram is a design for the rest of Phase 2. The solid boundary between proposals and execution is the Edit Plan validator. The system must be able to inspect a plan when the model is unavailable.

```mermaid
flowchart TD
    File[Original recording] --> A[Local analyzer]
    A --> Evidence[Transcript, scenes, boxes, audio and sampled frames]
    Evidence --> Tools[Read-only evidence tools]
    Request[User brief and preferences] --> Director
    Director[Director orchestrator] -->|Bounded requests| Tools
    Tools -->|Selected evidence| Director
    Director <-->|Redacted context and structured replies| Provider[Cloud or local model adapter]
    Director --> Plan[Candidate Edit Plan]
    Human[Human editor] --> Plan
    Plan --> Check{Contract and policy checks}
    Check -->|Errors with remaining budget| Director
    Check -->|Valid| Map[Deterministic schedule]
    Map --> Preview[Preview executor]
    Preview --> Review{Technical and editorial review}
    Review -->|Revision within budget| Director
    Review -->|Uncertain or budget exhausted| Hold[Human review]
    Hold --> Human
    Review -->|Approved plan revision| Export[Full resolution render]
    Export --> Verify[Verify final file and masks]
    Verify -->|Pass| Deliver[Local artifacts]
    Verify -->|Fail| Hold
```

### Data ownership

1. **The analyzer owns observations.** Probe duration, rotation and audio offset once. Store word times, quiet intervals, scene changes, OCR boxes, face tracks and thumbnails against the oriented source. Keep model confidence and frame provenance. A missing observation should stay unknown.
2. **The Director owns proposals.** Combine a user brief, explicit preferences, evidence and editing rules. A provider adapter translates tool calls and responses. A manual editor can skip this step entirely.
3. **The validator owns acceptance.** Parse the exact supported version and check all references, bounds and conflicting intervals. The future policy layer independently checks source identity, protected regions, approved assets and resource limits. A structural pass alone cannot authorize export.
4. **The scheduler owns time.** Subtract cuts once. Use the resulting spans for captions, overlays, audio and video. A preview and a final render must use the same validated plan and the same frame clock.
5. **The executor owns pixels and samples.** The local executor checks media and plan compatibility, resolves regions and applies the validated schedule. A trusted source digest can pin the recording. The model cannot invoke FFmpeg, choose file paths or issue shell commands.
6. **The reviewer owns findings.** Return the affected action IDs, frame ranges and visible errors. The host enforces retry limits, records approval against a revision, and requests human review if privacy or meaning is uncertain.

## How a cut changes time

Each kept span stores the included source frame `first`, excluded frame `stop` and the output frame `offset` where playback resumes. For a kept source frame `n`, the output frame is `offset + n - first`. A removed frame has no output location. At 48 kHz and 30 fps each frame covers exactly 1,600 PCM samples.

In the [tutorial example](../examples/plans/tutorial.json), a 30-second source loses two seconds at the start and one second in the middle.

| Source frames | Meaning | Output frames |
| --- | --- | --- |
| [0, 60) | Lead-in removed | — |
| [60, 300) | First kept span | [0, 240) |
| [300, 330) | Pause removed | — |
| [330, 900) | Second kept span | [240, 810) |
| [660, 765) | Mask the network label | [570, 675) |
| [675, 750) | Emphasize the toggle | [585, 660) |

The zoom begins at 19.5 seconds in the edit. The mask starts half a second earlier and ends half a second later. Removing another pause changes the calculated output times while the source observations remain valid.

## Rendering order and privacy

The [render command](render.md) accepts an original recording, a plan and optional original word times. FFprobe supplies stream metadata. FFmpeg subprocesses exchange local RGB frames and PCM with the Python executor. Neither the Director nor a provider runs in this path. [Decision 007](decisions/007-plan-execution.md) explains the order of transformations.

```mermaid
flowchart TD
    Schedule[Validated spans and output events] --> Keep[Keep oriented source frames]
    Keep --> Blur[Apply every active source mask]
    Blur --> Main[Crop, zoom and project highlights]
    Blur --> Camera[Optional camera crop]
    Main --> Compose[Compose layout and titles]
    Camera --> Compose
    Schedule --> Words[Remap words and apply overrides]
    Words --> Compose
    Words --> SRT[Optional edited SRT]
    Schedule --> Sound[Cut PCM and fade joins]
    Sound --> Silence[Mute source samples]
    Silence --> Clean[Optional speech cleanup]
    Clean --> Mix[Mix local effects and enforce final mutes]
    Mix -->|Meter levels| Compose
    Compose --> Encode[FFmpeg H.264 and AAC]
    Mix --> Encode
    Encode --> Verify[Check streams, timing and frame count]
    Verify --> Stage[Save MP4, plan and manifest]
    SRT --> Stage
```

Deriving **every** view from the same masked frame protects overlapping crops. A label that moves outside the requested box can still be readable. Inspect the encoded file before, during and after transitions. Check titles, caption text and audio separately. A mask cannot obscure text added later. Lossy audio can retain small transients around mute boundaries.

The schedule flags a requested blur. The render manifest always sets `review_required` to true. A successful encode confirms the media checks only. Use the [review command](review.md) to check a candidate and retain its revision history.

## Review and revision boundary

```mermaid
flowchart TD
    Start[Recording and explicit plan] --> Validate[Validate revision and fit text]
    Validate -->|Overflow| Block[Report only and discard previews]
    Validate -->|Fits| Render[Render full-resolution private MP4]
    Render --> Track[Locate original mask patches on kept frames]
    Track --> Check[Check source boxes and encoded screen and camera]
    Check -->|No blocking findings| Manual[Candidate and warnings for a person]
    Check -->|Findings| Budget{Repairable gap and revision available?}
    Budget -->|No| Block
    Budget -->|Yes| Revise[Add transition masks and retain original actions]
    Revise --> Validate
```

The host resolves the original plan once, then stores each attempted plan and hashes its encoded output. The first attempt establishes the source evidence. The second uses those same in-memory patches so a wider mask cannot change the comparison target. Corrections can only add masks. Cut timing, source, zoom and text stay fixed. Only the local FFmpeg processes and the Python host handle pixels. No review data crosses a provider boundary.

The [review guide](review.md#algorithm-and-bounds) documents thresholds and blind spots. Missing observations, incomplete crops and warnings require human interpretation. [Decision 008](decisions/008-local-review.md) records the trade-offs. Semantic feedback to the Director and approval tracking remain proposed.

## Artifacts and module boundaries

| Artifact | Clock | Producer | Consumer |
| --- | --- | --- | --- |
| `words.json` | Original seconds | ASR or human correction | Captions, silence protection and optional analysis alignment |
| `analysis.json` and optional PNGs | Original frames | Local analyzer | Human review, one-shot selection and numeric Director inputs |
| `timeline.json` | Original and edited frames | Phase 1 | Importer or human review |
| `*.profile.json` | Independent of media | Explicit profile command | Local resolver only |
| `*.plan.json` | Original frames | Author, adapter host, Director or profile application | Strict versioned validator |
| Inspection JSON | Both frame spaces | Scheduler | Debugging and comparison |
| `director.json` | Original frames and request sequence | Director host | Private review of tool use, limits, rejections and accepted choices |
| `captions.srt` | Edited milliseconds | Caption grouper | Subtitle player |
| `executed.plan.json` | Original frames | Executor | Reproduce the resolved edits with the same inputs |
| `render.json` | Both frame spaces | Executor | Check source fingerprint, output settings, schedule and review requirement |
| `video.mp4` | Edited frames and audio | FFmpeg encoder | Human review |
| `review.json` and `revision-N.plan.json` | Action IDs plus source and output frames | Local reviewer | Operator comparison and manual review |

The source ID is a logical identifier. The executor records a source fingerprint and checks for changes during the job. Pass `--source-sha256` with a previously trusted digest to reject another file with identical dimensions and duration. A plan includes no credentials, arbitrary paths or network destinations. Store drafts, transcripts and screenshots privately outside the public repository.

### Proposed modules

The table below lists possible additions to the shipped CLI, planner, analysis, Director, review and profile modules.

| Proposed module | Responsibility |
| --- | --- |
| `tools/` | Typed frame, audio, transcript and preview operations with host-enforced limits |
| `templates/`, `prompts/` | Versioned tutorial, talking-head and podcast defaults, Director and reviewer instructions |

A future web interface or queue worker can submit the same local job contract. Keeping model providers behind adapters and FFmpeg behind the execution boundary allows new clients to share the same validation rules.

## Where to go next

Run the [worked example](edit-plan.md#inspect-a-plan), follow the [Director walkthrough](ai-director.md), render the [synthetic tutorial](render.md#run-a-reproducible-example-without-a-recording), then read the [decision records](decisions/README.md) for alternatives and constraints. The [roadmap](roadmap.md) defines what remains before automatic editing can ship.
