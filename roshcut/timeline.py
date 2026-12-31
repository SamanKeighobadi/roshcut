"""One integer frame clock for speech, cuts, PCM samples, and rendered frames."""

from dataclasses import dataclass, replace
from math import ceil, floor, isfinite

import numpy as np

FPS = 30
RATE = 48000
SPF = RATE // FPS
HOP = RATE // 100  # 10 ms


@dataclass(frozen=True)
class Word:
    text: str
    start: float
    end: float

    def __post_init__(self):
        if not isinstance(self.text, str) or not self.text.strip():
            raise ValueError("Empty word")
        if not (0 <= self.start < self.end and isfinite(self.end)):
            raise ValueError(f"Bad times for {self.text!r}")


@dataclass(frozen=True)
class Span:
    first: int  # source frame, inclusive
    stop: int  # source frame, exclusive
    offset: int  # first output frame

    @property
    def length(self):
        return self.stop - self.first


def plan(pcm, words, threshold=-45, minimum=0.35):
    """Keep 100 ms on either side of long quiet intervals. Never cut inside words."""
    frames = round(len(pcm) / SPF)
    if frames < 1:
        raise ValueError("Audio too short")
    original = [Span(0, frames, 0)]
    if minimum is None:
        return original
    count = len(pcm) // HOP
    blocks = pcm[: count * HOP].reshape(count, HOP)
    quiet = np.empty(count, dtype=bool)
    limit = (32768 * 10 ** (threshold / 20)) ** 2
    for i in range(0, count, 1000):
        chunk = blocks[i : i + 1000].astype(np.float32)
        quiet[i : i + 1000] = np.mean(chunk * chunk, axis=1) < limit
    if quiet.all():
        return original
    for w in words:
        quiet[floor(w.start * 100) : ceil(w.end * 100)] = False
    edges = np.flatnonzero(np.diff(quiet, prepend=False, append=False))
    spans = []
    cursor = offset = 0
    for a, b in edges.reshape(-1, 2).tolist():
        if b - a < ceil(minimum * 100):
            continue
        left = ceil((a + 10) * FPS / 100)
        right = floor((b - 10) * FPS / 100)
        if right <= left:
            continue
        if a > 0:
            spans.append(Span(cursor, left, offset))
            offset += left - cursor
        cursor = frames if b == count else right
    if cursor < frames:
        spans.append(Span(cursor, frames, offset))
    return spans


def remap(words, spans):
    """Convert original seconds to edited seconds, including words straddling a cut."""

    def at(t):
        for s in spans:
            if t < s.stop / FPS:
                return s.offset / FPS + max(0, t - s.first / FPS)
        return (spans[-1].offset + spans[-1].length) / FPS

    result = []
    for w in words:
        start, end = at(w.start), at(w.end)
        if round(end * 1000) > round(start * 1000):
            result.append(replace(w, start=start, end=end))
    return result


def cut_pcm(pcm, spans, path):
    with path.open("wb") as stream:
        for i, span in enumerate(spans):
            part = pcm[span.first * SPF : span.stop * SPF].copy()
            # At most half a frame of rounding error at the end of the source.
            if len(part) < span.length * SPF:
                part = np.pad(part, (0, span.length * SPF - len(part)))
            ramp = np.linspace(0, 1, min(RATE // 100, len(part) // 2))
            if i:
                part[: len(ramp)] = part[: len(ramp)] * ramp
            if i < len(spans) - 1:
                part[-len(ramp) :] = part[-len(ramp) :] * ramp[::-1]
            stream.write(part.astype("<i2", copy=False).tobytes())
