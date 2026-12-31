import json
import subprocess as sp

import numpy as np
from PIL import Image

from roshcut.captions import Captions
from roshcut.cli import main
from roshcut.media import inspect
from roshcut.timeline import Word


def test_highlight_moves_right_to_left():
    captions = Captions([Word("سلام", 0, 0.5), Word("دنیا", 0.5, 1)], 540, None)
    centers = []
    for t in (0.25, 0.75):
        frame = Image.new("RGB", (540, 960))
        captions.paint(frame, t)
        yellow = (np.array(frame) == [255, 218, 68]).all(axis=-1)
        centers.append(np.where(yellow)[1].mean())
    assert centers[0] > centers[1]


def test_short_clip(tmp_path):
    src = tmp_path / "in clip.mkv"
    sp.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=320x180:r=24:d=2",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=250:sample_rate=48000:duration=2",
            "-af",
            "volume=enable='between(t,0.5,1.5)':volume=0",
            "-c:v",
            "libx264",
            "-c:a",
            "pcm_s16le",
            str(src),
        ],
        check=True,
    )
    words = tmp_path / "words.json"
    words.write_text(
        '[{"text":"سلام","start":0,"end":0.4},{"text":"دنیا","start":1.6,"end":2}]',
        encoding="utf-8",
    )
    out = tmp_path / "out"
    args = [str(src), "-o", str(out), "--words", str(words), "--width", "540"]
    assert main(args) == 0
    assert main(args) == 1
    video, audio = inspect(out / "video.mp4")
    assert (video["width"], video["height"], video["codec_name"]) == (540, 960, "h264")
    assert audio["codec_name"] == "aac"
    timeline = json.loads((out / "timeline.json").read_text())
    assert len(timeline["spans"]) == 2
    assert 1.1 < timeline["duration"] < 1.3
    assert abs(float(video["duration"]) - float(audio["duration"])) < 1 / 30
    assert "دنیا" in (out / "captions.srt").read_text(encoding="utf-8")
