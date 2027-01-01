"""Profile persistence, Director isolation and playback of styled plans."""

import json
import runpy
import stat
from pathlib import Path

import numpy as np
import pytest
from jsonschema import Draft202012Validator
from PIL import Image

from roshcut.ai.director import direct
from roshcut.ai.memory import (
    Preferences,
    corrections,
    load_profile,
    personalize,
    protected,
    resolve,
)
from roshcut.ai.providers import Settings, chat
from roshcut.ai.tools import catalog
from roshcut.cli import main
from roshcut.planning import inspect_plan, json_schema, load_plan, parse_plan
from roshcut.planning.composite import Compositor
from roshcut.planning.schema import EditPlan
from roshcut.planning.subtitles import Subtitles
from roshcut.timeline import Span, Word

ROOT = Path(__file__).parents[1]
DESKTOP = ROOT / "examples/director/desktop.json"
TUTORIAL = ROOT / "examples/plans/tutorial.json"
POPUP = ROOT / "examples/review/popup.json"


def cli(*args):
    return main([str(a) for a in args])


def test_lifecycle_and_two_tutorials(tmp_path, capsys):
    path = tmp_path / "mine.profile.json"
    assert (
        cli(
            "profile",
            "create",
            path,
            "--template",
            "tutorial",
            "--set",
            "camera_position=left",
            "--set",
            "zoom_scale=2",
            "--set",
            "pacing=keep",
        )
        == 0
    )
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    initial = path.read_bytes()
    assert cli("profile", "create", path) == 1
    assert path.read_bytes() == initial
    assert cli("profile", "show", path) == 0
    capsys.readouterr()
    assert cli("director", DESKTOP, "--profile", path, "--set", "zoom_scale=2.3", "--preview") == 0
    preferences = json.loads(capsys.readouterr().out)["local_preferences"]
    assert preferences["origins"]["zoom_scale"] == "job"
    assert preferences["origins"]["camera_position"] == "profile"
    assert preferences["origins"]["zoom_ramp_frames"] == "template"
    baseline = direct(catalog(json.loads(DESKTOP.read_bytes()))).plan
    assert baseline.version == "1.0"
    for i, x in enumerate((800, 32)):
        data = json.loads(DESKTOP.read_bytes())
        data["source"]["id"] = f"tutorial_{i}"
        data["camera_candidates"][0]["box"]["x"] = x
        src = tmp_path / f"{i}.json"
        src.write_text(json.dumps(data))
        job = tmp_path / f"job{i}"
        assert cli("director", src, "--profile", path, "--set", "zoom_scale=2.3", "-o", job) == 0
        draft = load_plan(job / "draft.plan.json")
        assert draft.version == "1.1" and draft.style.camera_position == "left"
        assert next(r.x for r in draft.regions if r.id == "camera") == x
        assert protected(draft) == protected(baseline)
        assert [a.type for a in draft.actions] == ["blur", "zoom"] and draft.actions[
            -1
        ].scale == 2.3
        assert json.loads((job / "inspection.json").read_bytes()) == inspect_plan(draft)
        trace = json.loads((job / "director.json").read_bytes())
        assert trace["preferences"] == preferences and trace["review_required"]
    assert path.read_bytes() == initial
    assert (
        cli("profile", "update", path, "--unset", "zoom_scale", "--set", "camera_position=right")
        == 0
    )
    assert resolve(load_profile(path)).values.zoom_scale == 1.8
    assert cli("profile", "delete", path, "--yes") == 0
    assert not path.exists()
    assert load_plan(job / "draft.plan.json") == draft
    assert cli("director", DESKTOP, "--profile", path, "-o", tmp_path / "missing") == 1
    assert not (tmp_path / "missing").exists()
    assert cli("director", DESKTOP, "-o", tmp_path / "default") == 0
    assert load_plan(tmp_path / "default/draft.plan.json") == baseline


@pytest.mark.parametrize(
    "value",
    [
        "privacy_blur=false",
        "allow_remote=true",
        "zoom_scale=nan",
        "zoom_scale=4.1",
        "zoom_ramp_frames=0",
        "zoom_ramp_frames=2.5",
        "clean_audio=1",
        "camera_position=top",
        "font=../untrusted",
        "accent=#000000",
        "pacing=aggressive",
    ],
)
def test_bad_preference_rejected_before_provider(monkeypatch, tmp_path, value):
    monkeypatch.setattr(chat, "local", lambda *a: pytest.fail("unexpected provider request"))
    assert (
        cli("director", DESKTOP, "--provider", "local", "--set", value, "-o", tmp_path / "out") == 1
    )
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    "settings",
    [
        '{"accent":"mint","accent":"sky"}',
        '{"zoom_scale":false}',
        '{"script":"x"}',
        '{"zoom_ramp_frames":2.5}',
        "{}" + " " * 17000,
    ],
)
def test_bad_profile_cannot_be_updated_or_deleted(tmp_path, settings):
    path = tmp_path / "bad.profile.json"
    path.write_text('{"version":"1.0","template":"custom","settings":' + settings + "}")
    before = path.read_bytes()
    assert cli("profile", "delete", path, "--yes") == 1
    assert cli("profile", "update", path, "--set", "accent=gold") == 1
    assert path.read_bytes() == before


def test_symlink_and_duplicate_settings(tmp_path):
    p = tmp_path / "p.profile.json"
    link = tmp_path / "alias.profile.json"
    assert cli("profile", "create", p) == 0
    link.symlink_to(p)
    assert cli("profile", "delete", link, "--yes") == 1
    assert link.is_symlink() and p.is_file()
    assert cli("profile", "update", p, "--set", "accent=mint", "--set", "accent=sky") == 1
    assert cli("profile", "update", p, "--unset", "accent", "--set", "accent=sky") == 1
    assert not load_profile(p).settings.model_fields_set


