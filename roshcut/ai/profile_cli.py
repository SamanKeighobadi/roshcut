"""Manage local editing profiles and explicitly record portable corrections."""

import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from ..planning import load_plan
from .memory import (
    TEMPLATES,
    Preferences,
    Profile,
    corrections,
    load_profile,
    personalize,
    resolve,
    write_private,
)


def settings_args(parser):
    parser.add_argument("--template", choices=list(TEMPLATES))
    parser.add_argument(
        "--set",
        action="append",
        default=[],
        metavar="FIELD=VALUE",
        help="Set a typed preference. Repeat for more fields.",
    )


def job_args(parser):
    parser.add_argument("--profile", type=Path, help="Explicit local *.profile.json")
    settings_args(parser)


def parse_settings(items):
    values = {}
    for item in items:
        key, sep, value = item.partition("=")
        if not sep or key not in Preferences.model_fields or key in values:
            raise ValueError("Expected distinct FIELD=VALUE entries from profile fields")
        try:
            if key == "zoom_scale":
                value = float(value)
            elif key == "zoom_ramp_frames":
                value = int(value)
            elif key == "clean_audio":
                value = {"true": True, "false": False}[value]
        except (ValueError, KeyError):
            raise ValueError(f"Invalid value for {key}") from None
        values[key] = value
    try:
        return Preferences.model_validate(values)
    except ValidationError:
        raise ValueError("Invalid setting. Run roshcut profile fields for allowed values") from None


def job_settings(args):
    if not (args.profile or args.template or args.set):
        return None
    profile = load_profile(args.profile) if args.profile else None
    return resolve(profile, args.template, parse_settings(args.set))


def update(profile, changes, template=None, unset=()):
    settings = profile.settings.model_dump(exclude_unset=True)
    for key in unset:
        if key in changes.model_fields_set:
            raise ValueError("Cannot set and unset the same field")
        settings.pop(key, None)
    settings.update(changes.model_dump(exclude_unset=True))
    return Profile(
        version="1.0",
        template=template or profile.template,
        settings=Preferences.model_validate(settings),
    )


def main(argv):
    p = argparse.ArgumentParser(prog="roshcut profile", description=__doc__, allow_abbrev=False)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("fields", help="Print setting types, limits and built-in templates")
    for command in ("create", "show", "update", "learn", "delete"):
        cmd = sub.add_parser(command, allow_abbrev=False)
        cmd.add_argument("path", type=Path, help="Local *.profile.json")
        if command in ("create", "update"):
            settings_args(cmd)
        if command == "update":
            cmd.add_argument(
                "--unset", action="append", choices=list(Preferences.model_fields), default=[]
            )
        if command == "delete":
            cmd.add_argument(
                "--yes", action="store_true", required=True, help="Remove this profile file"
            )
        if command == "learn":
            cmd.add_argument("--before", type=Path, required=True)
            cmd.add_argument("--after", type=Path, required=True)
            cmd.add_argument("--save", action="store_true", help="Persist the proposed settings")
    apply = sub.add_parser(
        "apply", help="Restyle an existing plan without changing its cuts", allow_abbrev=False
    )
    apply.add_argument("plan", type=Path)
    job_args(apply)
    apply.add_argument("-o", "--output", type=Path, required=True)
    args = p.parse_args(argv)
    try:
        if args.command == "fields":
            print(
                json.dumps(
                    {
                        "fields": Preferences.model_json_schema()["properties"],
                        "templates": {
                            k: v.model_dump(exclude_unset=True) for k, v in TEMPLATES.items()
                        },
                    },
                    indent=2,
                )
            )
            return 0
        if args.command == "apply":
            chosen = job_settings(args)
            if chosen is None:
                raise ValueError("Select --profile, --template or --set")
            if "pacing" in chosen.origins:
                print(
                    "Keeping existing cuts. Pacing applies only to new Director drafts.",
                    file=sys.stderr,
                )
            write_private(args.output, personalize(load_plan(args.plan), chosen))
            print(args.output)
            return 0
        if args.command == "create":
            profile = Profile(
                version="1.0", template=args.template or "custom", settings=parse_settings(args.set)
            )
            write_private(args.path, profile)
        else:
            profile = load_profile(args.path)
            if args.command == "delete":
                args.path.unlink()
                print("Removed local profile. Existing plans are unchanged.")
                return 0
            if args.command == "update":
                profile = update(profile, parse_settings(args.set), args.template, args.unset)
                write_private(args.path, profile, replace=True)
            if args.command == "learn":
                delta = corrections(load_plan(args.before), load_plan(args.after))
                save = args.save and bool(delta.model_fields_set)
                if save:
                    write_private(args.path, update(profile, delta), replace=True)
                print(
                    json.dumps(
                        {"changes": delta.model_dump(exclude_unset=True), "saved": save}, indent=2
                    )
                )
                return 0
        print(json.dumps(resolve(profile).summary(), indent=2))
        return 0
    except ValidationError:
        print("roshcut profile: Invalid plan or settings", file=sys.stderr)
    except (ValueError, OSError) as exc:
        print(f"roshcut profile: {exc}", file=sys.stderr)
    return 1
