"""Private full-resolution review. Only additive mask repairs are authorized."""

import json
import tempfile
from collections import defaultdict
from pathlib import Path

from pydantic import ValidationError

from ..planning import EditPlan, inspect_plan, kept_spans, load_plan
from ..planning.composite import Compositor, rect, viewport
from ..planning.executor import _digest, execute
from ..planning.subtitles import TextOverflow, label
from ..vision.tracking import track
from ..vision.verification import verify


def events_for(plan):
    actions = {a.id: a for a in plan.actions}
    return [
        (actions[e["id"]], e["start_frame"], e["end_frame"]) for e in inspect_plan(plan)["events"]
    ]


def contains(box, target):
    x, y, r, b = box
    left, top, right, bottom = target
    return x <= left and y <= top and r >= right and b >= bottom


def gaps(plan, matches):
    regions = {r.id: rect(r) for r in plan.regions}
    masks = [a for a in plan.actions if a.type == "blur"]
    return [
        m
        for m in matches
        if not any(
            a.start_frame <= m.source < a.end_frame and contains(regions[a.target], m.box)
            for a in masks
        )
    ]


def findings(items):
    groups = defaultdict(set)
    for m, code, view in items:
        groups[code, m.action, view].add((m.source, m.output))
    result = []
    for (code, action, view), points in groups.items():
        last = None
        for n, out in sorted(points):
            if last != (n, out):
                result.append(
                    {
                        "code": code,
                        "action": action,
                        "view": view,
                        "source_start": n,
                        "output_start": out,
                    }
                )
            last = (n + 1, out + 1)
            result[-1].update(source_end=n + 1, output_end=out + 1)
    return result


def revise(plan, missed):
    """Cover the path of each consecutive run without weakening any original mask."""
    regions = {r.id: rect(r) for r in plan.regions}
    actions = {a.id: a for a in plan.actions}
    data = plan.model_dump(mode="json")
    used = set(actions) | set(regions)
    runs = []
    for m in sorted(missed, key=lambda m: (m.action, m.source)):
        if not runs or runs[-1][-1].action != m.action or m.source > runs[-1][-1].source + 1:
            runs.append([])
        runs[-1].append(m)
    if len(runs) > 16:
        return None
    for run in runs:
        old = actions[run[0].action]
        x, y, r, b = regions[old.target]
        left = max(0, x + min(m.shift[0] for m in run) - 4)
        top = max(0, y + min(m.shift[1] for m in run) - 4)
        right = min(plan.source.width, r + max(m.shift[0] for m in run) + 4)
        bottom = min(plan.source.height, b + max(m.shift[1] for m in run) + 4)
        key = next(f"repair_{i}" for i in range(1200) if f"repair_{i}" not in used)
        used.add(key)
        data["regions"].append(
            {"id": key, "x": left, "y": top, "width": right - left, "height": bottom - top}
        )
        data["actions"].append(
            {
                "type": "blur",
                "id": key,
                "target": key,
                "start_frame": max(0, run[0].source - 1),
                "end_frame": min(plan.source.frames, run[-1].source + 2),
                "radius_px": max(16, old.radius_px),
                "reason": "Cover a tracked transition during review.",
            }
        )
    try:
        return EditPlan.model_validate(data)
    except ValidationError:
        return None


