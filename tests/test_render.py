"""Frame and sample checks using a local source and the actual H.264 and AAC output."""

import hashlib
import json
import subprocess as sp

import numpy as np
import pytest
from PIL import Image, ImageDraw

from roshcut import media
from roshcut.cli import main
from roshcut.planning import inspect_plan, load_plan, parse_plan
from roshcut.planning.composite import Compositor, viewport
from roshcut.planning.executor import execute
from roshcut.planning.mix import prepare
from roshcut.planning.schema import Mute, Output, SoundEffect
from roshcut.planning.subtitles import Subtitles, label
from roshcut.timeline import SPF, Span, Word


@pytest.fixture
def document():
    return {
        "version": "1.0",
        "source": {"id": "fixture", "width": 320, "height": 180, "frames": 90, "fps": 30},
        "output": {"width": 540, "height": 960, "captions": "plain", "clean_audio": False},
        "layout": {"type": "screen_with_facecam", "screen": "screen", "facecam": "cam"},
        "regions": [
            {"id": "screen", "x": 0, "y": 0, "width": 320, "height": 180},
            {"id": "cam", "x": 120, "y": 50, "width": 80, "height": 80},
        ],
        "actions": [
            {"type": "cut", "id": "head", "start_frame": 0, "end_frame": 3},
            {"type": "cut", "id": "join", "start_frame": 30, "end_frame": 39},
            {"type": "cut", "id": "tail", "start_frame": 87, "end_frame": 90},
            {
                "type": "title",
                "id": "heading",
                "start_frame": 3,
                "end_frame": 12,
                "text": "First step",
            },
            {
                "type": "caption",
                "id": "override",
                "start_frame": 24,
                "end_frame": 45,
                "text": "Correct",
            },
            {"type": "blur", "id": "mask", "start_frame": 18, "end_frame": 54, "target": "cam"},
            {
                "type": "zoom",
                "id": "focus",
                "start_frame": 21,
                "end_frame": 51,
                "target": "cam",
                "scale": 2,
            },
            {
                "type": "highlight",
                "id": "ring",
                "start_frame": 27,
                "end_frame": 42,
                "target": "cam",
            },
            {"type": "mute", "id": "silence", "start_frame": 15, "end_frame": 45},
            {"type": "sfx", "id": "muted", "start_frame": 22, "end_frame": 29, "effect": "thump"},
            {
                "type": "sfx",
                "id": "cue",
                "start_frame": 60,
                "end_frame": 66,
                "effect": "whoosh",
                "gain_db": -3,
            },
            {"type": "title", "id": "gone", "start_frame": 30, "end_frame": 39, "text": "Removed"},
        ],
    }


def squares():
    im = Image.new("RGB", (320, 180), "#121212")
    d = ImageDraw.Draw(im)
    for x in range(120, 200, 8):
        d.rectangle((x, 50, x + 3, 129), fill="white")
    return im


@pytest.fixture(scope="module")
def source(tmp_path_factory):
    path = tmp_path_factory.mktemp("video") / "desktop clip.mkv"
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        "320x180",
        "-r",
        "30",
        "-i",
        "pipe:0",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=250:sample_rate=48000:duration=3",
        "-c:v",
        "ffv1",
        "-c:a",
        "pcm_s16le",
        str(path),
    ]
    with sp.Popen(cmd, stdin=sp.PIPE) as writer:
        for i in range(90):
            image = squares()
            ImageDraw.Draw(image).rectangle((0, 0, 85, 179), fill="red" if i < 30 else "blue")
            writer.stdin.write(image.tobytes())
    assert writer.returncode == 0
    return path


