"""Generate the desktop fixture locally. No user media, network or speech model."""

import json
import subprocess as sp

import cv2 as cv
import numpy as np
import pytest
from PIL import Image

from roshcut.cli import main
from roshcut.planning.schema import Source
from roshcut.timeline import RATE
from roshcut.vision import screen
from roshcut.vision.analyze import analyze
from roshcut.vision.audio import gaps
from roshcut.vision.faces import camera_candidates
from roshcut.vision.frames import Geometry, geometry, select_frames
from roshcut.vision.screen import Token, observations


def desktop(n):
    """Two scenes, a drawn face in a corner, and a moving fictional label."""
    a = np.full((540, 960, 3), 45 if n < 30 else 225, np.uint8)

    def dot(x, y, r, col):
        cv.circle(a, (870 + x, 450 + y), r, (col,) * 3, -1, cv.LINE_AA)

    dot(0, 0, 77, 230)
    dot(0, 0, 74, 90)
    cv.ellipse(a, (870, 451), (41, 49), 0, 0, 360, (202,) * 3, -1, cv.LINE_AA)
    for x in (-16, 16):
        dot(x, -9, 10, 110)
        dot(x, -9, 7, 245)
        dot(x, -8, 5, 20)
        cv.line(a, (870 + x - 10, 432), (870 + x + 10, 432), (60,) * 3, 3)
    cv.ellipse(a, (870, 421), (40, 22), 0, 180, 360, (22,) * 3, -1)
    cv.line(a, (870, 444), (865, 459), (140,) * 3, 3)
    cv.ellipse(a, (870, 463), (17, 7), 0, 0, 180, (30,) * 3, 3, cv.LINE_AA)
    if 8 <= n < 22:
        y = 100 if n < 15 else 260
        cv.rectangle(a, (30, y), (665, y + 90), (255, 255, 255), -1)
        cv.putText(
            a,
            "demo@example.com",
            (64, y + 58),
            cv.FONT_HERSHEY_SIMPLEX,
            1.3,
            (0, 0, 0),
            3,
            cv.LINE_AA,
        )
    if n == 42:
        cv.rectangle(a, (96, 42), (290, 136), (20, 40, 60), -1)
    return a


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    cv.setNumThreads(1)
    src = tmp_path_factory.mktemp("demo") / "offline demo.mp4"
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-s",
        "960x540",
        "-r",
        "30",
        "-i",
        "pipe:0",
        "-f",
        "lavfi",
        "-i",
        "anullsrc=r=48000:cl=mono:d=2",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        str(src),
    ]
    with sp.Popen(cmd, stdin=sp.PIPE) as writer:
        for i in range(60):
            writer.stdin.write(desktop(i).tobytes())
    assert writer.returncode == 0
    return src


def test_private_report_and_short_changes(demo, tmp_path):
    out = tmp_path / "evidence"
    words = tmp_path / "words.json"
    words.write_text('[{"text":"private","start":0.1,"end":0.5}]')
    args = [
        "analyze",
        str(demo),
        "-o",
        str(out),
        "--max-frames",
        "14",
        "--ocr",
        "off",
        "--words",
        str(words),
    ]
    assert main(args) == 0
    assert main(args) == 1
    assert list(out.iterdir()) == [out / "analysis.json"]
    text = (out / "analysis.json").read_text()
    report = json.loads(text)
    assert '"private"' not in text and str(demo) not in text
    assert Source(**report["source"]).width == 960
    assert report["privacy"] == {
        "review_required": True,
        "coverage": "unchecked",
        "candidate_frames": [],
    }
    assert report["audio"]["words"][0] == {
        "id": 0,
        "start": 0.1,
        "end": 0.5,
        "start_frame": 3,
        "end_frame": 15,
    }
    assert len(report["samples"]) == 14
    assert any(e["kind"] == "scene" and e["frame"] == 30 for e in report["events"])
    assert {8, 15, 42} <= {s["frame"] for s in report["samples"]}
    assert any(c["corner"] == "bottom_right" for c in report["camera_candidates"])


