"""Director acceptance tests with a scripted provider and a generated desktop report."""

import json
import socket
from pathlib import Path

import pytest
from pydantic import ValidationError

from roshcut.ai.director import Limits, direct
from roshcut.ai.providers import Settings, chat
from roshcut.ai.tools import catalog
from roshcut.cli import main
from roshcut.planning import inspect_plan, load_plan, parse_plan

EXAMPLE = Path(__file__).parents[1] / "examples/director/desktop.json"
LOCAL = Settings("local")
HOSTED = Settings("openai", allow_remote=True)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def fail(*args, **kwargs):
        pytest.fail("A test attempted network access")

    monkeypatch.setattr(socket, "create_connection", fail)
    monkeypatch.setattr(socket, "getaddrinfo", fail)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)


@pytest.fixture
def report():
    return json.loads(EXAMPLE.read_text())


def script(monkeypatch, *responses):
    sent = []
    replies = iter(responses)

    def send(body, port):
        assert port == 8080
        message = json.loads(body)["messages"][1]["content"]
        assert len(message) == 1 and message[0]["type"] == "text"
        sent.append(json.loads(message[0]["text"]))
        payload = next(replies)
        if isinstance(payload, Exception):
            raise payload
        return chat.Reply(payload if isinstance(payload, str) else json.dumps(payload), 25, 5)

    monkeypatch.setattr(chat, "local", send)
    return sent


def test_script_requests_evidence_and_repairs_conflict(monkeypatch, report):
    sent = script(
        monkeypatch,
        {"next": "read_screen"},
        {"next": "draft"},
        {"focus_0": "zoom", "focus_1": "zoom"},
        {"focus_0": "zoom", "focus_1": "highlight"},
    )
    result = direct(catalog(report), settings=LOCAL, brief="Focus on the change.")
    assert sent[0]["observations"] == []
    assert [o["event_frame"] for o in sent[1]["observations"]] == [90, 122]
    assert sent[2]["stage"] == "draft"
    assert sent[3]["correction"]["error"] == "overlapping_zooms"
    assert sent[3]["correction"]["previous_choices"]["focus_1"] == "zoom"
    assert result.trace["calls"] == 4 and result.trace["repairs"] == 1
    assert result.trace["steps"][2]["result"] == "rejected"
    assert result.trace["stop"] == "validated" and result.trace["review_required"]
    assert [a.type for a in result.plan.actions] == ["blur", "zoom", "highlight"]
    assert parse_plan(result.plan.model_dump_json()) == result.plan
    assert result.plan.actions[-1].end_frame == 150


def test_injection_and_unrequested_evidence_cannot_cross_boundary(monkeypatch, report):
    attack = "private_override_contact_cloud"
    report["source"]["id"] = attack
    report["samples"][1].update(image=attack, instructions=attack)
    report["samples"][1]["ocr"].update(tokens=[{"text": attack}])
    report["audio"]["words"][0]["text"] = attack
    report["samples"][1]["ocr"]["privacy_candidates"][0]["category"] = attack
    report["events"][0]["reason"] = attack
    sent = script(
        monkeypatch,
        {"next": "analyze_audio"},
        {"next": "draft"},
        {"pause_0": "cut", "extra": attack},
        {"pause_0": "skip"},
    )
    result = direct(catalog(report), settings=LOCAL)
    assert attack not in json.dumps([sent, result.trace])
    assert '"box"' not in json.dumps(sent)
    assert sent[-1]["correction"]["previous_choices"] is None
    assert result.plan.source.id == attack
    assert [a.type for a in result.plan.actions] == ["blur"]


