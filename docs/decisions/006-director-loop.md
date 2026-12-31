# 006 · Keep evidence access, masks and correction limits in the host

**Status** · Accepted for the Phase 2.4 Director

[System map](../architecture.md) · [Director guide](../director.md) · [Provider boundary](005-provider-boundary.md)

## Context

The one-shot adapter suggests edits for one sample. A screen tutorial can have moving private labels, quiet speech, a corner camera and overlapping focus windows. A syntactically valid suggestion for each window can still yield a conflicting plan. The host needs to control what is disclosed and when to stop.

## Decision

Use a finite set of read-only operations on a validated local report. Construct possible edits from measured source times and boxes. Reveal only the numeric results requested by the provider. Keep OCR, transcript content, image paths and source identity outside the model conversation. The operator may supply an explicit brief.

Generate required blur actions independently of model choices. For a single moving candidate use the enclosing box across consecutive positive samples. Bind approved selections to original frames, validate the entire Edit Plan and inspect the shared schedule. A rejected attempt can receive a bounded correction with a host-authored error code. Reuse only recognized choices as feedback. End on the first valid draft, transport failure, provider review request or exhausted budget.

## Alternatives considered

- Giving a model arbitrary access to media and filesystem tools would expand the disclosure boundary and make cost harder to predict.
- Accepting independent valid region edits can still create conflicting zooms or cuts. Whole-plan validation catches interactions between choices.
- Silently removing a conflicting action would hide the editorial change. Returning an error leaves a trace of the correction and allows the provider to choose a different emphasis.
- Individual masks on isolated samples can leave gaps between nearby observations. A conservative envelope protects the known positions at the cost of obscuring some surrounding content.

## Consequences

The model chooses from a finite menu. It cannot supply arbitrary timing, request a new video decode, bypass review or publish an edit. Evidence extraction and clipping rules influence its decisions. Sampled masks still need independent visual verification. The CLI writes a private trace on a normal stop and withholds rejected plans. Multi-step hosted inference requires separate opt-in and an explicit call limit. The earlier one-request adapter keeps its original behavior. The broader review policy in decision 003 remains proposed.
