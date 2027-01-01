# Architecture decision records

[System map](../architecture.md) · [Roadmap](../roadmap.md) · [How to contribute](../../CONTRIBUTING.md)

A decision record preserves the reason for a design choice when the implementation changes. **Accepted** describes a rule in the current contract. **Proposed** describes a direction that still needs implementation and evidence. Supersede a decision by linking both records, preserving the original context.

| Record | Status | Decision |
| --- | --- | --- |
| [001](001-plan-boundary.md) | Accepted | Use one provider-independent plan and validate it locally. |
| [002](002-time-and-space.md) | Accepted | Use original frames and oriented source pixels. |
| [003](003-provider-and-review.md) | Proposed | Limit provider access, review revisions and verify privacy at export. |
| [004](004-local-analysis.md) | Accepted | Gather bounded local observations and separate them from editing decisions. |
| [005](005-provider-boundary.md) | Accepted | Restrict model replies to choices for selected regions and validate the resulting draft locally. |
| [006](006-director-loop.md) | Accepted | Control evidence disclosure, mandatory masks and correction budgets in the Director host. |
| [007](007-plan-execution.md) | Accepted | Use one schedule for rendering, protect source pixels before copying and mute after cue mixing. |
| [008](008-local-review.md) | Accepted | Check full-resolution previews locally, allow one additive revision and require human review. |
| [009](009-profile-resolution.md) | Accepted | Resolve explicit local profiles into Edit Plan 1.1 and preserve protected edits. |