def layout_notes(plan, events):
    notes = []
    regions = {r.id: rect(r) for r in plan.regions}
    if plan.layout.type == "screen_with_facecam" and contains(
        regions[plan.layout.screen], regions[plan.layout.facecam]
    ):
        notes.append({"code": "possible_duplicate_camera"})
    comp = Compositor(plan, events, None, None, None)
    for a, start, end in events:
        if a.type != "zoom":
            continue
        target = comp.regions[a.target]
        peak = viewport(comp.bounds, comp.screen_size, (a, start, end), target, (start + end) // 2)
        if not contains(peak, regions[a.target]):
            notes.append(
                {
                    "code": "zoom_target_cropped",
                    "action": a.id,
                    "output_start": start,
                    "output_end": end,
                }
            )
    return notes


def inspect_text(plan, events, font):
    for a, start, end in events:
        if a.type not in ("title", "caption"):
            continue
        title = a.type == "title"
        text = a.text if title else " ".join(a.text.split())
        try:
            label(
                text,
                plan.output.width,
                round(plan.output.height * (0.116 if title else 0.12)),
                font,
            )
        except TextOverflow:
            return {
                "code": "text_overflow",
                "action": a.id,
                "output_start": start,
                "output_end": end,
            }
    return None


def review(source, plan_path, dest, *, words=None, font=None, max_revisions=1, source_sha256=None):
    if max_revisions not in (0, 1):
        raise ValueError("Choose zero or one revision")
    if dest.exists() or dest.is_symlink():
        raise ValueError("Output already exists")
    source = source.resolve(strict=True)
    if not source.is_file():
        raise ValueError("Expected a regular local video")
    plan = load_plan(plan_path)
    if plan.source.frames > 9000 or plan.source.width * plan.source.height > 3840 * 2160:
        raise ValueError("Review supports up to 9000 frames and 4K pixel area")
    inputs = {
        k: p for k, p in [("source", source), ("words", words), ("font", font)] if p is not None
    }
    hashes = {k: _digest(p) for k, p in inputs.items()}
    fingerprint = hashes["source"]
    if source_sha256 is not None and fingerprint != source_sha256.lower():
        raise ValueError("Source SHA-256 does not match")
    report = {
        "version": "1.0",
        "inputs": hashes,
        "max_revisions": max_revisions,
        "status": "blocked",
        "review_required": True,
        "attempts": [],
        "tracking": {},
        "warnings": layout_notes(plan, events_for(plan)),
    }
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".roshcut-") as tmp:
        stage = Path(tmp) / "report"
        stage.mkdir(mode=0o700)
        for i in range(max_revisions + 1):
            path = stage / f"revision-{i}.plan.json"
            path.write_text(plan.model_dump_json(indent=2) + "\n", encoding="utf-8")
            attempt = {"revision": i, "plan_sha256": _digest(path), "findings": []}
            report["attempts"].append(attempt)
            events = events_for(plan)
            problem = inspect_text(plan, events, font)
            if problem:
                attempt["findings"].append(problem)
                report["stop"] = "text_overflow"
                break
            preview = Path(tmp) / f"preview-{i}"
            try:
                execute(source, path, preview, words=words, font=font, source_sha256=fingerprint)
            except TextOverflow:
                attempt["findings"].append({"code": "text_overflow"})
                report["stop"] = "text_overflow"
                break
            if i == 0:
                matches, report["tracking"] = track(source, plan, kept_spans(plan))
                if not matches:
                    report["warnings"].append({"code": "no_patch_evidence"})
                for key, stats in report["tracking"].items():
                    if stats["status"] != "tracking" or stats["matched"] < stats["checked"]:
                        report["warnings"].append({"code": "tracking_incomplete", "action": key})
            video = preview / "video.mp4"
            attempt["video_sha256"] = _digest(video)
            missed = gaps(plan, matches)
            counts, residual = verify(video, plan, events, matches)
            attempt["patches"] = counts
            attempt["findings"] = findings(
                [(m, "mask_gap", "source") for m in missed]
                + [(m, "residual_detail", view) for m, view in residual]
            )
            if not attempt["findings"]:
                report.update(status="manual_review", stop="checks_finished")
                preview.rename(stage / "candidate.roshcut")
                break
            if i >= max_revisions:
                report["stop"] = "revision_limit"
                break
            if not missed:
                report["stop"] = "residual_detail"
                break
            revised = revise(plan, missed)
            if revised is None:
                report["stop"] = "repair_limit"
                break
            plan = revised
        if any(_digest(p) != hashes[k] for k, p in inputs.items()):
            raise ValueError("Review inputs changed")
        (stage / "review.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        stage.rename(dest)
    return report
