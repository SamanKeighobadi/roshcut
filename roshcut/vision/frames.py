"""Two-pass sampling on the renderer's normalized display clock."""

import itertools
import subprocess as sp
from contextlib import contextmanager
from dataclasses import dataclass
from math import ceil

import cv2 as cv
import numpy as np

from .. import media
from ..timeline import FPS


@dataclass(frozen=True)
class Geometry:
    width: int
    height: int
    rotation: int = 0

    def scaled(self, limit):
        scale = min(1.0, limit / max(self.width, self.height))
        return max(1, round(self.width * scale)), max(1, round(self.height * scale))

    def project(self, rect, size):
        """Map working pixels back to oriented source pixels, rounding edges outwards."""
        x, y, w, h = map(int, rect)
        sx, sy = size
        left = max(0, x * self.width // sx)
        top = max(0, y * self.height // sy)
        right = min(self.width, ceil((x + w) * self.width / sx))
        bottom = min(self.height, ceil((y + h) * self.height / sy))
        return {"x": left, "y": top, "width": right - left, "height": bottom - top}


def geometry(stream):
    angle = next(
        (d["rotation"] for d in stream.get("side_data_list", []) if "rotation" in d),
        stream.get("tags", {}).get("rotate", 0),
    )
    if float(angle) % 90:
        raise ValueError("Only right-angle rotations are supported")
    rotation = int(float(angle)) % 360
    w, h = stream["width"], stream["height"]
    return Geometry(h, w, rotation) if rotation % 180 else Geometry(w, h, rotation)


@contextmanager
def decode(path, size, indices=None):
    """Use FFmpeg autorotation before scaling. Never resample sparse selections."""
    w, h = size
    filters = [f"fps=fps={FPS}:start_time=0"]
    if indices is not None:
        expr = "+".join(f"eq(n\\,{n})" for n in indices)
        filters.append("select=" + expr)
    filters.append(f"scale={w}:{h}:flags=area")
    cmd = [
        *media.FF,
        *media.ALIGN,
        "-i",
        str(path),
        "-map",
        "0:V:0",
        "-vf",
        ",".join(filters),
        "-fps_mode",
        "passthrough",
        "-pix_fmt",
        "bgr24",
        "-f",
        "rawvideo",
        "pipe:1",
    ]

    def stream(pipe):
        while data := pipe.read(w * h * 3):
            if len(data) != w * h * 3:
                raise ValueError("Incomplete analysis frame")
            yield np.frombuffer(data, dtype=np.uint8).reshape(h, w, 3)

    with sp.Popen(cmd, stdout=sp.PIPE) as proc:
        try:
            yield stream(proc.stdout)
        finally:
            proc.stdout.close()
            proc.wait()
    if proc.returncode:
        raise RuntimeError("Could not decode the selected frames")


def change(before, after, geo):
    """Report a broad transition or the largest changing image component."""
    delta = cv.absdiff(before, after)
    score = float(np.mean(delta)) / 255
    if score >= 0.19:
        return {"kind": "scene", "score": round(score, 5)}
    mask = (np.max(delta, axis=2) > 42).astype("uint8")
    if np.count_nonzero(mask) < max(12, mask.size * 0.001):
        return None
    joined = cv.dilate(mask, np.ones((3, 3), np.uint8))
    _, _, stats, _ = cv.connectedComponentsWithStats(joined, connectivity=8)
    x, y, w, h, area = map(int, max(stats[1:], key=lambda row: row[4]))
    if area < max(20, mask.size * 0.002) or w < 4 or h < 4:
        return None
    box = geo.project((x, y, w, h), (mask.shape[1], mask.shape[0]))
    return {"kind": "local_change", "score": round(area / mask.size, 5), "box": box}


def scan(path, geo):
    """Scan every frame cheaply. Collapse nearby local changes within six frames."""
    events = []
    before = None
    count = 0
    with decode(path, geo.scaled(256)) as frames:
        for i, frame in enumerate(frames):
            count = i + 1
            event = change(before, frame, geo) if i else None
            before = frame
            if event is None:
                continue
            event["frame"] = i
            if (
                events
                and events[-1]["kind"] == event["kind"] == "local_change"
                and i - events[-1]["frame"] < 6
            ):
                if events[-1]["score"] < event["score"]:
                    events[-1] = event
            else:
                events.append(event)
    if not count:
        raise ValueError("The video has no decodable frames")
    return count, events


def select_frames(count, events, budget):
    """Reserve time coverage, then spend the remaining budget near transitions."""
    n = min(budget, count)
    reasons = {}

    def add(frame, reason):
        if 0 <= frame < count and (frame in reasons or len(reasons) < n):
            reasons.setdefault(frame, set()).add(reason)

    add(0, "first")
    add(count - 1, "last")
    for i in np.linspace(0, count - 1, max(2, n // 2), dtype=int):
        add(int(i), "periodic")
    ranked = sorted(events, key=lambda e: (e["kind"] != "scene", -e["score"], e["frame"]))
    # Avoid spending the entire budget on consecutive scroll events.
    distinct = []
    for e in ranked:
        if all(abs(e["frame"] - other["frame"]) >= FPS for other in distinct):
            distinct.append(e)
            if len(distinct) >= max(1, n // 4):
                break
    for e in distinct:
        add(e["frame"], e["kind"])
        if e["kind"] == "local_change":
            add(e["frame"] + 6, "after_change")
    for e in ranked:
        add(e["frame"], e["kind"])
    for e in ranked:
        add(e["frame"] + 3, "after_change")
        add(e["frame"] - 1, "before_change")
    while len(reasons) < n:
        keys = sorted(reasons)
        left, right = max(itertools.pairwise(keys), key=lambda p: p[1] - p[0])
        add((left + right) // 2, "periodic")
    return {i: sorted(reasons[i]) for i in sorted(reasons)}
