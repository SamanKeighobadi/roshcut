import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from roshcut.cli import main
from roshcut.planning import inspect_plan, json_schema, load_plan, parse_plan
from roshcut.planning.io import MAX_BYTES

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples" / "plans"
SOURCE = {"id": "demo", "width": 1280, "height": 720, "frames": 300, "fps": 30}


def make_plan(*actions, **fields):
    data = {"version": "1.0", "source": SOURCE, "actions": actions, **fields}
    return parse_plan(json.dumps(data))


def action(kind, start=0, end=1, name="test", **detail):
    return {"type": kind, "id": name, "start_frame": start, "end_frame": end, **detail}


def test_published_schema_and_examples():
    schema = json.loads((ROOT / "schemas/edit-plan-v1.json").read_text())
    assert json_schema() == schema
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    for path in EXAMPLES.glob("*.json"):
        validator.validate(json.loads(path.read_text()))
        plan = load_plan(path)
        assert parse_plan(plan.model_dump_json()) == plan


def test_tutorial_schedule():
    plan = load_plan(EXAMPLES / "tutorial.json")
    doc = inspect_plan(plan)
    assert doc["privacy_review_required"]
    assert doc["output_frames"] == 810 and doc["duration"] == 27
    assert {e["id"]: (e["start_frame"], e["end_frame"]) for e in doc["events"]} == {
        "heading": (0, 90),
        "fix_name": (30, 60),
        "click_noise": (558, 564),
        "hide_name": (570, 675),
        "show_switch": (585, 660),
        "outline": (600, 642),
        "click": (630, 636),
    }
    reverse = plan.model_dump(mode="json")
    reverse["actions"].reverse()
    assert inspect_plan(parse_plan(json.dumps(reverse))) == doc


def test_crossing_adjacent_and_fully_removed():
    plan = make_plan(
        action("cut", 10, 20, "a"),
        action("cut", 20, 30, "b"),
        action("title", 5, 40, "c", text="Demo"),
        action("mute", 10, 30, "d"),
    )
    doc = inspect_plan(plan)
    assert doc["output_frames"] == 280
    assert doc["fully_cut"] == ["d"]
    assert doc["events"] == [action("title", 5, 20, "c")]
    assert not doc["privacy_review_required"]


@pytest.mark.parametrize(
    "fields",
    [
        {"version": "2.0"},
        {"script": "unexpected"},
        {"source": {**SOURCE, "fps": 24}},
        {"source": {**SOURCE, "frames": True}},
        {"source": {**SOURCE, "frames": 0}},
        {"source": {**SOURCE, "frames": 10**500}},
        {"output": {"width": 720, "height": 1920}},
        {"output": {"clean_audio": "yes"}},
        {"regions": [{"id": "r", "x": 1279, "y": 0, "width": 2, "height": 1}]},
        {"regions": [{"id": "r", "x": 0, "y": 0, "width": 2, "height": 1}] * 2},
        {"layout": {"type": "screen_with_facecam", "screen": "a", "facecam": "b"}},
        {"actions": [action("title", text=" ")]},
        {"actions": [action("mute", 0, 301)]},
        {"actions": [action("cut", 10, 10)]},
        {"actions": [action("cut", -1, 3)]},
        {"actions": [action("cut", 0, 300)]},
        {"actions": [action("cut", 0, 150, "a"), action("cut", 150, 300, "b")]},
        {"actions": [action("mute", 0, 1.2)]},
        {"actions": [action("cut", 0, "1")]},
        {"actions": [action("blur", target="missing")]},
        {"actions": [action("run", code="...")]},
        {"actions": [action("sfx", effect="click", path="file.wav")]},
        {"actions": [action("sfx", effect="pop", gain_db=20)]},
        {"actions": [action("zoom", target="x", scale=5)]},
        {"actions": [action("mute"), action("mute")]},
        {"output": {"captions": "off"}, "actions": [action("caption", text="correction")]},
    ],
)
def test_bad_plan(fields):
    with pytest.raises(ValueError):
        make_plan(**fields)


@pytest.mark.parametrize("kind", ["cut", "title", "zoom", "caption"])
def test_track_conflicts(kind):
    data = {"regions": [{"id": "camera", "x": 0, "y": 0, "width": 1280, "height": 720}]}
    extra = {
        "zoom": {"target": "camera", "scale": 2},
        "title": {"text": "A"},
        "caption": {"text": "B"},
    }.get(kind, {})
    a = action(kind, 0, 10, "a", **extra)
    with pytest.raises(ValueError, match="overlapping"):
        make_plan(a, action(kind, 9, 20, "b", **extra), **data)
    make_plan(a, action(kind, 10, 20, "b", **extra), **data)


def test_overlapping_masks_and_exclusive_end():
    plan = make_plan(
        action("blur", 1, 300, "one", target="panel"),
        action("blur", 299, 300, "two", target="panel"),
        regions=[{"id": "panel", "x": 1279, "y": 719, "width": 1, "height": 1}],
    )
    assert len(inspect_plan(plan)["events"]) == 2


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ('{"a":{"b":1,"b":2}}', "duplicate"),
        ('{"x":NaN}', "non-finite"),
        ('{"x":Infinity}', "non-finite"),
        (b" " * (MAX_BYTES + 1), "2 MiB"),
    ],
)
def test_json_boundary(data, message):
    with pytest.raises(ValueError, match=message):
        parse_plan(data)


def test_cli_import_validate_inspect(tmp_path, capsys):
    path = tmp_path / "timeline.json"
    timeline = {
        "fps": 30,
        "duration": 2,
        "spans": [{"first": 10, "stop": 40, "offset": 0}, {"first": 70, "stop": 100, "offset": 30}],
    }
    path.write_text(json.dumps(timeline))
    cmd = [
        "plan",
        "init",
        "--width",
        "640",
        "--height",
        "360",
        "--frames",
        "120",
        "--timeline",
        str(path),
    ]
    assert main(cmd) == 0
    p = tmp_path / "my.plan.json"
    p.write_text(capsys.readouterr().out)
    assert len(load_plan(p).actions) == 3
    assert main(["plan", "validate", str(p)]) == 0
    assert "Valid" in capsys.readouterr().out
    assert main(["plan", "inspect", str(p)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert all(result[k] == v for k, v in timeline.items())
    timeline["spans"][1]["offset"] = 31
    path.write_text(json.dumps(timeline))
    assert main(cmd) == 1
    assert "offset" in capsys.readouterr().err


def test_cli_errors_and_schema(tmp_path, capsys):
    p = tmp_path / "invalid.json"
    p.write_text('{"version":"9.0"}')
    assert main(["plan", "validate", str(p)]) == 1
    captured = capsys.readouterr()
    assert "version" in captured.err and not captured.out and "Traceback" not in captured.err
    assert main(["plan", "schema"]) == 0
    assert json.loads(capsys.readouterr().out) == json_schema()
