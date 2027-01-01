import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from dataclasses import asdict
from pathlib import Path

from . import media
from .captions import Captions, load_words, srt, transcribe
from .timeline import FPS, RATE, cut_pcm, plan, remap


def parse(argv):
    p = argparse.ArgumentParser(
        description="Edit a short Persian talking-head clip locally.",
        epilog="See also roshcut plan, analyze, provider, director, profile, render and review. Use --help for each command.",
    )
    p.add_argument("input", type=Path)
    p.add_argument(
        "-o", "--output", type=Path, help="New output directory (default: INPUT.roshcut)"
    )
    mode = p.add_mutually_exclusive_group()
    mode.add_argument(
        "--words", type=Path, help="Use original timestamps from a corrected JSON file"
    )
    mode.add_argument("--no-captions", action="store_true", help="Skip transcription and captions")
    p.add_argument("--model", default="small", help="Faster-Whisper model name or local directory")
    p.add_argument("--font", type=Path, help="Persian TTF font")
    p.add_argument("--width", type=int, choices=[540, 720, 1080], default=1080)
    p.add_argument("--preset", choices=["medium", "fast", "veryfast"], default="veryfast")
    p.add_argument("--threshold", type=float, default=-45, help="Quiet level in dBFS")
    p.add_argument("--silence", type=float, default=0.35, help="Minimum quiet interval in seconds")
    p.add_argument("--no-cuts", action="store_true")
    p.add_argument("--no-clean", action="store_true", help="Bypass audio enhancement")
    p.add_argument("--zoom", type=float, default=1.1, help="Alternate zoom factor (1 disables)")
    args = p.parse_args(argv)
    if not (-100 <= args.threshold <= 0 and 0.25 <= args.silence <= 60 and 1 <= args.zoom <= 2):
        p.error("Expected --threshold -100..0, --silence 0.25..60, --zoom 1..2")
    return args


def write_json(path, data):
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )


def edit(args):
    source = args.input.resolve(strict=True)
    dest = (args.output or source.with_suffix(".roshcut")).absolute()
    if dest.exists() or dest.is_symlink():
        raise ValueError(f"Output already exists. Choose a new directory with -o: {dest}")
    if not all(shutil.which(x) for x in ("ffmpeg", "ffprobe")):
        raise ValueError("Install ffmpeg and ffprobe on PATH")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".roshcut-") as tmp:
        work = Path(tmp)
        stage = work / "result"
        stage.mkdir()
        recognize = not args.no_captions and not args.words
        print("Extracting audio...", flush=True)
        pcm = media.extract(source, work, recognize)
        try:
            words = []
            if recognize:
                print(f"Transcribing Persian ({args.model}, CPU)...", flush=True)
                words = transcribe(work / "asr.pcm", args.model)
            elif args.words:
                words = load_words(args.words)
                if words and words[-1].end > len(pcm) / RATE + 0.1:
                    raise ValueError("Word timestamps exceed the original audio duration")
            spans = plan(pcm, words, args.threshold, None if args.no_cuts else args.silence)
            cut_pcm(pcm, spans, work / "edited.pcm")
        finally:
            del pcm
        captions = None
        if not args.no_captions:
            write_json(stage / "words.json", [asdict(w) for w in words])
            mapped = remap(words, spans)
            if mapped:
                captions = Captions(mapped, args.width, args.font)
            else:
                print("Warning: no speech recognized", file=sys.stderr)
            (stage / "captions.srt").write_text(
                srt(captions.groups if captions else []), encoding="utf-8"
            )
        duration = sum(s.length for s in spans) / FPS
        write_json(
            stage / "timeline.json",
            {"fps": FPS, "duration": duration, "spans": [asdict(s) for s in spans]},
        )
        print(f"Rendering {duration:.2f} s with {len(spans) - 1} cuts...", flush=True)
        media.render(
            source,
            stage / "video.mp4",
            work / "edited.pcm",
            spans,
            captions,
            args.width,
            args.zoom,
            not args.no_clean,
            args.preset,
        )
        stage.rename(dest)
    print(dest / "video.mp4")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "profile":
        from .ai.profile_cli import main as profile_main

        return profile_main(argv[1:])
    if argv and argv[0] == "review":
        from .ai.review_cli import main as review_main

        return review_main(argv[1:])
    if argv and argv[0] == "render":
        from .planning.executor import main as render_main

        return render_main(argv[1:])
    if argv and argv[0] == "director":
        from .ai.director_cli import main as director_main

        return director_main(argv[1:])
    if argv and argv[0] == "provider":
        from .ai.cli import main as provider_main

        return provider_main(argv[1:])
    if argv and argv[0] == "analyze":
        from .vision.cli import main as analyze_main

        return analyze_main(argv[1:])
    if argv and argv[0] == "plan":
        from .planning.cli import main as plan_main

        return plan_main(argv[1:])
    try:
        edit(parse(argv))
    except (OSError, ValueError, TypeError, RuntimeError, subprocess.CalledProcessError) as err:
        print(f"roshcut: {err}", file=sys.stderr)
        return 1
    return 0
