"""Persian words on the source clock and karaoke captions on the output clock."""

import itertools
import json
from bisect import bisect_right
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFont, features

from .timeline import Word


def load_words(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, list):
        raise TypeError(f"Expected a JSON array of words in {path}")
    try:
        words = [Word(item["text"], float(item["start"]), float(item["end"])) for item in data]
    except (KeyError, TypeError) as exc:
        raise ValueError("Each word needs text, start and end") from exc
    if any(a.end > b.start for a, b in itertools.pairwise(words)):
        raise ValueError("Words must be chronological and non-overlapping")
    return words


def transcribe(audio16k, model_name):
    from faster_whisper import WhisperModel

    model = WhisperModel(model_name, device="cpu", compute_type="int8", cpu_threads=4)
    segments, _ = model.transcribe(
        np.fromfile(audio16k, dtype="<i2").astype(np.float32) / 32768,
        language="fa",
        word_timestamps=True,
        beam_size=3,
        condition_on_previous_text=False,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 500},
    )
    words = []
    for seg in segments:
        for w in seg.words or []:
            start = max(w.start, words[-1].end if words else 0)
            if w.word.strip() and w.end > start:
                words.append(Word(w.word.strip(), start, w.end))
    return words


def font_for(path, size):
    if not features.check("raqm"):
        raise ValueError("Install Pillow with libraqm support for Persian captions")
    fonts = (
        [path]
        if path
        else [
            "Vazirmatn-Bold.ttf",
            "NotoSansArabic-Bold.ttf",
            "DejaVuSans-Bold.ttf",
            "tahomabd.ttf",
            "Arial Bold.ttf",
        ]
    )
    for font in fonts:
        try:
            return ImageFont.truetype(str(font), size, layout_engine=ImageFont.Layout.RAQM)
        except OSError:
            pass
    raise ValueError("Supply a Persian font with --font /path/to/font.ttf")


def stamp(seconds):
    s, ms = divmod(round(seconds * 1000), 1000)
    minutes, s = divmod(s, 60)
    hours, m = divmod(minutes, 60)
    return f"{hours:02}:{m:02}:{s:02},{ms:03}"


def srt(groups):
    return "".join(
        f"{i}\n{stamp(g[0].start)} --> {stamp(g[-1].end)}\n" + " ".join(w.text for w in g) + "\n\n"
        for i, g in enumerate(groups, 1)
    )


class Captions:
    def __init__(self, words, width, font_path, accent="#FFDA44"):
        self.accent = accent
        self.groups = []
        self.maxwidth = int(0.85 * width)
        self.size = round(width * 0.059)
        self.font = font_for(font_path, self.size)
        length = 0
        for word in words:
            n = self.advance(word)
            if not self.groups or (
                len(self.groups[-1]) >= 4
                or length + n > self.maxwidth
                or word.start - self.groups[-1][-1].end > 0.42
                or self.groups[-1][-1].text.endswith(("؟", ".", "!", "،"))
            ):
                self.groups.append([])
                length = 0
            self.groups[-1].append(word)
            length += n
        self.starts = [g[0].start for g in self.groups]
        self.layer = lru_cache(maxsize=12)(self._layer)

    def advance(self, w):
        return round(self.font.getlength(w.text, direction="rtl", language="fa")) + self.size

    def _layer(self, index, active):
        group = self.groups[index]
        s = self.size
        x = sum(map(self.advance, group))
        layer = Image.new("RGBA", (x, 3 * s))
        d = ImageDraw.Draw(layer)
        y = layer.height // 2
        for i, w in enumerate(group):
            length = self.advance(w)
            if i == active:
                d.rounded_rectangle(
                    (x - length, y - s, x - 1, y + s), radius=s // 2, fill=self.accent
                )
            d.text(
                (x - length // 2, y),
                w.text,
                font=self.font,
                anchor="mm",
                direction="rtl",
                language="fa",
                fill="#15171F" if i == active else "white",
                stroke_width=0 if i == active else max(1, s // 15),
                stroke_fill="#12131C",
            )
            x -= length
        if layer.width > self.maxwidth:
            layer.thumbnail((self.maxwidth, layer.height), Image.Resampling.LANCZOS)
        return layer

    def paint(self, frame, t):
        idx = bisect_right(self.starts, t) - 1
        if idx < 0 or t >= self.groups[idx][-1].end:
            return
        group = self.groups[idx]
        active = next((i for i, w in enumerate(group) if w.start <= t < w.end), -1)
        layer = self.layer(idx, active)
        u = min(1.0, (t - group[0].start) / 0.16)
        if u < 1:
            scale = 1 - 0.16 * (1 - u) ** 3
            layer = layer.resize(
                (round(layer.width * scale), max(1, round(layer.height * scale))),
                Image.Resampling.LANCZOS,
            )
        frame.paste(
            layer,
            ((frame.width - layer.width) // 2, round(frame.height * 0.7) - layer.height // 2),
            layer,
        )