def test_orientation_and_video_only(demo, tmp_path):
    rotated = tmp_path / "rotate.mp4"
    supported = sp.check_output(["ffmpeg", "-hide_banner", "-h", "full"], stderr=sp.STDOUT)
    options = (
        ["-display_rotation:v:0", "90", "-i", str(demo)]
        if b"-display_rotation" in supported
        else ["-i", str(demo), "-metadata:s:v:0", "rotate=90"]
    )
    sp.run(["ffmpeg", "-v", "error", *options, "-an", "-c:v", "copy", str(rotated)], check=True)
    out = tmp_path / "evidence"
    doc = analyze(rotated, out, ocr="off", budget=2, save_frames=True)
    assert doc["source"]["width"] == 540
    assert doc["rotation_degrees"] in (90, 270)
    assert doc["audio"] is None
    for sample in doc["samples"]:
        with Image.open(out / sample["image"]) as frame:
            assert frame.size == (540, 960)
    with pytest.raises(ValueError, match="audio track"):
        analyze(rotated, tmp_path / "bad", ocr="off", words=tmp_path / "x")
    assert not (tmp_path / "bad").exists()


def test_real_ocr_moving_label(demo, tmp_path):
    if "eng" not in (screen.languages("auto") or ""):
        pytest.skip("Install Tesseract English data for the OCR integration test")
    out = tmp_path / "local"
    report = analyze(demo, out, ocr="eng", budget=14, include_text=True)
    assert "demo@example.com" not in (out / "analysis.json").read_text().lower()
    for lo, hi, y in [(8, 15, 130), (15, 22, 295)]:
        boxes = [
            flag["box"]
            for sample in report["samples"]
            if lo <= sample["frame"] < hi
            for flag in sample["ocr"]["privacy_candidates"]
            if flag["category"] == "email"
        ]
        assert any(box["y"] <= y < box["y"] + box["height"] for box in boxes)


def test_no_ocr_fallback(monkeypatch):
    monkeypatch.setattr(screen.shutil, "which", lambda _: None)
    assert screen.languages("auto") is None
    with pytest.raises(ValueError, match="Tesseract"):
        screen.languages("eng+fas")


def test_timing_and_pixel_mapping():
    geo = geometry({"width": 1080, "height": 1920, "side_data_list": [{"rotation": -90}]})
    assert geo == Geometry(1920, 1080, 270)
    assert geo.project((-1, 0, 9, 10), (10, 10)) == {"x": 0, "y": 0, "width": 1536, "height": 1080}
    assert geo.project((9, 9, 3, 3), (10, 10)) == {"x": 1728, "y": 972, "width": 192, "height": 108}
    with pytest.raises(ValueError, match="rotations"):
        geometry({"tags": {"rotate": "45"}})
    pcm = np.ones(RATE, dtype="<i2") * 1000
    pcm[12000:24000] = 0
    result = gaps(pcm)
    assert {g["kind"] for g in result} == {"digital_silence", "quiet"}
    assert (result[0]["start_frame"], result[0]["end_frame"]) == (7, 15)


@pytest.mark.parametrize("count,budget", [(1, 2), (2, 2), (3, 128), (65, 12), (30000, 128)])
def test_sampling_bounds(count, budget):
    ids = list(select_frames(count, [], budget))
    assert len(ids) == min(count, budget)
    assert ids == sorted(set(ids))
    assert ids[0] == 0 and ids[-1] == count - 1


def test_network_and_text_policy():
    labels = [
        Token(t, x, 40, 60, 10, 0.88)
        for t, x in [("FictionalName", 100), ("Connected", 180), ("Airplane", 260), ("mode", 335)]
    ]
    labels.append(Token("Status", 10, 95, 52, 10, 0.95))
    geo = Geometry(900, 240)
    for raw in [False, True]:
        result = observations(labels, (450, 120), geo, raw)
        assert "FictionalName" not in json.dumps(result)
        assert ("Status" in json.dumps(result)) == raw
        flag = result["privacy_candidates"][0]
        assert flag["category"] == "network_panel"
        assert flag["box"]["x"] <= 200 and flag["box"]["x"] + flag["box"]["width"] >= 320


@pytest.mark.parametrize("label", ["Password", "SSID", "رمز", "+15555550199", "a@example.org"])
def test_private_labels(label):
    tokens = [Token(label, 4, 0, 25, 9, 0.9), Token("secret", 35, 2, 30, 10, 0.8)]
    doc = observations(tokens, (80, 20), Geometry(80, 20), True)
    assert doc["privacy_candidates"]
    assert "secret" not in json.dumps(doc)


def test_repeated_camera_needs_stability():
    def frame(n, left):
        box = {"x": left, "y": 15, "width": 100, "height": 100}
        return {"frame": n, "faces": [{"corner": "top_left", "inset": box}]}

    assert not camera_candidates([frame(0, 10), frame(1, 10)])
    assert not camera_candidates([frame(0, 10), frame(50, 150)])
    assert camera_candidates([frame(0, 10), frame(50, 12)])[0]["sample_support"] == 1


