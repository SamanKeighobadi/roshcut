# Editing profiles and corrections

[Phase journal](phases.md) · [Architecture](architecture.md#local-preferences) · [Decision 009](decisions/009-profile-resolution.md) · [Plan versions](edit-plan.md#style-and-compatibility)

Phase 2.7 stores editing choices in a local file that you select for each job. The Director still needs evidence for the camera, zoom target and safe pauses. You can also restyle a finished plan without calling a model. Neither rendering nor review reads a profile. They use the settings recorded in the plan.

## Try a profile offline

Run these commands from the repository root after the [base installation](../README.md#install-on-ubuntu-or-debian). Use fresh names. This example uses a synthetic report and the mock Director.

```bash
roshcut profile create studio.profile.json --template tutorial \
  --set camera_position=left --set accent=mint --set zoom_scale=2
roshcut profile show studio.profile.json
roshcut director examples/director/desktop.json --profile studio.profile.json \
  --set pacing=keep --set zoom_scale=2.3 -o studio.roshcut
roshcut plan inspect studio.roshcut/draft.plan.json
```

Open `studio.roshcut/director.json` and compare the provider's choices with the final draft. The mock chose a cut. The job requested `pacing=keep`, so the plan retains all 300 frames. The zoom uses 2.3× for this job. The saved profile still says 2×. The required blur remains on source frames [78, 142). The camera moves to the left of the lower panel. Its source rectangle still comes from this recording.

Use `director --preview` with the same arguments to see the preference values and origins before a provider call. The `local_preferences` section is for the operator. It stays out of provider requests. Free-form `--brief` text goes to the selected inference provider. Use `--set` for exact requirements.

## Precedence and scope

The host checks privacy and plan constraints on every run. Within those constraints, the following order applies per field.

| Priority | Source | Example |
| --- | --- | --- |
| 1 | Job override | `--set zoom_scale=2.3` |
| 2 | Explicit saved field | `zoom_scale` set to 2 in the profile |
| 3 | Selected template | `tutorial` supplies 1.8 |
| 4 | Existing plan or Director default | A new Director zoom starts at 1.5 |

A job's `--template` replaces the template selection for that job. Saved fields still take precedence over template values. The `custom` template supplies no values. Omit all three options to produce the original Director behavior and Edit Plan 1.0.

| Template | Settings supplied |
| --- | --- |
| `tutorial` | 1.8× zoom, eight-frame ramp, circular camera, active word captions |
| `talking_head` | 1.2× zoom, ten-frame ramp, gentle cuts, plain captions |
| `custom` | Start with the draft as supplied |

Templates adjust existing choices. They cannot create a camera, locate a control, manufacture timestamps or switch a center crop into a two-panel layout.

## Settings

Run `roshcut profile fields` for field types, allowed values and template contents. The defaults in the type description apply to the underlying model. Only explicitly set values participate in profile resolution.

| Key | Values | Effect |
| --- | --- | --- |
| `accent` | `gold`, `mint`, `sky`, `peach` | Active word background, outlines, rim, meter and progress bar |
| `font` | `auto`, `vazirmatn`, `noto_arabic`, `dejavu` | Local title and caption font. A render or review `--font` overrides the selection. |
| `camera_position` | `left`, `center`, `right` | Horizontal position in the lower panel |
| `camera_shape` | `circle`, `rectangle` | Shape of a measured camera inset |
| `zoom_scale` | Greater than 1 and at most 4 | Set the scale of every selected zoom |
| `zoom_ramp_frames` | Integer 1–30 | Frames per eased edge, limited by each zoom's duration |
| `captions` | `word`, `plain`, `off` | Caption mode. Disabling captions with an explicit caption action fails. |
| `clean_audio` | `true`, `false` | Speech cleanup before effects |
| `pacing` | `standard`, `gentle`, `keep` | Fresh Director drafts only. Keep the chosen cuts, retain three more frames at each edge, or preserve all pauses. |

Gentle mode drops a cut if fewer than six frames remain to remove. It never expands a cut. The three named fonts select `Vazirmatn-Bold.ttf`, `NotoSansArabic-Bold.ttf` and `DejaVuSans-Bold.ttf` respectively. Install the selected font locally or pass a trusted file with `--font`. Use the same file for review. RoshCut downloads no fonts. A profile cannot store a path, arbitrary color code, provider choice, credentials, source coordinates, privacy exception or review bypass.

## Restyle an existing plan

```bash
roshcut profile apply examples/plans/tutorial.json --profile studio.profile.json \
  --set accent=sky -o revised.plan.json
roshcut plan validate revised.plan.json
```

The command creates a new 1.1 plan. It preserves existing cuts, blur and mute actions, source regions, titles, caption text and cue timing. A supplied zoom scale replaces individual zoom scales. Inspect the result, especially if the original had several scales. The original source and its matching words are still needed to render. [Run review](review.md) again after any change.

## Save a correction deliberately

Compare the two plans from the preceding example. The first command only prints the proposed changes. The second explicitly saves them.

```bash
roshcut profile learn studio.profile.json --before examples/plans/tutorial.json --after revised.plan.json
roshcut profile learn studio.profile.json --before examples/plans/tutorial.json --after revised.plan.json --save
roshcut profile update studio.profile.json --set camera_shape=rectangle --unset zoom_scale
roshcut profile show studio.profile.json
```

Learning is a field comparison. The plans must have identical source metadata. This comparison cannot prove file identity. Confirm that both plans refer to the same recording. The command can learn changes in display style, caption mode, cleanup and camera shape when both layouts include a camera. Zoom scale is learned only when both plans have the same zoom IDs and the revised scales agree. It never copies titles, words, cut locations, masks, provider replies or coordinates. It does not infer a pacing preference from deleted footage. No model is trained.

## Remove a profile

```bash
roshcut profile delete studio.profile.json --yes
roshcut director examples/director/desktop.json -o baseline.roshcut
```

The baseline mock draft keeps 277 frames. Existing drafts, traces and renders keep their own settings. Deleting the profile leaves these artifacts and independent backups intact. No default profile is discovered automatically. Explicitly naming a missing profile stops the job.

Profiles use a separate 1.0 file format. They are limited to 16 KiB, use the suffix `.profile.json` and reject unknown fields, duplicate keys and symbolic links. Creation is exclusive. Updates replace the selected profile atomically. Use a private directory and avoid concurrent writes to the same file.
