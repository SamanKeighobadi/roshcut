"""Look for short translations of a masked label on the original frame clock."""

from collections import defaultdict
from dataclasses import dataclass

import cv2 as cv
import numpy as np

from ..planning.composite import rect
from .frames import decode


@dataclass(frozen=True)
class Match:
    action: str
    source: int
    output: int
    box: tuple[int, int, int, int]
    patch: np.ndarray
    shift: tuple[int, int]


def templates(frame, region):
    # Favor a distinctive small patch. A whole panel can include unrelated motion.
    x, y, r, b = rect(region)
    dx, dy = region.width // 24, region.height // 7
    x, y = x + dx, y + dy
    crop = frame[y : b - dy, x : r - dx]
    # For long labels, either end can be occluded during a transition.
    for tile in np.array_split(crop, 2 if crop.shape[1] > 128 else 1, axis=1):
        h, w = min(32, tile.shape[0]), min(96, tile.shape[1])
        energy = cv.convertScaleAbs(cv.Laplacian(tile, cv.CV_32F))
        sums = cv.integral(energy)
        scores = sums[h:, w:] - sums[:-h, w:] - sums[h:, :-w] + sums[:-h, :-w]
        _, _, _, (i, j) = cv.minMaxLoc(scores)
        patch = tile[j : j + h, i : i + w].copy()
        if patch.std() >= 8:
            yield x + i, y + j, patch
        x += tile.shape[1]


def locate(frame, ref):
    x, y, patch = ref
    h, w = patch.shape
    left, top = max(x - 160, 0), max(y - 200, 0)
    search = frame[top : y + h + 200, left : x + w + 160]
    scores = cv.matchTemplate(search, patch, cv.TM_CCOEFF_NORMED)
    _, score, _, (i, j) = cv.minMaxLoc(scores)
    if score < 0.75:
        return None
    # Prefer the expected position if a repeated pattern is equally convincing.
    if scores[y - top, x - left] >= score - 0.005:
        return x, y
    return left + i, top + j


def track(source, plan, spans):
    """Keep only matching patches in memory. Never persist pixels or text."""
    regions = {r.id: r for r in plan.regions}
    clock = {n: s.offset + n - s.first for s in spans for n in range(s.first, s.stop)}
    matches = []
    summary = {}
    windows = {}
    anchors = defaultdict(list)
    for a in plan.actions:
        if a.type != "blur":
            continue
        r = regions[a.target]
        first, stop = max(0, a.start_frame - 6), min(plan.source.frames, a.end_frame + 6)
        if not any(n in clock for n in range(a.start_frame, a.end_frame)):
            continue
        if not (12 <= r.width <= 512 and 8 <= r.height <= 96):
            summary[a.id] = {"status": "unsupported_size"}
        elif (
            len(windows) >= 8
            or stop - first > 360
            or sum(map(len, windows.values())) + stop - first > 600
        ):
            summary[a.id] = {"status": "limit"}
        else:
            windows[a.id] = range(first, stop)
            anchor = (a.start_frame + a.end_frame) // 2
            anchors[anchor].append((a.id, r))
            summary[a.id] = {"status": "tracking", "anchor": anchor, "checked": 0, "matched": 0}
    if not windows:
        return matches, summary
    size = plan.source.width, plan.source.height
    refs = {}
    with decode(source, size, sorted(anchors)) as stream:
        for index, frame in zip(sorted(anchors), stream, strict=True):
            gray = cv.cvtColor(frame, cv.COLOR_BGR2GRAY)
            for key, region in anchors[index]:
                patches = list(templates(gray, region))
                if not patches:
                    summary[key]["status"] = "low_contrast"
                else:
                    refs[key] = patches
    intervals = []
    for window in sorted(windows.values(), key=lambda w: w.start):
        if intervals and intervals[-1][1] >= window.start:
            intervals[-1] = (intervals[-1][0], max(window.stop, intervals[-1][1]))
        else:
            intervals.append((window.start, window.stop))
    indices = (n for a, b in intervals for n in range(a, b))
    with decode(source, size, ranges=intervals) as stream:
        for n, frame in zip(indices, stream, strict=True):
            if n not in clock:
                continue
            gray = cv.cvtColor(frame, cv.COLOR_BGR2GRAY)
            for key, patches in refs.items():
                if n not in windows[key]:
                    continue
                summary[key]["checked"] += 1
                found = False
                for ref in patches:
                    pos = locate(gray, ref)
                    if pos is None:
                        continue
                    found = True
                    x, y = pos
                    h, w = ref[2].shape
                    matches.append(
                        Match(
                            key,
                            n,
                            clock[n],
                            (x, y, x + w, y + h),
                            gray[y : y + h, x : x + w].copy(),
                            (x - ref[0], y - ref[1]),
                        )
                    )
                summary[key]["matched"] += int(found)
                if not found:
                    missing = summary[key].setdefault("unmatched_source_intervals", [])
                    if missing and missing[-1][1] == n:
                        missing[-1][1] = n + 1
                    else:
                        missing.append([n, n + 1])
    return matches, summary
