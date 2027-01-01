"""Public offline reproduction and negative cases for the review gate."""

import hashlib
import json
import runpy
from pathlib import Path

import numpy as np
import pytest

from roshcut.ai import reviewer
from roshcut.cli import main
from roshcut.planning import kept_spans, load_plan, parse_plan
from roshcut.vision.tracking import Match, track
from roshcut.vision.verification import measure

EXAMPLE = Path(__file__).parents[1] / "examples/review"
PLAN = EXAMPLE / "popup.json"


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    path = tmp_path_factory.mktemp("source") / "private.mkv"
    runpy.run_path(str(EXAMPLE / "generate.py"))["generate"](path)
    return path


def test_repair_both_encoded_copies(clip, tmp_path):
    out = tmp_path / "report"
    assert main(["review", str(clip), "--plan", str(PLAN), "-o", str(out)]) == 0
    data = (out / "review.json").read_text()
    assert "Demo-42" not in data and str(clip) not in data
    report = json.loads(data)
    assert report["status"] == "manual_review" and report["review_required"]
    assert {"code": "possible_duplicate_camera"} in report["warnings"]
    assert {"code": "tracking_incomplete", "action": "private"} in report["warnings"]
    original, fixed = report["attempts"]
    assert {f["view"] for f in original["findings"]} == {"screen", "camera", "source"}
    for f in original["findings"]:
        assert (f["source_start"], f["source_end"]) == (6, 8)
        assert (f["output_start"], f["output_end"]) == (3, 5)
    assert not fixed["findings"]
    for view in ("screen", "camera"):
        assert fixed["patches"][view] == {"attenuated": 18}
    original_plan = load_plan(PLAN)
    assert original_plan == load_plan(out / "revision-0.plan.json")
    updated = load_plan(out / "revision-1.plan.json")
    assert updated.actions[:-1] == original_plan.actions
    assert updated.actions[-1].type == "blur"
    assert updated.regions[:-1] == original_plan.regions
    candidate = out / "candidate.roshcut"
    assert updated == load_plan(candidate / "executed.plan.json")
    assert list(out.rglob("*.mp4")) == [candidate / "video.mp4"]
    assert (
        hashlib.sha256((candidate / "video.mp4").read_bytes()).hexdigest() == fixed["video_sha256"]
    )
    assert not list(tmp_path.glob(".roshcut-*"))
    with pytest.raises(ValueError, match="exists"):
        reviewer.review(clip, PLAN, out)


def test_no_revision_holds_preview(clip, tmp_path):
    out = tmp_path / "held"
    assert (
        main(["review", str(clip), "--plan", str(PLAN), "--max-revisions", "0", "-o", str(out)])
        == 3
    )
    report = json.loads((out / "review.json").read_text())
    assert report["status"] == "blocked" and report["stop"] == "revision_limit"
    assert len(report["attempts"]) == 1 and not list(out.rglob("*.mp4"))


def test_recheck_can_block_a_bad_revision(clip, tmp_path, monkeypatch):
    monkeypatch.setattr(reviewer, "revise", lambda plan, missed: plan)
    report = reviewer.review(clip, PLAN, tmp_path / "repeat")
    assert report["stop"] == "revision_limit"
    assert len(report["attempts"]) == 2 and report["attempts"][1]["findings"]
    assert not list(tmp_path.rglob("*.mp4"))


@pytest.mark.parametrize("kind", ["title", "caption"])
def test_unfit_text_is_held_without_render(clip, tmp_path, kind):
    data = json.loads(PLAN.read_bytes())
    data["output"]["captions"] = "plain"
    data["actions"].append(
        {"type": kind, "id": "long", "text": "W" * 240, "start_frame": 4, "end_frame": 15}
    )
    plan = tmp_path / "wide.json"
    plan.write_text(json.dumps(data))
    report = reviewer.review(clip, plan, tmp_path / "out")
    assert report["status"] == "blocked" and report["stop"] == "text_overflow"
    assert report["attempts"][0]["findings"] == [
        {"code": "text_overflow", "action": "long", "output_start": 1, "output_end": 12}
    ]
    assert not list(tmp_path.rglob("*.mp4"))


