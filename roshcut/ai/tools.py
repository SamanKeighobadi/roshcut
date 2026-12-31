"""Read-only, numeric evidence for the Director. No media or external I/O."""

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ..planning.schema import NonNegative, Positive, Region, Source


class _Input(BaseModel):
    # Discard text, screenshots, paths and other unrelated analyzer fields.
    model_config = ConfigDict(strict=True, extra="ignore", allow_inf_nan=False)


class Box(_Input):
    x: NonNegative
    y: NonNegative
    width: Positive
    height: Positive

    def region(self, name, source):
        if self.x + self.width > source.width or self.y + self.height > source.height:
            raise ValueError("Observation outside source")
        return Region(id=name, **self.model_dump())


class Candidate(_Input):
    box: Box


class OCR(_Input):
    privacy_candidates: list[Candidate] = Field(max_length=128)


class Sample(_Input):
    frame: NonNegative
    ocr: OCR | None = None


class Event(_Input):
    kind: Literal["scene", "local_change"]
    frame: NonNegative
    box: Box | None = None


class Camera(Candidate):
    observed_frames: list[NonNegative] = Field(max_length=128)


class Interval(_Input):
    start_frame: NonNegative
    end_frame: Positive


class Gap(Interval):
    kind: Literal["digital_silence", "quiet"]


class Sound(_Input):
    words: list[Interval] = Field(max_length=50000)
    gaps: list[Gap] = Field(max_length=5000)


class Report(_Input):
    version: Literal["1.0"]
    source: Source
    samples: list[Sample] = Field(min_length=1, max_length=128)
    camera_candidates: list[Camera] = Field(max_length=4)
    events: list[Event] = Field(max_length=10000)
    audio: Sound | None


@dataclass(frozen=True)
class Option:
    id: str
    start: int
    stop: int
    choices: tuple[str, ...]
    region: Region | None = None
    event_frame: int | None = None

    def summary(self):
        item = {"id": self.id, "start": self.start, "stop": self.stop, "choices": self.choices}
        if self.event_frame is not None:
            item["event_frame"] = self.event_frame
        if self.region:
            item["box"] = self.region.model_dump(exclude={"id"})
        return item


@dataclass(frozen=True)
class Catalog:
    source: Source
    masks: tuple[Option, ...]
    tools: dict[str, tuple[Option, ...]]
    ocr_complete: bool

    def overview(self):
        return {
            "source": self.source.model_dump(exclude={"id"}),
            "required_masks": len(self.masks),
            "ocr_on_all_samples": self.ocr_complete,
            "available": {name: len(options) for name, options in self.tools.items()},
        }


def _privacy(report):
    """Cover each run of flagged samples, including the unsampled time between them."""
    masks = []
    run = []

    def protect():
        boxes = {
            (c.box.x, c.box.y, c.box.width, c.box.height)
            for s in run
            for c in s.ocr.privacy_candidates
        }
        # A single label may move. Cover its bounding envelope for the whole run.
        # With multiple labels we cannot infer identities, so retain every observed box.
        if all(len(s.ocr.privacy_candidates) == 1 for s in run):
            left = min(x for x, _, _, _ in boxes)
            top = min(y for _, y, _, _ in boxes)
            right = max(x + w for x, _, w, _ in boxes)
            bottom = max(y + h for _, y, _, h in boxes)
            boxes = {(left, top, right - left, bottom - top)}
        if len(masks) + len(boxes) > 120:
            raise ValueError("Too many privacy regions for one draft. Review the report manually.")
        for x, y, w, h in sorted(boxes):
            name = f"mask_{len(masks)}"
            box = Box(x=x, y=y, width=w, height=h).region(name, report.source)
            masks.append(
                Option(
                    name,
                    max(0, run[0].frame - 15),
                    min(report.source.frames, run[-1].frame + 16),
                    ("blur",),
                    box,
                )
            )

    for sample in report.samples:
        if sample.ocr and sample.ocr.privacy_candidates:
            run.append(sample)
        elif run:
            protect()
            run.clear()
    if run:
        protect()
    return tuple(masks)


