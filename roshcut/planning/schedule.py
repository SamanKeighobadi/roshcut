"""Resolve cuts without opening media, creating files or running a renderer."""

from dataclasses import asdict

from ..timeline import FPS, Span
from .schema import Cut, EditPlan


def kept_spans(plan: EditPlan) -> list[Span]:
    cuts = sorted((a for a in plan.actions if isinstance(a, Cut)), key=lambda a: a.start_frame)
    spans = []
    cursor = offset = 0
    for cut in cuts:
        if cursor < cut.start_frame:
            span = Span(cursor, cut.start_frame, offset)
            spans.append(span)
            offset += span.length
        cursor = cut.end_frame
    if cursor < plan.source.frames:
        spans.append(Span(cursor, plan.source.frames, offset))
    return spans


def inspect_plan(plan: EditPlan) -> dict:
    """Map each surviving action to the edited clock. Adjacent fragments stay contiguous."""
    spans = kept_spans(plan)
    frames = spans[-1].offset + spans[-1].length
    events, skipped = [], []
    for action in sorted(plan.actions, key=lambda a: (a.start_frame, a.id)):
        if isinstance(action, Cut):
            continue
        first = stop = None
        for span in spans:
            left = max(span.first, action.start_frame)
            right = min(span.stop, action.end_frame)
            if left < right:
                if first is None:
                    first = span.offset + left - span.first
                stop = span.offset + right - span.first
        if first is None:
            skipped.append(action.id)
        else:
            events.append(
                {"id": action.id, "type": action.type, "start_frame": first, "end_frame": stop}
            )
    return {
        "source_id": plan.source.id,
        "fps": FPS,
        "output_frames": frames,
        "duration": frames / FPS,
        "spans": [asdict(s) for s in spans],
        "events": events,
        "fully_cut": skipped,
        "privacy_review_required": any(a.type == "blur" for a in plan.actions),
    }
