"""Align reviewed words and quiet intervals with the shared source clock."""

import math
from pathlib import Path

import numpy as np

from .. import media
from ..captions import load_words, transcribe
from ..timeline import FPS, HOP, RATE, SPF


def gaps(pcm):
    """Report continuous quiet runs, including gaps obscured by speech timestamps."""
    blocks = pcm[: len(pcm) // HOP * HOP].reshape(-1, HOP)
    quiet = np.empty(len(blocks), dtype=bool)
    zero = np.empty_like(quiet)
    for i in range(0, len(blocks), 1000):
        x = blocks[i : i + 1000].astype(np.float32)
        rms = np.sqrt(np.mean(x * x, axis=1))
        quiet[i : i + 1000] = rms < 32768 * 10 ** (-50 / 20)
        zero[i : i + 1000] = rms == 0
    intervals = []
    for kind, flags in (("quiet", quiet), ("digital_silence", zero)):
        edges = np.flatnonzero(np.diff(flags, prepend=False, append=False))
        for a, b in edges.reshape(-1, 2).tolist():
            if b - a >= 20:
                intervals.append(
                    {
                        "kind": kind,
                        "start_ms": a * 10,
                        "end_ms": b * 10,
                        "start_frame": a * FPS // 100,
                        "end_frame": math.ceil(b * FPS / 100),
                    }
                )
    return sorted(intervals, key=lambda g: g["start_ms"])


def analyze_audio(source, work, words_path, model_dir, include_text):
    if model_dir and not all(
        (Path(model_dir) / name).is_file() for name in ("model.bin", "tokenizer.json")
    ):
        raise ValueError("--model-dir requires local model.bin and tokenizer.json")
    pcm = media.extract(source, work, bool(model_dir))
    try:
        frames = round(len(pcm) / SPF)
        if not frames:
            raise ValueError("Audio too short")
        words = []
        mode = "none"
        if words_path:
            words = load_words(words_path)
            mode = "provided"
        elif model_dir:
            words = transcribe(work / "asr.pcm", str(model_dir.resolve()))
            mode = "local_model"
        if words and words[-1].end > len(pcm) / RATE + 0.1:
            raise ValueError("Word timestamps exceed the original audio duration")
        entries = []
        for i, w in enumerate(words):
            first = math.floor(round(w.start * FPS, 9))
            stop = min(frames, math.ceil(round(w.end * FPS, 9)))
            if first >= stop:
                raise ValueError("Word starts outside the normalized source")
            item = {
                "id": i,
                "start": w.start,
                "end": w.end,
                "start_frame": first,
                "end_frame": stop,
            }
            if include_text:
                item["text"] = w.text
            entries.append(item)
        intervals = gaps(pcm)
        for g in intervals:
            g["end_frame"] = min(frames, g["end_frame"])
        return {
            "frames": frames,
            "duration": len(pcm) / RATE,
            "gaps": intervals,
            "transcript": mode,
            "words": entries,
        }
    finally:
        del pcm
