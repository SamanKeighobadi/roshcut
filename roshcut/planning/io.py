"""Strict JSON input. A plan never supplies a path to any other resource."""

import json
from pathlib import Path
from typing import Literal

from pydantic import Field

from ..timeline import FPS
from .schema import Cut, EditPlan, NonNegative, Positive, Record, Source, StyledEditPlan

MAX_BYTES = 2 * 1024 * 1024


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _reject_constant(_):
    raise ValueError("non-finite number in JSON")


def decode_json(data: bytes, *, limit=MAX_BYTES):
    """Parse bounded, unambiguous JSON across local files and model replies."""
    if len(data) > limit:
        raise ValueError(
            "file exceeds the 2 MiB limit" if limit == MAX_BYTES else "JSON size limit exceeded"
        )
    try:
        return json.loads(
            data.decode("utf-8-sig"), object_pairs_hook=_unique, parse_constant=_reject_constant
        )
    except RecursionError as exc:
        raise ValueError("JSON nesting too deep") from exc


def _read(path: Path):
    with path.open("rb") as stream:
        return stream.read(MAX_BYTES + 1)


def parse_plan(data: str | bytes) -> EditPlan:
    raw = data.encode() if isinstance(data, str) else data
    data = decode_json(raw)
    if isinstance(data, dict) and data.get("version") == "1.1":
        return StyledEditPlan.model_validate(data)
    return EditPlan.model_validate(data)


def load_plan(path: Path) -> EditPlan:
    return parse_plan(_read(path))


class _Span(Record):
    first: NonNegative
    stop: Positive
    offset: NonNegative


class _Timeline(Record):
    fps: Literal[30]
    duration: float
    spans: list[_Span] = Field(min_length=1, max_length=1001)


def from_timeline(source: Source, path: Path) -> EditPlan:
    """Recover explicit cuts from a Phase 1 timeline, including head and tail trims."""
    timeline = _Timeline.model_validate(decode_json(_read(path)))
    cuts = []
    cursor = offset = 0
    for s in timeline.spans:
        if not cursor <= s.first < s.stop <= source.frames or s.offset != offset:
            raise ValueError("invalid timeline bounds, order or offset")
        if cursor < s.first:
            cuts.append(
                Cut(type="cut", id=f"cut_{len(cuts) + 1}", start_frame=cursor, end_frame=s.first)
            )
        cursor = s.stop
        offset += s.stop - s.first
    if abs(timeline.duration - offset / FPS) > 1e-6:
        raise ValueError("timeline duration disagrees with spans")
    if cursor < source.frames:
        cuts.append(
            Cut(type="cut", id=f"cut_{len(cuts) + 1}", start_frame=cursor, end_frame=source.frames)
        )
    return EditPlan(version="1.0", source=source, actions=tuple(cuts))
