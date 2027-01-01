"""Source geometry after FFmpeg display rotation."""

from dataclasses import dataclass
from math import ceil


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
