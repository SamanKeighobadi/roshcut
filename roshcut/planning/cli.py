"""Offline inspection commands. These commands do not execute actions."""

import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from ..timeline import FPS
from .io import from_timeline, load_plan
from .schedule import inspect_plan
from .schema import EditPlan, Source, json_schema


def main(argv):
    parser = argparse.ArgumentParser(prog="roshcut plan", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    schema = commands.add_parser("schema", help="Print a versioned Edit Plan schema")
    schema.add_argument("--version", choices=["1.0", "1.1"], default="1.0")
    init = commands.add_parser("init", help="Write a starter plan to stdout")
    init.add_argument("--source-id", default="clip")
    init.add_argument("--width", type=int, required=True, help="Oriented input width in pixels")
    init.add_argument("--height", type=int, required=True, help="Oriented input height in pixels")
    init.add_argument("--frames", type=int, required=True, help="Original frame count at 30 fps")
    init.add_argument("--timeline", type=Path, help="Import cuts from a Phase 1 timeline.json")
    for cmd, help_text in (("validate", "Check a plan"), ("inspect", "Print the output schedule")):
        commands.add_parser(cmd, help=help_text).add_argument("path", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "schema":
            data = json_schema(args.version)
        elif args.command == "init":
            source = Source(
                id=args.source_id, width=args.width, height=args.height, frames=args.frames, fps=FPS
            )
            plan = (
                from_timeline(source, args.timeline)
                if args.timeline
                else EditPlan(version="1.0", source=source, actions=())
            )
            data = plan.model_dump(mode="json", exclude_none=True)
        else:
            plan = load_plan(args.path)
            if args.command == "validate":
                print(f"Valid Edit Plan {plan.version} ({len(plan.actions)} actions)")
                return 0
            data = inspect_plan(plan)
        print(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False))
    except ValidationError as exc:
        for error in exc.errors(include_input=False, include_url=False)[:8]:
            field = ".".join(map(str, error["loc"])) or "plan"
            print(f"{field}: {error['msg']!a}", file=sys.stderr)
        return 1
    except (ValueError, OSError) as exc:
        print(f"roshcut plan: {exc}", file=sys.stderr)
        return 1
    return 0
