"""Compose portrait RGB frames from the protected, oriented source."""

from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .schema import style_for
from .subtitles import label

GOLD = "#ffda44"


def rect(r):
    return r.x, r.y, r.x + r.width, r.y + r.height


def viewport(bounds, size, zoom, target, n, ramp_frames=6):
    """Return a source crop with the destination aspect ratio and eased zoom."""
    x, y, r, b = bounds
    width, height = r - x, b - y
    ratio = size[0] / size[1]
    w, h = min(width, height * ratio), min(height, width / ratio)
    cx, cy = (x + r) / 2, (y + b) / 2
    if zoom:
        action, start, stop = zoom
        ramp = min(ramp_frames, (stop - start + 1) // 2)
        u = min(n - start + 1, stop - n, ramp) / ramp
        u = u * u * (3 - 2 * u)
        scale = 1 + (action.scale - 1) * u
        w, h = w / scale, h / scale
        cx += (target.x + target.width / 2 - cx) * u
        cy += (target.y + target.height / 2 - cy) * u
    left = min(max(x, cx - w / 2), r - w)
    top = min(max(y, cy - h / 2), b - h)
    return max(x, left), max(y, top), min(r, left + w), min(b, top + h)


def outline(image, box, crop, color=GOLD):
    x, y, r, b = crop
    left, top, right, bottom = box
    if left >= r or right <= x or top >= b or bottom <= y:
        return
    sx, sy = image.width / (r - x), image.height / (b - y)
    corners = (
        round((max(left, x) - x) * sx),
        round((max(top, y) - y) * sy),
        min(image.width - 1, round((min(right, r) - x) * sx)),
        min(image.height - 1, round((min(bottom, b) - y) * sy)),
    )
    if corners[0] >= corners[2] or corners[1] >= corners[3]:
        return
    draw = ImageDraw.Draw(image)
    stroke = max(2, image.width // 200)
    draw.rectangle(corners, outline="#171627", width=stroke + 2)
    draw.rectangle(corners, outline=color, width=stroke)


def backdrop(size):
    # Generate the soft light once, independent of the source and any private data.
    y, x = np.mgrid[0:256, 0:144] / np.array([256, 144])[:, None, None]
    a = np.exp(-((x - 0.1) ** 2 + (y - 0.19) ** 2 * 3) * 4)
    b = np.exp(-((x - 0.94) ** 2 + (y - 0.7) ** 2 * 3) * 4)
    rgb = np.dstack((12 + 34 * a + 7 * b, 15 + 23 * a + 33 * b, 31 + 57 * a + 42 * b))
    return Image.fromarray(rgb.astype("uint8")).resize(size, Image.Resampling.BICUBIC)


class Compositor:
    def __init__(self, plan, events, subtitles, font, levels):
        self.style = style_for(plan)
        self.size = w, h = plan.output.width, plan.output.height
        self.bounds = (0, 0, plan.source.width, plan.source.height)
        self.regions = {r.id: r for r in plan.regions}
        self.subtitles = subtitles
        self.levels = levels
        self.title = lru_cache(maxsize=6)(lambda text: label(text, w, round(h * 0.116), font))
        self.events = [e for e in events if e[0].type in {"blur", "zoom", "highlight", "title"}]
        self.panel = plan.layout.type == "screen_with_facecam"
        self.screen_size = self.size
        if not self.panel:
            return
        screen = self.regions[plan.layout.screen]
        self.bounds = rect(screen)
        x1, y1, x2, y2 = self.bounds
        for action, _, _ in self.events:
            if action.type in {"zoom", "highlight"}:
                left, top, right, bottom = rect(self.regions[action.target])
                if left >= x2 or top >= y2 or right <= x1 or bottom <= y1:
                    raise ValueError(f"{action.id} targets a region outside the screen")
        scale = min(w * 0.96 / screen.width, h * 0.33 / screen.height)
        self.screen_size = sw, sh = (
            max(1, round(screen.width * scale)),
            max(1, round(screen.height * scale)),
        )
        self.origin = x, y = (w - sw) // 2, round(h * 0.317) - sh // 2
        self.base = backdrop(self.size)
        draw = ImageDraw.Draw(self.base)
        draw.rectangle((x - 2, y - 2, x + sw + 1, y + sh + 1), fill="#697797")
        camera = self.regions[plan.layout.facecam]
        self.camera = rect(camera)
        self.circle = plan.layout.shape == "circle"
        diameter = round(w * 0.416)
        self.cam_size = diameter, diameter
        if not self.circle:
            factor = min(w * 0.6 / camera.width, diameter / camera.height)
            self.cam_size = (
                max(1, round(camera.width * factor)),
                max(1, round(camera.height * factor)),
            )
        cw, ch = self.cam_size
        self.cy = round(h * 0.616)
        edge = round(0.06 * w)
        left = {"left": edge, "center": (w - cw) // 2, "right": w - cw - edge}[
            self.style.camera_position
        ]
        top = self.cy - ch // 2
        self.cam_at = left, top
        self.mask = None
        if self.circle:
            mask = Image.new("L", (cw * 3, ch * 3))
            ImageDraw.Draw(mask).ellipse((0, 0, mask.width - 1, mask.height - 1), fill=255)
            self.mask = mask.resize(self.cam_size, Image.Resampling.LANCZOS)
        rim = draw.ellipse if self.circle else draw.rectangle
        for pad, color in [(round(w * 0.012), self.style.color), (round(w * 0.007), "#101226")]:
            rim((left - pad, top - pad, left + cw + pad - 1, top + ch + pad - 1), fill=color)

    def panel_frame(self, src, screen, n):
        frame = self.base.copy()
        frame.paste(screen, self.origin)
        face = src.resize(
            self.cam_size,
            Image.Resampling.BICUBIC,
            box=viewport(self.camera, self.cam_size, None, None, n),
        )
        frame.paste(face, self.cam_at, self.mask)
        draw = ImageDraw.Draw(frame)
        w, h = self.size
        # Side layouts put the meter in the free space opposite the camera.
        position = self.style.camera_position
        gap = self.cam_size[0] // 2 + round(w * 0.046)
        for k in range(13):
            amp = self.levels[max(n - k, 0)]
            dx = gap + round(k * (w * 0.44 - gap) / 12)
            dy = round(w * (0.003 + 0.042 * amp**2 * (1 - k / 16)))
            centers = (w // 2 - dx, w // 2 + dx)
            if position != "center":
                left = self.cam_at[0]
                start, stop = (
                    (left + self.cam_size[0] + w * 0.05, w * 0.94)
                    if position == "left"
                    else (w * 0.06, left - w * 0.05)
                )
                centers = (round(start + (stop - start) * k / 12),)
            for center in centers:
                draw.line(
                    (center, self.cy - dy, center, self.cy + dy),
                    fill=("#ffda44", "#deb965", "#b49783", "#9089af", "#7786a2")[k // 3]
                    if self.style.accent == "gold"
                    else self.style.color,
                    width=max(2, w // 192),
                )
        y = round(h * 0.88)
        draw.line((w // 8, y, w * 7 // 8, y), fill="#455371", width=w // 190)
        draw.line(
            (w * 7 // 8 - round(0.75 * w * (n + 1) / len(self.levels)), y, w * 7 // 8, y),
            fill=self.style.color,
            width=w // 190,
        )
        return frame

    def screen_crop(self, zoom, n):
        target = self.regions[zoom[0].target] if zoom else None
        return viewport(self.bounds, self.screen_size, zoom, target, n, self.style.zoom_ramp_frames)

    def paint(self, src, n):
        active = [e for e in self.events if e[1] <= n < e[2]]
        zoom = title = None
        for action, start, stop in active:
            if action.type == "blur":
                box = rect(self.regions[action.target])
                src.paste(src.crop(box).filter(ImageFilter.GaussianBlur(action.radius_px)), box)
            elif action.type == "zoom":
                zoom = (action, start, stop)
            elif action.type == "title":
                title = action.text
        crop = self.screen_crop(zoom, n)
        screen = src.resize(self.screen_size, Image.Resampling.BICUBIC, box=crop)
        for action, _, _ in active:
            if action.type == "highlight":
                outline(screen, rect(self.regions[action.target]), crop, self.style.color)
        frame = self.panel_frame(src, screen, n) if self.panel else screen
        if title:
            layer = self.title(title)
            frame.paste(
                layer,
                ((frame.width - layer.width) // 2, round(frame.height * 0.085) - layer.height // 2),
                layer,
            )
        if self.subtitles:
            self.subtitles.paint(frame, n, round(frame.height * (0.796 if self.panel else 0.72)))
        return frame
