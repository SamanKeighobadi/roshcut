"""Plan audio on the edited sample clock, with mutes applied last."""

import subprocess as sp

import numpy as np

from .. import media
from ..timeline import RATE, SPF, cut_pcm


def cue(name, samples):
    """Short, deterministic nonmusical transients. No external files or downloads."""
    duration = {"click": 0.04, "pop": 0.105, "whoosh": 0.32, "thump": 0.18}[name]
    n = min(samples, round(duration * RATE))
    t = np.arange(n) / RATE
    rng = np.random.default_rng(42)
    if name == "click":
        x = rng.standard_normal(n) * np.exp(-220 * t)
    elif name == "whoosh":
        x = (
            np.convolve(rng.standard_normal(n), np.hanning(24), mode="same")
            * np.sin(np.pi * t / duration) ** 2
        )
    else:
        freq = 650 if name == "pop" else 140
        x = np.sin(2 * np.pi * freq * (1 - np.exp(-19 * t)) / 19) * np.exp(-5 * t / duration)
    x *= np.minimum(1, (n - 1 - np.arange(n)) / (RATE * 0.004))
    return x / max(np.max(np.abs(x)), 1e-8)


def prepare(work, pcm, spans, count, events, clean):
    """Return a path to mono PCM and one meter value per output frame."""
    path = work / "edited.pcm"
    if pcm is None:
        with path.open("wb") as stream:
            stream.truncate(count * SPF * 2)
    else:
        cut_pcm(pcm, spans, path)
    mutes = [
        slice(start * SPF, end * SPF) for action, start, end in events if action.type == "mute"
    ]
    audio = np.memmap(path, mode="r+", dtype="<i2")
    for section in mutes:
        audio[section] = 0
    audio.flush()
    del audio
    if clean and pcm is not None:
        dest = work / "clean.pcm"
        sp.run(
            [
                *media.FF,
                *media.PCM,
                "-i",
                str(path),
                "-af",
                media.speech_filter(count),
                *media.PCM,
                str(dest),
            ],
            check=True,
        )
        path = dest
    if path.stat().st_size != count * SPF * 2:
        raise ValueError("Unexpected audio sample count")
    audio = np.memmap(path, mode="r+", dtype="<i2")
    for action, start, end in events:
        if action.type == "sfx":
            sound = cue(action.effect, (end - start) * SPF) * 32767 * 10 ** (action.gain_db / 20)
            part = audio[start * SPF : start * SPF + len(sound)]
            part[:] = np.clip(part + sound, -32768, 32767)
    for section in mutes:
        audio[section] = 0
    levels = np.empty(count)
    for i in range(0, count, 1024):
        block = audio[i * SPF : (i + 1024) * SPF].astype("f").reshape(-1, SPF)
        levels[i : i + 1024] = np.sqrt(np.mean(block**2, axis=1)) / 32768
    audio.flush()
    return path, np.clip((20 * np.log10(1e-6 + levels) + 52) / 44, 0, 1)
