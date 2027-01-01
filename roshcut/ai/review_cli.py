"""Review a plan locally and recheck at most one additive mask revision."""

import argparse
import subprocess as sp
import sys
from pathlib import Path


def main(argv):
    p = argparse.ArgumentParser(prog="roshcut review", description=__doc__, allow_abbrev=False)
    p.add_argument("input", type=Path)
    p.add_argument("--plan", required=True, type=Path)
    p.add_argument("--words", type=Path)
    p.add_argument("--font", type=Path)
    p.add_argument("--source-sha256")
    p.add_argument("--max-revisions", type=int, choices=[0, 1], default=1)
    p.add_argument("-o", "--output", type=Path)
    args = p.parse_args(argv)
    try:
        import cv2

        from .reviewer import review
    except ImportError:
        print("Install review support with python -m pip install -e '.[vision]'", file=sys.stderr)
        return 1
    dest = args.output or args.input.with_suffix(".review.roshcut")
    try:
        cv2.setNumThreads(1)
        report = review(
            args.input,
            args.plan,
            dest,
            words=args.words,
            font=args.font,
            source_sha256=args.source_sha256,
            max_revisions=args.max_revisions,
        )
    except (OSError, ValueError, TypeError, RuntimeError, sp.SubprocessError, cv2.error) as error:
        print(f"roshcut review: {error}", file=sys.stderr)
        return 1
    print(f"{report['status']} ({report['stop']}). See {dest / 'review.json'}")
    return 3 if report["status"] == "blocked" else 0