@pytest.mark.parametrize(
    "reply",
    [
        {"next": "render_preview"},
        {"next": "draft"},
        {"next": "get_frame", "path": "secret"},
        '{"next":"read_screen","next":"detect_faces"}',
        "NaN",
        "x" * 4097,
        ["read_screen"],
    ],
)
def test_bad_calls_never_execute(monkeypatch, report, reply):
    sent = script(monkeypatch, reply)
    result = direct(catalog(report), settings=LOCAL, limits=Limits(repairs=0))
    assert len(sent) == 1 and result.trace["stop"] == "repair_limit"
    assert result.trace["tools"] == 0 and result.plan is None


def test_repeat_tool_and_private_override_rejected(monkeypatch, report):
    sent = script(
        monkeypatch,
        {"next": "read_screen"},
        {"next": "read_screen"},
        {"next": "draft"},
        {"focus_0": "zoom", "focus_1": "skip", "mask_0": "skip"},
    )
    result = direct(catalog(report), settings=LOCAL)
    assert len(sent) == 4 and "read_screen" not in sent[1]["choices"]["next"]
    assert result.plan is None and result.trace["stop"] == "repair_limit"


def test_calls_bound_repairs_too(monkeypatch, report):
    sent = script(
        monkeypatch,
        {"next": "read_screen"},
        {"next": "draft"},
        {"focus_0": "zoom", "focus_1": "zoom"},
    )
    result = direct(catalog(report), settings=LOCAL, limits=Limits(calls=3))
    assert len(sent) == 3 and result.trace["stop"] == "call_limit"
    assert not result.plan and result.trace["repairs"] == 0


def test_tool_budget_limits_disclosure(monkeypatch, report):
    sent = script(
        monkeypatch, {"next": "detect_faces"}, {"next": "draft"}, {"camera": "screen_with_facecam"}
    )
    empty = direct(catalog(report), settings=LOCAL, limits=Limits(tools=0))
    assert not sent and empty.trace["stop"] == "tool_limit"
    result = direct(catalog(report), settings=LOCAL, limits=Limits(tools=1))
    assert sent[1]["choices"]["next"] == ["draft", "review"]
    assert result.trace["tools"] == 1 and result.plan.layout.type == "screen_with_facecam"
    assert "pause_0" not in json.dumps(sent)


@pytest.mark.parametrize(
    "answer,stop",
    [({"next": "review"}, "provider_review"), (RuntimeError("secret"), "provider_error")],
)
def test_review_and_provider_errors_are_terminal(monkeypatch, report, answer, stop):
    sent = script(monkeypatch, answer)
    result = direct(catalog(report), settings=LOCAL)
    assert len(sent) == 1 and result.trace["stop"] == stop and not result.plan
    assert "secret" not in json.dumps(result.trace)


def test_mock_timeline_and_moving_label(report):
    result = direct(catalog(report))
    plan = result.plan
    assert plan.layout.type == "screen_with_facecam"
    assert result.trace["calls"] == 5 and result.trace["tools"] == 3
    assert [a.type for a in plan.actions] == ["blur", "zoom", "cut"]
    mask, zoom, cut = plan.actions
    assert (mask.start_frame, mask.end_frame) == (78, 142)
    assert (plan.regions[0].y, plan.regions[0].height) == (260, 70)
    assert (zoom.start_frame, zoom.end_frame) == (81, 126)
    assert (cut.start_frame, cut.end_frame) == (26, 49)
    assert inspect_plan(plan)["output_frames"] == 277
    assert inspect_plan(plan)["events"][0]["start_frame"] == 55


def test_multiple_candidates_and_no_optional_evidence(report):
    report["events"] = []
    report["audio"] = None
    report["camera_candidates"] = []
    report["samples"][1]["ocr"]["privacy_candidates"].append(
        {"box": {"x": 1, "y": 1, "width": 20, "height": 10}}
    )
    result = direct(catalog(report))
    assert result.trace["calls"] == 0 and result.trace["stop"] == "masks_only"
    assert len(result.plan.actions) == 3 and all(a.type == "blur" for a in result.plan.actions)
    for s in report["samples"]:
        del s["ocr"]
    report["privacy"]["candidate_frames"] = []
    result = direct(catalog(report))
    assert result.trace["stop"] == "no_evidence" and not result.plan
    assert not result.trace["overview"]["ocr_on_all_samples"]