def test_invalid_settings(demo, tmp_path):
    for args in (["--max-frames", "129"], ["--model-dir", str(tmp_path)]):
        assert main(["analyze", str(demo), "-o", str(tmp_path / "out"), *args]) == 1
        assert not (tmp_path / "out").exists()


def test_local_transcript_timing(demo, tmp_path, monkeypatch):
    from roshcut.timeline import Word
    from roshcut.vision import audio

    model = tmp_path / "model"
    model.mkdir()
    (model / "model.bin").touch()
    with pytest.raises(ValueError, match="tokenizer"):
        analyze(demo, tmp_path / "result", ocr="off", model_dir=model)
    (model / "tokenizer.json").touch()

    def transcribe(path, folder):
        assert path.stat().st_size > 0 and folder == str(model.resolve())
        return [Word("sample", 0.3, 1.1)]

    monkeypatch.setattr(audio, "transcribe", transcribe)
    report = analyze(
        demo, tmp_path / "result", budget=2, ocr="off", model_dir=model, include_text=True
    )
    assert report["audio"]["transcript"] == "local_model"
    word = report["audio"]["words"][0]
    assert (word["text"], word["start_frame"], word["end_frame"]) == ("sample", 9, 33)


def test_failed_screen_read_cleans_up(demo, tmp_path, monkeypatch):
    from roshcut.vision import analyze as pipeline

    def fail(*args):
        raise RuntimeError("OCR failed")

    monkeypatch.setattr(pipeline, "languages", lambda _: "eng")
    monkeypatch.setattr(pipeline, "read_screen", fail)
    with pytest.raises(RuntimeError, match="OCR failed"):
        analyze(demo, tmp_path / "report", budget=2, save_frames=True)
    assert not list(tmp_path.iterdir())


def test_decimal_word_boundaries(tmp_path, monkeypatch):
    from roshcut.vision import audio

    pcm = np.zeros(34 * RATE, dtype="<i2")
    monkeypatch.setattr(audio.media, "extract", lambda *_: pcm)
    words = tmp_path / "words.json"
    words.write_text('[{"text":"example","start":4.1,"end":32.7}]')
    result = audio.analyze_audio(tmp_path / "example.mp4", tmp_path, words, None, False)
    word = result["words"][0]
    assert (word["start_frame"], word["end_frame"]) == (123, 981)


def test_desktop_report_to_offline_draft(demo, tmp_path, monkeypatch):
    """Reuse the generated video and a known observation independently of OCR availability."""
    from roshcut.planning import load_plan

    label = Token("demo@example.com", 90, 130, 430, 42, 0.94)
    monkeypatch.setattr("roshcut.vision.analyze.languages", lambda _: "eng")
    monkeypatch.setattr("roshcut.vision.analyze.read_screen", lambda *_: ([label], (960, 540)))
    out = tmp_path / "report"
    analyze(demo, out, budget=14)
    draft = tmp_path / "result.plan.json"
    assert (
        main(
            [
                "provider",
                "propose",
                str(out / "analysis.json"),
                "--frame",
                "8",
                "--stop",
                "15",
                "-o",
                str(draft),
            ]
        )
        == 0
    )
    plan = load_plan(draft)
    assert plan.source.frames == 60 and plan.source.width == 960
    assert len(plan.actions) == 1 and plan.actions[0].type == "blur"
    assert plan.actions[0].target == plan.regions[0].id
    assert "demo@example.com" not in draft.read_text()


def test_analyzer_report_can_drive_offline_director(demo, tmp_path):
    from roshcut.planning import load_plan

    directory = tmp_path / "source.roshcut"
    analyze(demo, directory, budget=14, ocr="off")
    dest = tmp_path / "draft.roshcut"
    assert main(["director", str(directory / "analysis.json"), "-o", str(dest)]) == 0
    plan = load_plan(dest / "draft.plan.json")
    assert plan.source.frames == 60 and plan.layout.type == "screen_with_facecam"
    assert all(a.type != "cut" for a in plan.actions)
    trace = json.loads((dest / "director.json").read_text())
    assert trace["review_required"] and not trace["overview"]["ocr_on_all_samples"]
    words = tmp_path / "words.json"
    words.write_text('[{"text":"Desktop","start":0.1,"end":0.7}]')
    result = tmp_path / "render.roshcut"
    assert (
        main(
            [
                "render",
                str(demo),
                "--plan",
                str(dest / "draft.plan.json"),
                "--words",
                str(words),
                "-o",
                str(result),
            ]
        )
        == 0
    )
    assert (result / "video.mp4").stat().st_size > 0
    assert json.loads((result / "render.json").read_text())["schedule"] == json.loads(
        (dest / "inspection.json").read_text()
    )