def _screen(report, masks):
    """Prefer localized changes near a protected interaction, without targeting the label."""
    source = report.source
    ranked = []
    for e in report.events:
        if e.frame >= source.frames:
            raise ValueError("Event outside source")
        if e.kind == "scene":
            continue
        if not e.box:
            raise ValueError("Missing change box")
        box = e.box.region("change", source)
        area = box.width * box.height
        if area > source.width * source.height * 0.4:
            continue
        active = [m.region for m in masks if m.start <= e.frame < m.stop]
        cx, cy = box.x + box.width / 2, box.y + box.height / 2
        if any(m.x <= cx < m.x + m.width and m.y <= cy < m.y + m.height for m in active):
            continue
        near = any(
            abs(cx - m.x - m.width / 2) < source.width * 0.2
            and abs(cy - m.y - m.height / 2) < source.height * 0.2
            for m in active
        )
        ranked.append(((not near, area if near else -area, e.frame), e))
    chosen = []
    for _, e in sorted(ranked, key=lambda pair: pair[0]):
        if any(abs(e.frame - other.frame) < 30 for other in chosen):
            continue
        chosen.append(e)
        if len(chosen) == 4:
            break
    scenes = [e.frame for e in report.events if e.kind == "scene"]
    for i, e in enumerate(chosen):
        left = max((n for n in scenes if n <= e.frame), default=0)
        right = min((n for n in scenes if n > e.frame), default=source.frames)
        name = f"focus_{i}"
        yield Option(
            name,
            max(left, e.frame - 9),
            min(right, e.frame + 36),
            ("zoom", "highlight", "skip"),
            e.box.region(name, source),
            e.frame,
        )


def _sound(report, protected):
    audio = report.audio
    if audio is None:
        return
    for interval in [*audio.words, *audio.gaps]:
        if not interval.start_frame < interval.end_frame <= report.source.frames:
            raise ValueError("Invalid audio interval")
    if not audio.words:
        return
    # A quiet run alone cannot justify deleting missing speech or an on-screen step.
    blocked = [(w.start_frame, w.end_frame) for w in audio.words]
    blocked.extend((g.start_frame, g.end_frame) for g in audio.gaps if g.kind == "digital_silence")
    blocked.extend((item.start, item.stop) for item in protected)
    blocked.extend((e.frame, e.frame + 1) for e in report.events)
    blocked.sort()
    candidates = []
    end = 0
    index = 0
    for g in sorted(audio.gaps, key=lambda g: g.start_frame):
        if g.kind != "quiet":
            continue
        if g.start_frame < end:
            raise ValueError("Overlapping quiet intervals")
        end = g.end_frame
        start, stop = g.start_frame + 6, end - 6
        if stop - start < 6:
            continue
        while index < len(blocked) and blocked[index][1] <= start:
            index += 1
        if index == len(blocked) or blocked[index][0] >= stop:
            candidates.append((start, stop))
    longest = sorted(candidates, key=lambda pair: pair[0] - pair[1])[:4]
    for i, (start, stop) in enumerate(sorted(longest)):
        yield Option(f"pause_{i}", start, stop, ("cut", "skip"))


def catalog(data) -> Catalog:
    report = Report.model_validate(data)
    frames = [s.frame for s in report.samples]
    if frames != sorted(set(frames)) or frames[-1] >= report.source.frames:
        raise ValueError("Invalid sample order or bounds")
    if "privacy" in data:
        flagged = [s.frame for s in report.samples if s.ocr and s.ocr.privacy_candidates]
        if data["privacy"]["candidate_frames"] != flagged:
            raise ValueError("Privacy frame index disagrees with samples")
    masks = _privacy(report)
    screen = tuple(_screen(report, masks))
    tools = {"read_screen": screen, "analyze_audio": tuple(_sound(report, (*masks, *screen)))}
    cameras = sorted(report.camera_candidates, key=lambda c: -len(c.observed_frames))
    if cameras:
        camera = cameras[0]
        seen = camera.observed_frames
        if (
            seen != sorted(set(seen))
            or not set(seen) <= set(frames)
            or len(seen) < 2
            or seen[-1] - seen[0] < 15
        ):
            raise ValueError("Camera lacks independent supporting samples")
        region = camera.box.region("camera", report.source)
        tools["detect_faces"] = (
            Option("camera", 0, report.source.frames, ("screen_with_facecam", "skip"), region),
        )
    return Catalog(
        report.source,
        masks,
        {k: v for k, v in tools.items() if v},
        all(s.ocr is not None for s in report.samples),
    )
