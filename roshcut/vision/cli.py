"""Analyze local media and save observations for human review."""

import argparse
import subprocess as sp
import sys
from pathlib import Path


def main(argv):
    p = argparse.ArgumentParser(prog="roshcut analyze", description=__doc__)
    p.add_argument("input", type=Path)
    p.add_argument("-o", "--output", type=Path, help="New private report directory")
    p.add_argument("--source-id", default="clip", help="Logical Edit Plan source ID")
    p.add_argument("--max-frames", type=int, default=32, help="Detailed frame budget, 2 to 128")
    p.add_argument("--ocr", choices=["auto", "off", "eng", "fas", "eng+fas"], default="auto")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--words", type=Path, help="Align an existing source words.json")
    group.add_argument("--model-dir", type=Path, help="Transcribe using an existing local model")
    p.add_argument(
        "--include-text", action="store_true", help="Save private transcript and unflagged OCR text"
    )
    p.add_argument("--save-frames", action="store_true", help="Save unredacted private PNGs")
    args = p.parse_args(argv)
    try:
        import cv2

        from .analyze import analyze
    except ImportError:
        print("Install local analysis with python -m pip install -e '.[vision]'", file=sys.stderr)
        return 1
    try:
        cv2.setNumThreads(1)
        output = args.output or args.input.with_suffix(".analysis.roshcut")
        report = analyze(
            args.input,
            output,
            source_id=args.source_id,
            budget=args.max_frames,
            ocr=args.ocr,
            words=args.words,
            model_dir=args.model_dir,
            include_text=args.include_text,
            save_frames=args.save_frames,
        )
    except (OSError, ValueError, TypeError, RuntimeError, sp.SubprocessError, cv2.error) as err:
        print(f"roshcut analyze: {err}", file=sys.stderr)
        return 1
    for message in report["warnings"]:
        print(f"Warning: {message}", file=sys.stderr)
    print(
        f"{len(report['samples'])} samples, {len(report['events'])} visual changes. Privacy review required."
    )
    print(output / "analysis.json")
    return 0
