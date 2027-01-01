"""Measure detail retained in matched patches of the encoded portrait video."""

from collections import Counter, defaultdict

import cv2 as cv
import numpy as np

from ..planning.composite import Compositor, viewport
from .frames import decode


def views(comp, n, zoom):
    target = comp.regions[zoom[0].target] if zoom else None
    crop = viewport(comp.bounds, comp.screen_size, zoom, target, n)
    yield "screen", crop, comp.screen_size, comp.origin if comp.panel else (0, 0), False
    if comp.panel:
        crop = viewport(comp.camera, comp.cam_size, None, None, n)
        yield "camera", crop, comp.cam_size, comp.cam_at, comp.circle


def measure(frame, match, crop, size, origin, circle):
    """Sample decoded luma at projected source centers and compare edge contrast."""
    x, y, r, b = crop
    left, top, right, bottom = match.box
    w, h = size
    yy, xx = np.mgrid[top:bottom, left:right].astype(np.float32)
    u = (xx + 0.5 - x) * w / (r - x)
    v = (yy + 0.5 - y) * h / (b - y)
    visible = (u >= 0) & (u < w) & (v >= 0) & (v < h)
    if circle:
        visible &= (u / w - 0.5) ** 2 + (v / h - 0.5) ** 2 < 0.25
    if not visible.any():
        return "outside"
    if not visible.all() or min(np.ptp(u), np.ptp(v)) < 4:
        return "partial"
    sample = cv.remap(frame, u + origin[0] - 0.5, v + origin[1] - 0.5, cv.INTER_LINEAR)

    def detail(img):
        values = img.astype(np.float32)
        return values - cv.GaussianBlur(values, (0, 0), 2)

    ref = detail(match.patch)
    if ref.std() < 5:
        return "uncertain"
    # A sharp surviving copy has positive contrast aligned with the source.
    ratio = float(np.sum(ref * detail(sample)) / np.sum(ref**2))
    return "residual" if ratio >= 0.18 else "attenuated"


def verify(video, plan, events, matches):
    counts = defaultdict(Counter)
    residual = []
    comp = Compositor(plan, events, None, None, None)
    by_frame = defaultdict(list)
    for m in matches:
        by_frame[m.output].append(m)
    if not by_frame:
        return {}, []
    # Group nearby observations and bound the number of FFmpeg selection terms.
    windows = []
    for n in sorted(by_frame):
        if windows and n <= windows[-1][1] + 6:
            windows[-1] = (windows[-1][0], n + 1)
        else:
            windows.append((n, n + 1))
    if len(windows) > 64:
        raise ValueError("Too many disjoint verification windows")
    indices = (n for a, b in windows for n in range(a, b))
    with decode(video, comp.size, ranges=windows) as frames:
        for n, rgb in zip(indices, frames, strict=True):
            if n not in by_frame:
                continue
            frame = cv.cvtColor(rgb, cv.COLOR_BGR2GRAY)
            zoom = next((e for e in events if e[0].type == "zoom" and e[1] <= n < e[2]), None)
            for view, *geometry in views(comp, n, zoom):
                for m in by_frame[n]:
                    result = measure(frame, m, *geometry)
                    counts[view][result] += 1
                    if result == "residual":
                        residual.append((m, view))
    return dict(counts), residual
