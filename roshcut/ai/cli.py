"""Check a provider or propose region edits for a selected source interval."""

import argparse
import json
import os
import sys
from pathlib import Path

from PIL import Image
from pydantic import ValidationError

from .evidence import example, select
from .providers import Settings, propose


def _parser():
    parser = argparse.ArgumentParser(
        prog="roshcut provider", description=__doc__, allow_abbrev=False
    )
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser(
        "check", help="Run the synthetic desktop example", allow_abbrev=False
    )
    draft = commands.add_parser(
        "propose", help="Read one frame from analysis.json", allow_abbrev=False
    )
    draft.add_argument("report", type=Path)
    draft.add_argument("--frame", required=True, type=int, help="Sampled source frame")
    draft.add_argument("--start", type=int, help="First frame, defaults to the sample")
    draft.add_argument("--stop", required=True, type=int, help="Exclusive source end frame")
    draft.add_argument(
        "--image", type=Path, help="Optional reviewed and redacted RGB image of the sample"
    )
    for p in (check, draft):
        p.add_argument("--provider", choices=["mock", "local", "openai"], default="mock")
        p.add_argument("--model", help="Model ID or local server alias")
        p.add_argument("--port", type=int, help="Local llama-server port (default 8080)")
        p.add_argument("--allow-remote", action="store_true", help="Permit one OpenAI request")
        p.add_argument(
            "--allow-image-upload",
            action="store_true",
            help="Also allow the attached image to leave this machine",
        )
        p.add_argument(
            "--preview",
            action="store_true",
            help="Inspect selected evidence without calling a provider",
        )
        p.add_argument("-o", "--output", type=Path, help="Write the validated plan to a new file")
    return parser


def main(argv):
    args = _parser().parse_args(argv)
    try:
        if args.port is not None and args.provider != "local":
            raise ValueError("--port applies only to the local provider")
        if args.preview and args.output:
            raise ValueError("Preview does not write a plan")
        if args.output and (
            args.output.exists() or args.output.is_symlink() or not args.output.parent.is_dir()
        ):
            raise ValueError("Choose a new file in an existing directory")
        if args.command == "check":
            evidence = example()
        else:
            evidence = select(
                args.report, args.frame, args.stop, start=args.start, image=args.image
            )
        if args.preview:
            print(
                json.dumps(
                    {"evidence": evidence.summary(), "image_bytes": len(evidence.image or b"")},
                    indent=2,
                )
            )
            return 0
        settings = Settings(
            args.provider,
            args.model,
            8080 if args.port is None else args.port,
            args.allow_remote,
            args.allow_image_upload,
        )
        plan, metrics = propose(evidence, settings)
        if args.command == "check":
            metrics["expected_blur"] = bool(plan.actions)
        print(json.dumps(metrics), file=sys.stderr)
        if args.output:
            with os.fdopen(
                os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                "w",
                encoding="utf-8",
            ) as f:
                f.write(plan.model_dump_json(indent=2) + "\n")
        else:
            print(plan.model_dump_json(indent=2))
    except (
        ValidationError,
        KeyError,
        AttributeError,
        TypeError,
        SyntaxError,
        Image.DecompressionBombError,
    ):
        print("roshcut provider: Invalid evidence or image", file=sys.stderr)
        return 1
    except (OSError, ValueError, RuntimeError) as err:
        print(f"roshcut provider: {err}", file=sys.stderr)
        return 1
    return 0