def test_reject_invalid_limits_and_identity(clip, tmp_path):
    for options in ({"max_revisions": 2}, {"source_sha256": "0" * 64}):
        with pytest.raises(ValueError):
            reviewer.review(clip, PLAN, tmp_path / "invalid", **options)
    data = json.loads(PLAN.read_bytes())
    data["source"]["frames"] = 9001
    plan = tmp_path / "huge.json"
    plan.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="9000"):
        reviewer.review(clip, plan, tmp_path / "invalid")
    assert not (tmp_path / "invalid").exists()


def test_exclusions_and_unknowns(clip):
    data = json.loads(PLAN.read_bytes())
    data["regions"][-1]["y"] = 8
    data["regions"].append({"id": "small", "x": 1, "y": 1, "width": 6, "height": 3})
    data["actions"].append(
        {"type": "blur", "id": "tiny", "target": "small", "start_frame": 4, "end_frame": 12}
    )
    plan = parse_plan(json.dumps(data))
    matches, summary = track(clip, plan, kept_spans(plan))
    assert not matches and summary["tiny"]["status"] == "unsupported_size"
    assert summary["private"]["status"] == "low_contrast"


def test_skips_discarded_frames(clip):
    data = json.loads(PLAN.read_bytes())
    data["actions"].append({"type": "cut", "id": "extra", "start_frame": 6, "end_frame": 8})
    plan = parse_plan(json.dumps(data))
    matches, _ = track(clip, plan, kept_spans(plan))
    assert matches and matches[0].source == 8 and matches[0].output == 3
    assert not reviewer.gaps(plan, matches)


def test_partial_patch_does_not_count_as_verified():
    frame = np.zeros((100, 100), np.uint8)
    match = Match("private", 0, 0, (0, 0, 20, 20), frame[:20, :20], (0, 0))
    assert measure(frame, match, (10, 0, 110, 100), (100, 100), (0, 0), False) == "partial"
    assert measure(frame, match, (0, 0, 100, 100), (100, 100), (0, 0), False) == "uncertain"


def test_failure_cleans_private_work(clip, tmp_path, monkeypatch):
    def fail(*args):
        raise RuntimeError("decoder failed")

    monkeypatch.setattr(reviewer, "verify", fail)
    with pytest.raises(RuntimeError, match="decoder failed"):
        reviewer.review(clip, PLAN, tmp_path / "failed")
    assert not list(tmp_path.iterdir())


def test_unmasked_job_never_grants_approval(clip, tmp_path):
    data = json.loads(PLAN.read_bytes())
    data["actions"] = []
    data["layout"] = {"type": "center_crop"}
    path = tmp_path / "empty.json"
    path.write_text(json.dumps(data))
    report = reviewer.review(clip, path, tmp_path / "out")
    assert report["warnings"] == [{"code": "no_patch_evidence"}]
    assert report["status"] == "manual_review" and report["review_required"]


def test_peak_zoom_check_and_tracking_limits(clip):
    data = json.loads(PLAN.read_bytes())
    data["source"]["frames"] = 500
    data["actions"][1]["scale"] = 4
    data["actions"][1]["target"] = "desk"
    data["actions"][2]["end_frame"] = 430
    plan = parse_plan(json.dumps(data))
    assert track(clip, plan, kept_spans(plan)) == ([], {"private": {"status": "limit"}})
    notes = reviewer.layout_notes(plan, reviewer.events_for(plan))
    assert any(n["code"] == "zoom_target_cropped" for n in notes)


def test_residual_under_valid_mask_is_not_auto_released(clip, tmp_path, monkeypatch):
    def residual(video, plan, events, matches):
        return {}, [(matches[-1], "screen")]

    monkeypatch.setattr(reviewer, "verify", residual)
    report = reviewer.review(clip, PLAN, tmp_path / "out")
    assert report["status"] == "blocked" and report["attempts"][-1]["findings"]
    assert not list(tmp_path.rglob("*.mp4"))
