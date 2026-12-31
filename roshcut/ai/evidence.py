"""Build a small, allowlisted view of one analyzed frame."""

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Literal

from PIL import Image, ImageDraw

from ..planning.io import decode_json
from ..planning.schema import Record, Region, Source

MAX_REPORT = 32 * 1024 * 1024
MAX_IMAGE = 8 * 1024 * 1024
MAX_REGIONS = 8


class Observation(Record):
    kind: Literal["privacy", "camera", "change"]
    region: Region


@dataclass(frozen=True)
class Evidence:
    source: Source
    frame: int
    start: int
    stop: int
    observations: tuple[Observation, ...]
    image: bytes | None = None

    def summary(self):
        return {
            "source": self.source.model_dump(exclude={"id"}),
            "frame": self.frame,
            "start_frame": self.start,
            "end_frame": self.stop,
            "regions": [o.model_dump() for o in self.observations],
        }


def _read(path: Path, limit: int):
    if not path.is_file():
        raise ValueError("Expected a regular local file")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Input file too large")
    return data


def _thumbnail(image: Image.Image):
    image = image.convert("RGB")
    image.thumbnail((768, 768))
    image.info.clear()
    output = BytesIO()
    image.save(output, format="JPEG", quality=85)
    return output.getvalue()


def _reviewed_image(path, source):
    with Image.open(BytesIO(_read(path, MAX_IMAGE)), formats=["PNG", "JPEG"]) as image:
        if max(image.size) > 4096 or getattr(image, "n_frames", 1) != 1:
            raise ValueError("Expected a single image up to 4096 pixels per side")
        if image.mode != "RGB" or "transparency" in image.info or image.getexif().get(274, 1) != 1:
            raise ValueError("Use an oriented RGB image without transparency")
        if abs(image.width * source.height - image.height * source.width) > max(
            source.width, source.height
        ):
            raise ValueError("Image aspect ratio differs from source")
        return _thumbnail(image)


def load_analysis(path: Path):
    report = decode_json(_read(path, MAX_REPORT), limit=MAX_REPORT)
    if report["version"] != "1.0":
        raise ValueError("Unsupported analysis version")
    return report


def select(path: Path, frame: int, stop: int, *, start=None, image=None) -> Evidence:
    """Ignore file references, transcript strings, OCR values and free text in the report."""
    report = load_analysis(path)
    source = Source.model_validate(report["source"])
    start = frame if start is None else start
    if not 0 <= start <= frame < stop <= source.frames:
        raise ValueError("The source interval must contain the selected frame")
    samples = [s for s in report["samples"] if s["frame"] == frame]
    if len(samples) != 1 or type(samples[0]["frame"]) is not int:
        raise ValueError("Select exactly one existing sampled frame")
    observations = []

    def add(kind, box):
        if len(observations) == MAX_REGIONS:
            raise ValueError("Too many candidate regions for one request")
        region = Region(id=f"r{len(observations)}", **box)
        if region.x + region.width > source.width or region.y + region.height > source.height:
            raise ValueError("Observation outside the source")
        observations.append(Observation(kind=kind, region=region))

    for item in samples[0].get("ocr", {}).get("privacy_candidates", []):
        add("privacy", item["box"])
    for camera in report["camera_candidates"]:
        if frame in camera["observed_frames"]:
            add("camera", camera["box"])
    for event in report["events"]:
        if event["frame"] == frame and event["kind"] == "local_change":
            add("change", event["box"])
    if not observations:
        raise ValueError("No supported observations on the selected frame")
    picture = _reviewed_image(image, source) if image is not None else None
    return Evidence(source, frame, start, stop, tuple(observations), picture)


def example():
    """A synthetic, sanitized view of the desktop fixture before its label moves."""
    source = Source(id="demo", width=960, height=540, frames=60, fps=30)
    label = Region(id="r0", x=30, y=100, width=636, height=91)
    screen = Image.new("RGB", (source.width, source.height), "#30343c")
    draw = ImageDraw.Draw(screen)
    draw.rectangle((30, 100, 665, 190), fill="white")
    draw.text((64, 125), "demo@example.com", fill="black", font_size=32)
    draw.ellipse((793, 373, 947, 527), fill="#526984", outline="white", width=4)
    return Evidence(
        source, 8, 8, 15, (Observation(kind="privacy", region=label),), _thumbnail(screen)
    )
