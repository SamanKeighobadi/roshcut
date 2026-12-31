"""Frontal face localization and repeated corner inset estimates."""

from collections import defaultdict

import cv2 as cv
import numpy as np


class FaceDetector:
    def __init__(self):
        self.detector = cv.CascadeClassifier(
            cv.data.haarcascades + "haarcascade_frontalface_default.xml"
        )
        if self.detector.empty():
            raise RuntimeError("Missing OpenCV face cascade")

    def detect(self, image, geo):
        gray = cv.cvtColor(image, cv.COLOR_BGR2GRAY)
        size = gray.shape[::-1]
        boxes = self.detector.detectMultiScale(
            gray, scaleFactor=1.1, minNeighbors=5, minSize=(24, 24)
        )
        results = []
        for rect in sorted(boxes, key=lambda box: -int(box[2]))[:12]:
            x, y, w, h = map(int, rect)
            item = {"box": geo.project(rect, size)}
            cx, cy = x + w // 2, y + h // 2
            if (
                min(cx, size[0] - cx) < 0.30 * size[0]
                and min(cy, size[1] - cy) < 0.30 * size[1]
                and w < min(size) * 0.25
            ):
                item["corner"] = ("top" if cy < size[1] / 2 else "bottom") + (
                    "_left" if cx < size[0] / 2 else "_right"
                )
                circle = find_circle(gray, cx, cy, w)
                item["inset_method"] = "circle" if circle else "face_padding"
                item["inset"] = geo.project(circle or (cx - w, cy - w, 2 * w, 2 * w), size)
            results.append(item)
        return results


def find_circle(gray, cx, cy, width):
    """Search only around a detected face. Reject circles too far from the face."""
    x, y = max(0, cx - 2 * width), max(0, cy - 2 * width)
    crop = gray[y : cy + 2 * width, x : cx + 2 * width]
    circles = cv.HoughCircles(
        cv.medianBlur(crop, 5),
        cv.HOUGH_GRADIENT,
        1,
        width,
        param1=90,
        param2=30,
        minRadius=int(0.8 * width),
        maxRadius=int(1.7 * width),
    )
    if circles is not None:
        for u, v, r in circles[0]:
            a, b, r = round(x + float(u)), round(y + float(v)), round(float(r))
            if (a - cx) ** 2 + (b - cy) ** 2 < (0.55 * r) ** 2:
                return a - r, b - r, 2 * r, 2 * r
    return None


def camera_candidates(samples):
    """Require independent observations at least half a second apart in one corner."""
    corners = defaultdict(list)
    for sample in samples:
        seen = set()
        for face in sample["faces"]:
            corner = face.get("corner")
            if corner and corner not in seen:
                corners[corner].append((sample["frame"], face["inset"]))
                seen.add(corner)
    candidates = []
    for corner, items in sorted(corners.items()):
        keys = ("x", "y", "width", "height")
        boxes = np.array([[b[k] for k in keys] for _, b in items])
        center = np.median(boxes, axis=0)
        stable = np.max(np.abs(boxes - center), axis=1) <= max(4, min(center[2:]) * 0.22)
        frames = [n for (n, _), keep in zip(items, stable) if keep]
        if len(frames) < 2 or frames[-1] - frames[0] < 15:
            continue
        box = dict(zip(keys, map(int, np.median(boxes[stable], axis=0))))
        candidates.append(
            {
                "corner": corner,
                "box": box,
                "observed_frames": frames,
                "sample_support": round(len(frames) / len(samples), 4),
            }
        )
    return candidates