def test_no_provider_disclosure(monkeypatch):
    payloads = []
    answers = iter([{"next": "analyze_audio"}, {"next": "draft"}, {"pause_0": "cut"}] * 2)

    def send(body, port):
        payloads.append(body)
        return chat.Reply(json.dumps(next(answers)))

    monkeypatch.setattr(chat, "local", send)
    evidence = catalog(json.loads(DESKTOP.read_bytes()))
    baseline = direct(evidence, settings=Settings("local")).plan
    styled = direct(
        evidence,
        settings=Settings("local"),
        preferences=resolve(template="talking_head", overrides=Preferences(accent="mint")),
    ).plan
    assert payloads[:3] == payloads[3:]
    assert protected(styled) == protected(baseline)
    assert inspect_plan(styled)["output_frames"] == 283
    assert styled.output.captions == "plain" and styled.style.accent == "mint"


def test_learn_only_explicit_uniform_changes(tmp_path, capsys):
    profile = tmp_path / "test.profile.json"
    assert cli("profile", "create", profile, "--set", "pacing=keep") == 0
    baseline = profile.read_bytes()
    plan = tmp_path / "new.plan.json"
    assert (
        cli(
            "profile",
            "apply",
            TUTORIAL,
            "--profile",
            profile,
            "--set",
            "accent=sky",
            "--set",
            "zoom_scale=2",
            "--set",
            "clean_audio=false",
            "-o",
            plan,
        )
        == 0
    )
    old, new = load_plan(TUTORIAL), load_plan(plan)
    assert protected(old) == protected(new)
    assert inspect_plan(old) == inspect_plan(new)
    assert cli("profile", "apply", TUTORIAL, "--template", "custom", "-o", plan) == 1
    assert (
        cli(
            "profile", "apply", TUTORIAL, "--set", "captions=off", "-o", tmp_path / "skip.plan.json"
        )
        == 1
    )
    assert not (tmp_path / "skip.plan.json").exists()
    capsys.readouterr()
    cmd = ("profile", "learn", profile, "--before", TUTORIAL, "--after", plan)
    assert cli(*cmd) == 0
    changes = {"accent": "sky", "zoom_scale": 2.0, "clean_audio": False}
    assert json.loads(capsys.readouterr().out) == {"changes": changes, "saved": False}
    assert profile.read_bytes() == baseline
    assert cli(*cmd, "--save") == 0
    assert json.loads(profile.read_bytes())["settings"] == {**changes, "pacing": "keep"}
    with pytest.raises(ValueError, match="same source"):
        corrections(old, load_plan(POPUP))


def test_legacy_and_styled_schema(tmp_path, capsys):
    legacy = load_plan(TUTORIAL)
    styled = personalize(legacy, resolve(template="custom"))
    assert cli("plan", "schema", "--version", "1.1") == 0
    schema = json.loads((ROOT / "schemas/edit-plan-v1.1.json").read_bytes())
    assert json.loads(capsys.readouterr().out) == schema == json_schema("1.1")
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(styled.model_dump(mode="json"))
    assert parse_plan(styled.model_dump_json()) == styled
    with pytest.raises(ValueError):
        EditPlan.model_validate_json(styled.model_dump_json())
    for bad in (
        {"version": "1.1"},
        {"style": {}},
        {"version": "1.1", "style": {"font": "/tmp/path"}},
    ):
        with pytest.raises(ValueError):
            parse_plan(json.dumps({**legacy.model_dump(mode="json"), **bad}))


def test_style_reaches_pixels_and_crop():
    old = load_plan(POPUP)
    style = Preferences(accent="mint", camera_position="right", zoom_ramp_frames=12)
    plan = personalize(old, resolve(overrides=style))
    assert plan.style.font_file("custom.ttf") == "custom.ttf"
    a = Compositor(old, [], None, None, np.zeros(27))
    b = Compositor(plan, [], None, None, np.zeros(27))
    assert b.cam_at[0] > a.cam_at[0] and b.cam_at[1] == a.cam_at[1]
    zoom = (old.actions[1], 0, 25)
    assert a.screen_crop(zoom, 3) != b.screen_crop(zoom, 3)
    assert a.screen_crop(zoom, 12) == b.screen_crop(zoom, 12)
    track = Subtitles(
        [Word("سلام", 0, 0.5)], [Span(0, 30, 0)], [], load_plan(TUTORIAL).output, None, style.color
    )
    frame = Image.new("RGB", (1080, 1920))
    track.paint(frame, 0, 500)
    assert np.any(np.all(np.asarray(frame) == (100, 243, 195), axis=2))


def test_review_repair_preserves_style(tmp_path):
    clip = tmp_path / "clip.mkv"
    runpy.run_path(str(POPUP.with_name("generate.py")))["generate"](clip)
    path = tmp_path / "test.plan.json"
    assert (
        cli(
            "profile",
            "apply",
            POPUP,
            "--set",
            "camera_position=right",
            "--set",
            "accent=sky",
            "--set",
            "zoom_ramp_frames=10",
            "-o",
            path,
        )
        == 0
    )
    out = tmp_path / "review"
    assert cli("review", clip, "--plan", path, "-o", out) == 0
    report = json.loads((out / "review.json").read_bytes())
    first, last = report["attempts"]
    for view in ("screen", "camera"):
        assert first["patches"][view]["residual"] == 2
        assert last["patches"][view]["attenuated"] == 18
    final = load_plan(out / "candidate.roshcut/executed.plan.json")
    assert final.style == load_plan(path).style and final.version == "1.1"
