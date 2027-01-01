"""Execute one validated Edit Plan against an explicitly supplied local source."""

import argparse
import hashlib
import json
import subprocess as sp
import sys
import tempfile
from pathlib import Path

from PIL import Image
from pydantic import ValidationError

from .. import media
from ..captions import load_words
from ..geometry import geometry
from ..timeline import FPS, SPF, Span
from .composite import Compositor
from .io import load_plan
from .mix import prepare
from .schedule import inspect_plan
from .schema import style_for
from .subtitles import Subtitles


def _digest(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _video_input(source, maximum):
    return [
        *media.FF,
        "-xerror",
        *media.ALIGN,
        "-i",
        str(source),
        "-map",
        "0:V:0",
        "-vf",
        f"fps=fps={FPS}:start_time=0",
        "-frames:v",
        str(maximum + 1),
    ]


def _check_silent_duration(source, expected):
    # A video-only file has no PCM clock. Verify before allocating a silent track
    # from an untrusted plan length. Decode at most one frame past the claim.
    progress = sp.check_output(
        [*_video_input(source, expected), "-progress", "pipe:1", "-f", "null", "-"], text=True
    )
    counts = [
        int(line.split("=")[1]) for line in progress.splitlines() if line.startswith("frame=")
    ]
    if not counts or counts[-1] != expected:
        raise ValueError("Video frame count does not match the plan")


def _decode(source, plan, spans, compositor, writer, allow_extra):
    total = plan.source.frames
    size = plan.source.width, plan.source.height
    length = size[0] * size[1] * 3
    maximum = total + (FPS // 4 if allow_extra else 0)
    cmd = [
        *_video_input(source, maximum),
        "-pix_fmt",
        "rgb24",
        "-f",
        "rawvideo",
        "pipe:1",
    ]
    idx = decoded = written = 0
    with sp.Popen(cmd, stdout=sp.PIPE) as reader:
        try:
            while raw := reader.stdout.read(length):
                if len(raw) != length:
                    raise ValueError("Incomplete RGB frame")
                n = decoded
                decoded += 1
                if decoded > maximum:
                    raise ValueError("Video longer than the normalized source clock")
                if idx == len(spans) or n < spans[idx].first:
                    continue
                span = spans[idx]
                out = span.offset + n - span.first
                if out != written:
                    raise RuntimeError("Discontinuous output clock")
                frame = compositor.paint(Image.frombytes("RGB", size, raw), out)
                writer.write(frame.tobytes())
                written += 1
                if n + 1 == span.stop:
                    idx += 1
        finally:
            reader.stdout.close()
    if reader.returncode or decoded < total:
        raise ValueError("Video ended before the planned source duration")
    return decoded


def execute(
    source,
    plan_path,
    dest,
    *,
    words=None,
    font=None,
    source_id=None,
    source_sha256=None,
    preset="veryfast",
):
    """Build outputs privately. Publish the directory only after checking the MP4."""
    if dest.exists() or dest.is_symlink():
        raise ValueError("Output already exists. Choose a new directory")
    source = source.resolve(strict=True)
    if not source.is_file():
        raise ValueError("Expected a regular local video file")
    plan = load_plan(plan_path)
    style = style_for(plan)
    font = style.font_file(font)
    if source_id is not None and source_id != plan.source.id:
        raise ValueError("Source ID does not match the plan")
    streams = media.inspect(source)
    video = next(
        (v for v in streams if v["codec_type"] == "video" and not v["disposition"]["attached_pic"]),
        None,
    )
    if not video:
        raise ValueError("A video track is required")
    geo = geometry(video)
    if (geo.width, geo.height) != (plan.source.width, plan.source.height):
        raise ValueError("Oriented video dimensions do not match the plan")
    has_audio = any(s["codec_type"] == "audio" for s in streams)
    fingerprint = _digest(source)
    if source_sha256 is not None and source_sha256.lower() != fingerprint:
        raise ValueError("Source SHA-256 does not match")
    schedule = inspect_plan(plan)
    spans = [Span(**span) for span in schedule["spans"]]
    count = schedule["output_frames"]
    by_id = {a.id: a for a in plan.actions}
    events = [(by_id[e["id"]], e["start_frame"], e["end_frame"]) for e in schedule["events"]]
    subtitles = None
    if plan.output.captions != "off":
        if words is None and not any(a.type == "caption" for a, _, _ in events):
            raise ValueError("Supply original --words for captions or set output.captions to off")
        transcript = load_words(words) if words else []
        if transcript and transcript[-1].end > plan.source.frames / FPS + 0.1:
            raise ValueError("Words extend beyond source duration")
        subtitles = Subtitles(transcript, spans, events, plan.output, font, style.color)
    elif words:
        raise ValueError("The plan disables captions. Omit --words")
    if not has_audio:
        _check_silent_duration(source, plan.source.frames)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".roshcut-") as tmp:
        work = Path(tmp)
        stage = work / "result"
        stage.mkdir(mode=0o700)
        pcm = media.extract(source, work, False) if has_audio else None
        try:
            if pcm is not None and round(len(pcm) / SPF) != plan.source.frames:
                raise ValueError("Audio frame count does not match the plan")
            sound, levels = prepare(work, pcm, spans, count, events, plan.output.clean_audio)
        finally:
            del pcm
        compositor = Compositor(plan, events, subtitles, font, levels)
        mp4 = stage / "video.mp4"
        with media.encode(mp4, sound, *compositor.size, count, preset) as writer:
            decoded = _decode(source, plan, spans, compositor, writer, has_audio)
        if _digest(source) != fingerprint:
            raise ValueError("Source changed during rendering")
        if subtitles:
            (stage / "captions.srt").write_text(subtitles.export(), encoding="utf-8")
        manifest = {
            "source_sha256": fingerprint,
            "source_id": plan.source.id,
            "source_audio": has_audio,
            "decoded_frames": decoded,
            "plan_version": plan.version,
            "output": plan.output.model_dump(),
            "review_required": True,
            "schedule": schedule,
        }
        (stage / "render.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        (stage / "executed.plan.json").write_text(
            plan.model_dump_json(indent=2) + "\n", encoding="utf-8"
        )
        stage.rename(dest)
    return manifest


def main(argv):
    p = argparse.ArgumentParser(prog="roshcut render", description=__doc__, allow_abbrev=False)
    p.add_argument("input", type=Path)
    p.add_argument("--plan", required=True, type=Path, help="Edit Plan 1.0 or 1.1 JSON")
    p.add_argument("-o", "--output", type=Path, help="New private result directory")
    p.add_argument("--source-id", help="Expected logical ID")
    p.add_argument("--source-sha256", help="Expected SHA-256 of the original media file")
    p.add_argument("--words", type=Path, help="Original word timestamps for captions")
    p.add_argument("--font", type=Path, help="Font for titles and subtitles")
    p.add_argument("--preset", choices=["medium", "fast", "veryfast"], default="veryfast")
    args = p.parse_args(argv)
    dest = args.output or args.input.with_suffix(".render.roshcut")
    try:
        result = execute(
            args.input,
            args.plan,
            dest,
            words=args.words,
            font=args.font,
            source_id=args.source_id,
            source_sha256=args.source_sha256,
            preset=args.preset,
        )
    except ValidationError:
        print("Invalid plan. Run roshcut plan validate for details.", file=sys.stderr)
        return 1
    except (OSError, ValueError, TypeError, RuntimeError, sp.SubprocessError) as err:
        print(f"roshcut render: {err}", file=sys.stderr)
        return 1
    print(f"{result['schedule']['output_frames']} frames. Review required. {dest / 'video.mp4'}")
    return 0