def test_execute_all_actions_and_final_media(source, document, tmp_path):
    plan_file = tmp_path / "edit.plan.json"
    plan_file.write_text(json.dumps(document))
    words = tmp_path / "input.words.json"
    words.write_text(json.dumps([{"text": "Wrong", "start": 0.8, "end": 1.5}]))
    out = tmp_path / "result"
    args = [
        "render",
        str(source),
        "--plan",
        str(plan_file),
        "-o",
        str(out),
        "--source-id",
        "fixture",
        "--words",
        str(words),
        "--source-sha256",
        hashlib.sha256(source.read_bytes()).hexdigest(),
    ]
    assert main(args) == 0
    assert main(args) == 1
    assert out.stat().st_mode & 0o077 == 0
    doc = json.loads((out / "render.json").read_text())
    plan = load_plan(plan_file)
    assert plan == load_plan(out / "executed.plan.json")
    assert doc["review_required"] and doc["schedule"] == inspect_plan(plan)
    assert doc["schedule"]["fully_cut"] == ["gone"]
    assert doc["decoded_frames"] == 90
    assert (out / "captions.srt").read_text().strip() == "1\n00:00:00,700 --> 00:00:01,100\nCorrect"
    movie = out / "video.mp4"
    video, audio = media.inspect(movie)
    assert (video["codec_name"], video["width"], video["height"], video["nb_frames"]) == (
        "h264",
        540,
        960,
        "75",
    )
    assert audio["codec_name"] == "aac" and abs(float(audio["duration"]) - 2.5) < 1 / 30
    pcm = np.frombuffer(
        sp.check_output([*media.FF, "-i", str(movie), "-vn", *media.PCM, "pipe:1"]), "<i2"
    ).astype(float)
    assert pcm[14 * SPF : 31 * SPF].std() < 3
    assert pcm[48 * SPF : 54 * SPF].std() > pcm[55 * SPF : 64 * SPF].std() * 1.4
    indices = [0, 8, 9, 14, 15, 20, 21, 24, 26, 27, 29, 30, 32, 33, 41, 42, 74]
    expr = "+".join(f"eq(n\\,{n})" for n in indices)
    raw = sp.check_output(
        [
            *media.FF,
            "-i",
            str(movie),
            "-vf",
            "select=" + expr,
            "-fps_mode",
            "passthrough",
            "-pix_fmt",
            "rgb24",
            "-f",
            "rawvideo",
            "pipe:1",
        ]
    )
    frames = dict(zip(indices, np.frombuffer(raw, "u1").reshape(-1, 960, 540, 3), strict=True))
    for n in (0, 8):
        assert frames[n][20:143].max() > 235
    assert frames[9][20:143].max() < 180
    for n in (20, 33):
        assert frames[n][710:820].max() < 170
    for n in (21, 32):
        assert frames[n][710:820].max() > 235
    for n in (14, 42):
        assert frames[n][570:610, 240:300].std() > 75
        assert frames[n][280:320, 240:300].std() > 75
    for n in (15, 24, 29, 41):
        assert frames[n][570:610, 240:300].std() < 15
        assert frames[n][280:320, 240:300].std() < 15
    # The 30..39 cut changes the side stripe on consecutive output frames.
    assert frames[26][300, 20, 0] > 200 and frames[27][300, 20, 2] > 200
    for n in (24, 29):
        patch = frames[n][160:450]
        assert (
            (patch[:, :, 0] > 200) & (patch[:, :, 1] > 165) & (patch[:, :, 2] < 120)
        ).sum() > 200
    for n in (21, 30):
        patch = frames[n][160:450]
        assert ((patch[:, :, 0] > 200) & (patch[:, :, 1] > 165) & (patch[:, :, 2] < 120)).sum() < 10


@pytest.mark.parametrize("shape", ["circle", "rectangle"])
def test_mask_precedes_both_copies_and_crop(document, shape):
    document["layout"]["shape"] = shape
    plan = parse_plan(json.dumps(document))
    mask = next(a for a in plan.actions if a.type == "blur")
    zoom = next(a for a in plan.actions if a.type == "zoom")
    comp = Compositor(plan, [(mask, 1, 7), (zoom, 0, 10)], None, None, np.zeros(10))
    for n in (0, 1, 5, 6, 7):
        frame = np.asarray(comp.paint(squares(), n))
        for center in (304, 591):
            patch = frame[center - 20 : center + 20, 230:310]
            assert (patch.std() < 12) if 1 <= n < 7 else (patch.std() > 70)
    box = viewport((0, 0, 320, 180), (540, 960), None, None, 0)
    assert box == (109.375, 0, 210.625, 180)
    assert viewport((0, 0, 320, 180), (320, 180), (zoom, 0, 12), plan.regions[1], 6) == (
        80,
        45,
        240,
        135,
    )


@pytest.mark.parametrize("name", ["click", "pop", "whoosh", "thump"])
def test_audio_boundaries_and_last_mute(name, tmp_path):
    cue = SoundEffect(id="a", type="sfx", effect=name, start_frame=2, end_frame=4)
    mute = Mute(id="m", type="mute", start_frame=3, end_frame=6)
    path, _ = prepare(tmp_path, None, [Span(0, 8, 0)], 8, [(cue, 2, 4), (mute, 3, 6)], False)
    data = np.fromfile(path, dtype="<i2")
    assert len(data) == 8 * SPF
    assert not data[: 2 * SPF].any() and not data[3 * SPF :].any()
    assert data[2 * SPF : 3 * SPF].any()


