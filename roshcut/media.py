"""FFmpeg decodes to a fixed frame clock. Only the current RGB frame is retained."""

import json
import subprocess as sp
from contextlib import contextmanager

import numpy as np
from PIL import Image

from .timeline import FPS, RATE, SPF

FF = ["ffmpeg", "-nostdin", "-v", "error", "-n"]
PCM = ["-f", "s16le", "-ar", str(RATE), "-ac", "1"]
# Keep nested playlist references on local file protocols, including during probing.
LOCAL_INPUT = ["-protocol_whitelist", "file"]
ALIGN = ["-copyts", "-start_at_zero", *LOCAL_INPUT]


def inspect(path):
    probe = sp.check_output(
        ["ffprobe", "-v", "error", *LOCAL_INPUT, "-show_streams", "-of", "json", str(path)]
    )
    return json.loads(probe)["streams"]


def extract(source, work, recognize):
    streams = inspect(source)
    video = next(
        (s for s in streams if s["codec_type"] == "video" and not s["disposition"]["attached_pic"]),
        None,
    )
    if not video:
        raise ValueError("A video track is required")
    if not any(s["codec_type"] == "audio" for s in streams):
        raise ValueError("A speech audio track is required")
    raw = work / "original.pcm"
    sp.run(
        [
            *FF,
            *ALIGN,
            "-i",
            str(source),
            "-map",
            "0:a:0",
            "-af",
            "aresample=48000:async=1:first_pts=0",
            *PCM,
            str(raw),
        ],
        check=True,
    )
    if not raw.stat().st_size:
        raise ValueError("Audio track is empty")
    if (
        video.get("duration")
        and abs(float(video["duration"]) - raw.stat().st_size / (2 * RATE)) > 0.25
    ):
        raise ValueError("Audio and video durations differ by more than 250 ms")
    if recognize:
        sp.run(
            [*FF, *PCM, "-i", str(raw), "-ar", "16000", "-f", "s16le", str(work / "asr.pcm")],
            check=True,
        )
    return np.memmap(raw, dtype="<i2", mode="r")


def render(source, dest, sound, spans, captions, width, zoom, clean, preset):
    height = width * 16 // 9
    vf = (
        f"fps=fps={FPS}:start_time=0,scale={width}:{height}:"
        f"force_original_aspect_ratio=increase,crop={width}:{height},setsar=1"
    )
    decoder = [
        *FF,
        *ALIGN,
        "-i",
        str(source),
        "-map",
        "0:V:0",
        "-vf",
        vf,
        "-frames:v",
        str(spans[-1].stop),
        "-pix_fmt",
        "rgb24",
        "-f",
        "rawvideo",
        "pipe:1",
    ]
    size = width * height * 3
    dx, dy = (1 - 1 / zoom) * width / 2, (1 - 1 / zoom) * height / 2
    box = (dx, dy, width - dx, height - dy)
    idx = 0
    data = None
    count = sum(s.length for s in spans)
    with (
        sp.Popen(decoder, stdout=sp.PIPE) as reader,
        encode(dest, sound, width, height, count, preset, clean) as writer,
    ):
        try:
            for n in range(spans[-1].stop):
                raw = reader.stdout.read(size)
                if len(raw) == size:
                    data = raw
                elif raw or data is None or spans[-1].stop - n > FPS // 4:
                    raise ValueError(
                        "Unexpected video end. Check that audio and video durations match"
                    )
                if n >= spans[idx].stop:
                    idx += 1
                span = spans[idx]
                if n < span.first:
                    continue
                frame = Image.frombytes("RGB", (width, height), data)
                if zoom > 1 and idx % 2:
                    frame = frame.resize(frame.size, Image.Resampling.BICUBIC, box=box)
                if captions:
                    captions.paint(frame, (span.offset + n - span.first) / FPS)
                writer.write(frame.tobytes())
        finally:
            reader.stdout.close()
    if reader.returncode:
        raise RuntimeError("FFmpeg decode failed")


def speech_filter(count):
    return (
        "highpass=f=80,afftdn=nr=9:nf=-55:tn=1,"
        "acompressor=threshold=-24dB:ratio=2.5:attack=8:release=120,"
        "loudnorm=I=-14:TP=-1.5:LRA=11,"
        f"aresample={RATE},apad,atrim=end_sample={count * SPF},asetpts=N/SR/TB"
    )


@contextmanager
def encode(dest, sound, width, height, count, preset, clean=False):
    """Stream RGB24 frames to the same H.264 and AAC muxer for both editing paths."""
    encoder = [
        *FF,
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{width}x{height}",
        "-r",
        str(FPS),
        "-i",
        "pipe:0",
        *PCM,
        "-i",
        str(sound),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-c:v",
        "libx264",
        "-preset",
        preset,
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "160k",
        "-ar",
        str(RATE),
    ]
    if clean:
        encoder += ["-af", speech_filter(count)]
    encoder += ["-movie_timescale", str(RATE), "-movflags", "+faststart", str(dest)]
    with sp.Popen(encoder, stdin=sp.PIPE) as writer:
        try:
            yield writer.stdin
        finally:
            writer.stdin.close()
    if writer.returncode:
        raise RuntimeError("FFmpeg encode failed")
    video, audio = inspect(dest)
    if (
        (video["width"], video["height"]) != (width, height)
        or video["codec_name"] != "h264"
        or video["avg_frame_rate"] != f"{FPS}/1"
        or int(video["nb_frames"]) != count
        or audio["codec_name"] != "aac"
        or int(audio["sample_rate"]) != RATE
        or abs(float(audio["duration"]) - count / FPS) > 1 / FPS
    ):
        raise RuntimeError("Encoded media does not match the output schedule")
