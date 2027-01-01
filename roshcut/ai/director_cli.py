"""Build a reviewable edit draft from local analysis with bounded provider calls."""

import argparse
import json
import sys
import tempfile
from pathlib import Path

from pydantic import ValidationError

from ..planning import inspect_plan
from .director import DEFAULT_BRIEF, Limits, direct
from .evidence import load_analysis
from .profile_cli import job_args, job_settings
from .providers import Settings
from .tools import catalog


def _save(output, result):
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".roshcut-") as tmp:
        stage = Path(tmp) / "job"
        stage.mkdir(mode=0o700)
        files = {"director.json": result.trace}
        if result.plan:
            files["draft.plan.json"] = result.plan.model_dump()
            files["inspection.json"] = inspect_plan(result.plan)
        for name, value in files.items():
            (stage / name).write_text(
                json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
        stage.rename(output)


def main(argv):
    p = argparse.ArgumentParser(prog="roshcut director", description=__doc__, allow_abbrev=False)
    p.add_argument("report", type=Path, help="Local analysis.json")
    p.add_argument("-o", "--output", type=Path, help="New private result directory")
    p.add_argument("--provider", choices=["mock", "local", "openai"], default="mock")
    p.add_argument(
        "--brief",
        default=DEFAULT_BRIEF,
        help="Short editorial request for local or hosted inference",
    )
    p.add_argument("--model")
    p.add_argument("--port", type=int, help="Local server port (default 8080)")
    p.add_argument("--max-calls", type=int, help="1 to 8, including corrections (default 6)")
    p.add_argument("--max-tools", type=int, default=3, help="0 to 3 evidence requests")
    p.add_argument("--max-repairs", type=int, default=1, help="0 to 2 corrective calls")
    p.add_argument(
        "--allow-remote", action="store_true", help="Permit up to --max-calls hosted requests"
    )
    p.add_argument(
        "--preview",
        action="store_true",
        help="Print the brief and possible evidence without making requests",
    )
    job_args(p)
    args = p.parse_args(argv)
    try:
        preferences = job_settings(args)
        evidence = catalog(load_analysis(args.report))
        limits = Limits(
            calls=6 if args.max_calls is None else args.max_calls,
            tools=args.max_tools,
            repairs=args.max_repairs,
        )
        if args.preview:
            print(
                json.dumps(
                    {
                        **({"local_preferences": preferences.summary()} if preferences else {}),
                        "brief": args.brief,
                        "limits": limits.model_dump(),
                        "overview": evidence.overview(),
                        "tools": {k: [o.summary() for o in v] for k, v in evidence.tools.items()},
                    },
                    indent=2,
                    ensure_ascii=False,
                )
            )
            return 0
        if args.provider == "openai" and (not args.allow_remote or args.max_calls is None):
            raise ValueError("OpenAI requires --allow-remote and an explicit --max-calls")
        if args.port is not None and args.provider != "local":
            raise ValueError("--port applies only to local inference")
        dest = args.output or args.report.with_suffix(".director.roshcut")
        if dest.exists() or dest.is_symlink() or not dest.parent.is_dir():
            raise ValueError("Choose a new directory under an existing parent")
        settings = Settings(
            args.provider, args.model, 8080 if args.port is None else args.port, args.allow_remote
        )
        result = direct(
            evidence, settings=settings, limits=limits, brief=args.brief, preferences=preferences
        )
        _save(dest, result)
        print(
            f"{result.trace['stop']} after {result.trace['calls']} calls. Review required. {dest}"
        )
        return 0 if result.plan else 2
    except (ValidationError, KeyError, AttributeError, TypeError):
        print("roshcut director: Invalid analysis or budget", file=sys.stderr)
    except (ValueError, OSError) as exc:
        print(f"roshcut director: {exc}", file=sys.stderr)
    return 1