def test_override_splits_word_and_plain_mode(document):
    plan = parse_plan(json.dumps(document))
    action = next(a for a in plan.actions if a.type == "caption")
    for mode in ("word", "plain"):
        track = Subtitles(
            [Word("سلام", 0, 2)],
            [Span(0, 60, 0)],
            [(action, 15, 45)],
            Output(width=540, height=960, captions=mode),
            None,
        )
        assert [g[0].text for g in track.groups] == ["سلام", "Correct", "سلام"]
        assert track.groups[-1][0].start == 1.5 and track.groups[0][-1].end == 0.5
        image = Image.new("RGB", (540, 960))
        track.paint(image, 14, 500)
        assert bool(np.all(np.asarray(image) == [255, 218, 68], axis=-1).any()) == (mode == "word")


@pytest.mark.parametrize("field", ["width", "frames", "source_id", "hash", "words"])
def test_binding_and_cleanup(source, document, tmp_path, field):
    options = {}
    if field in ("width", "frames"):
        document["source"][field] += 2
    if field == "source_id":
        options["source_id"] = "another"
    if field == "hash":
        options["source_sha256"] = "0" * 64
    if field == "words":
        document["actions"] = []
    file = tmp_path / "edit.json"
    file.write_text(json.dumps(document))
    with pytest.raises(ValueError):
        execute(source, file, tmp_path / "bad", **options)
    assert list(tmp_path.iterdir()) == [file]


def test_portrait_crop_video_only_and_wrong_duration(source, document, tmp_path):
    silent = tmp_path / "silent.mkv"
    sp.run(
        [*media.FF, "-i", str(source), "-an", "-c:v", "copy", "-frames:v", "6", str(silent)],
        check=True,
    )
    file = tmp_path / "edit.json"
    document.pop("layout")
    document["output"]["captions"] = "off"
    document["actions"] = []
    document["source"]["frames"] = 6
    file.write_text(json.dumps(document))
    out = tmp_path / "result"
    assert not execute(silent, file, out)["source_audio"]
    assert not (out / "captions.srt").exists()
    assert media.inspect(out / "video.mp4")[0]["nb_frames"] == "6"
    for wrong in (4, 8):
        document["source"]["frames"] = wrong
        file.write_text(json.dumps(document))
        with pytest.raises(ValueError, match="Video"):
            execute(silent, file, tmp_path / "bad")
        assert not (tmp_path / "bad").exists()


def test_unreachable_screen_target(document):
    document["regions"][0]["width"] = 90
    plan = parse_plan(json.dumps(document))
    zoom = next(a for a in plan.actions if a.type == "zoom")
    with pytest.raises(ValueError, match="outside the screen"):
        Compositor(plan, [(zoom, 0, 9)], None, None, np.zeros(10))


def test_centered_multiline_tutorial_title():
    # Pillow may return fractional bounds for lines of unequal width.
    layer = label("Offline speech recognition", 1080, 223, None)
    assert layer.getbbox() and layer.width <= 955 and layer.height <= 227


def test_unreadable_title_is_rejected(document):
    document["actions"] = [
        {"type": "title", "id": "title", "text": "W" * 240, "start_frame": 2, "end_frame": 5}
    ]
    plan = parse_plan(json.dumps(document))
    comp = Compositor(plan, [(plan.actions[0], 2, 5)], None, None, np.zeros(90))
    with pytest.raises(ValueError, match="will not fit"):
        comp.paint(squares(), 3)


def test_zoomed_popup_needs_a_transition_mask(document):
    # A label starts below its resting position while a panel slides upward.
    document["regions"].append({"id": "moving", "x": 120, "y": 110, "width": 80, "height": 65})
    document["actions"].append(
        {"id": "enter", "type": "blur", "target": "moving", "start_frame": 2, "end_frame": 5}
    )
    plan = parse_plan(json.dumps(document))
    zoom = next(a for a in plan.actions if a.type == "zoom")
    moving = plan.actions[-1]
    src = Image.new("RGB", (320, 180), "black")
    for x in range(120, 200, 8):
        ImageDraw.Draw(src).rectangle((x, 130, x + 3, 155), fill="white")
    comp = Compositor(plan, [(zoom, 0, 8), (moving, 2, 5)], None, None, np.zeros(8))
    # Compare identical zoom phases with and without the extra blur.
    for n in (2, 5):
        im = np.asarray(comp.paint(src.copy(), n))
        patch = im[425:445, 240:300]
        assert (patch.std() < 12) if n == 2 else (patch.std() > 65)
