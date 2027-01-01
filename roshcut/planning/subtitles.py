"""Shared phrase boundaries for burned captions and SRT, including overrides."""

from bisect import bisect_right
from functools import lru_cache
from math import ceil

from PIL import Image, ImageDraw

from ..captions import Captions, font_for, srt
from ..timeline import FPS, Word, remap


class TextOverflow(ValueError):
    """The layer would exceed the available title or caption space."""


def label(text, width, height, font_path):
    """Wrap at word boundaries, fit the safe area and reject unreadable overflow."""
    for size in range(round(width * 0.07), round(width * 0.028), -2):
        font = font_for(font_path, size)
        stroke = max(1, size // 16)
        lines = []
        for paragraph in text.splitlines():
            line = ""
            for word in paragraph.split():
                trial = f"{line} {word}".strip()
                if line and font.getlength(trial) > width * 0.84:
                    lines.append(line)
                    line = word
                else:
                    line = trial
            if line:
                lines.append(line)
        value = "\n".join(lines)
        options = {"font": font, "align": "center", "stroke_width": stroke, "spacing": stroke * 2}
        draw = ImageDraw.Draw(Image.new("L", (1, 1)))
        x, y, r, b = draw.multiline_textbbox((0, 0), value, **options)
        if r - x > 0.88 * width or b - y > height:
            continue
        layer = Image.new("RGBA", (ceil(r - x) + 4, ceil(b - y) + 4))
        ImageDraw.Draw(layer).multiline_text(
            (2 - x, 2 - y), value, fill="white", stroke_fill="#101326", **options
        )
        return layer
    raise TextOverflow("Display text will not fit safely. Shorten it or split the action.")


class Subtitles:
    def __init__(self, words, spans, events, output, font_path, accent="#ffda44"):
        self.width = output.width
        self.font = font_path
        self.mode = output.captions
        self.phrase = lru_cache(maxsize=12)(
            lambda text: label(text, self.width, round(output.height * 0.12), font_path)
        )
        self.groups = []
        self.entries = []
        # Split regular word groups at every edit so an overridden word cannot
        # reappear alongside its neighbors in the same karaoke phrase.
        mapped = remap(words, spans)
        cursor = 0

        def regular(start, stop):
            nonlocal cursor
            part = []
            while cursor < len(mapped) and mapped[cursor].start < stop:
                word = mapped[cursor]
                if word.end > start:
                    part.append(Word(word.text, max(start, word.start), min(stop, word.end)))
                if word.end > stop:
                    break
                cursor += 1
            if part:
                track = Captions(part, self.width, font_path, accent)
                for i, group in enumerate(track.groups):
                    self.groups.append(group)
                    self.entries.append((track, i))

        left = 0
        for action, start, stop in events:
            if action.type != "caption":
                continue
            regular(left, start / FPS)
            text = " ".join(action.text.split())
            self.groups.append([Word(text, start / FPS, stop / FPS)])
            self.entries.append((None, 0))
            left = stop / FPS
        regular(left, (spans[-1].offset + spans[-1].length) / FPS)
        self.starts = [g[0].start for g in self.groups]

    def export(self):
        return srt(self.groups)

    def paint(self, frame, n, y):
        t = n / FPS
        i = bisect_right(self.starts, t) - 1
        if i < 0 or t >= self.groups[i][-1].end:
            return
        group = self.groups[i]
        track, index = self.entries[i]
        if track is None or self.mode == "plain":
            layer = self.phrase(" ".join(w.text for w in group))
        else:
            active = next((k for k, w in enumerate(group) if w.start <= t < w.end), -1)
            layer = track.layer(index, active)
        frame.paste(layer, ((self.width - layer.width) // 2, y - layer.height // 2), layer)