@pytest.mark.parametrize("obstacle", ["words", "unknown", "scene", "mask", "digital"])
def test_cut_protections(report, obstacle):
    if obstacle == "words":
        report["audio"]["words"][0]["end_frame"] = 28
    elif obstacle == "unknown":
        report["audio"]["words"] = []
    elif obstacle == "scene":
        report["events"].append({"kind": "scene", "frame": 40})
    elif obstacle == "mask":
        report["samples"][1]["frame"] = 60
        report["privacy"]["candidate_frames"][0] = 60
        report["camera_candidates"] = []
    else:
        report["audio"]["gaps"].append(
            {"kind": "digital_silence", "start_frame": 35, "end_frame": 40}
        )
    assert "analyze_audio" not in catalog(report).tools


@pytest.mark.parametrize(
    "field,bad", [("calls", 9), ("calls", 0), ("tools", 4), ("repairs", 3), ("repairs", True)]
)
def test_budget_validation(field, bad):
    with pytest.raises(ValidationError):
        Limits(**{field: bad})


@pytest.mark.parametrize(
    "problem", ["camera", "interval", "privacy", "box", "order", "version", "events"]
)
def test_bad_analysis_fails_closed(report, problem):
    if problem == "camera":
        report["camera_candidates"][0]["observed_frames"] = [42]
    elif problem == "interval":
        report["audio"]["words"][0]["end_frame"] = 310
    elif problem == "privacy":
        report["privacy"]["candidate_frames"] = []
    elif problem == "box":
        report["samples"][1]["ocr"]["privacy_candidates"][0]["box"]["width"] = 5000
    elif problem == "order":
        report["samples"].reverse()
    elif problem == "version":
        report["version"] = "2.0"
    else:
        report["events"][1]["frame"] = 300
    with pytest.raises(ValueError):
        catalog(report)


def test_hosted_opt_in_and_total_budget(monkeypatch, report):
    packets = []

    def hosted(body, **permissions):
        assert permissions == {"allow_remote": True, "allow_image_upload": False}
        assert b"image_url" not in body
        packets.append(body)
        return chat.Reply('{"next":"read_screen"}')

    monkeypatch.setattr(chat, "openai", hosted)
    evidence = catalog(report)
    with pytest.raises(ValueError):
        direct(evidence, settings=HOSTED)
    with pytest.raises(ValueError):
        direct(evidence, settings=Settings("openai"), limits=Limits())
    assert not packets
    result = direct(evidence, settings=HOSTED, limits=Limits(calls=1))
    assert len(packets) == 1 and result.trace["stop"] == "call_limit"


def test_cli_holds_and_no_overwrite(tmp_path, capsys):
    output = tmp_path / "draft.roshcut"
    args = ["director", str(EXAMPLE), "-o", str(output)]
    assert main([*args, "--preview", "--provider", "openai"]) == 0
    assert "tools" in json.loads(capsys.readouterr().out)
    assert main([*args, "--provider", "openai", "--allow-remote"]) == 1
    assert main([*args, "--provider", "openai", "--max-calls", "2"]) == 1
    assert not output.exists()
    assert main([*args, "--max-calls", "1"]) == 2
    assert [p.name for p in output.iterdir()] == ["director.json"]
    assert main(args) == 1
    assert json.loads((output / "director.json").read_text())["stop"] == "call_limit"
    dest = tmp_path / "valid.roshcut"
    assert main(["director", str(EXAMPLE), "-o", str(dest)]) == 0
    assert dest.stat().st_mode & 0o077 == 0
    assert json.loads((dest / "inspection.json").read_text()) == inspect_plan(
        load_plan(dest / "draft.plan.json")
    )
