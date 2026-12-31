"""Create private local evidence without calling an AI provider."""

import json
import tempfile
from pathlib import Path

import cv2 as cv
from PIL import Image

from .. import media
from ..planning.schema import Source
from ..timeline import FPS
from .audio import analyze_audio
from .faces import FaceDetector, camera_candidates
from .frames import decode, geometry, scan, select_frames
from .screen import languages, observations, read_screen


def analyze(
    source: Path,
    output: Path,
    *,
    source_id="clip",
    budget=32,
    ocr="auto",
    words=None,
    model_dir=None,
    include_text=False,
    save_frames=False,
):
    if not 2 <= budget <= 128:
        raise ValueError("Frame budget must be between 2 and 128")
    if words and model_dir:
        raise ValueError("Choose either reviewed words or a local model")
    source = source.resolve(strict=True)
    if not source.is_file():
        raise ValueError("A local video file is required")
    if output.exists() or output.is_symlink():
        raise ValueError("Output already exists. Choose a new directory")
    streams = media.inspect(source)
    video = next(
        (v for v in streams if v["codec_type"] == "video" and not v["disposition"]["attached_pic"]),
        None,
    )
    if not video:
        raise ValueError("A video track is required")
    geo = geometry(video)
    lang = languages(ocr)
    warnings = []
    if not lang:
        warnings.append("OCR disabled or unavailable. Sensitive text detection skipped.")
    elif "fas" not in lang:
        warnings.append("Persian OCR unavailable or disabled.")
    if save_frames or include_text:
        warnings.append("Private output may contain sensitive content. Review before sharing.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".roshcut-") as tmp:
        work = Path(tmp)
        stage = work / "evidence"
        stage.mkdir(mode=0o700)
        audio = None
        if any(s["codec_type"] == "audio" for s in streams):
            audio = analyze_audio(source, work, words, model_dir, include_text)
        elif words or model_dir:
            raise ValueError("Transcript alignment requires an audio track")
        decoded, events = scan(source, geo)
        count = audio["frames"] if audio else decoded
        if abs(count - decoded) > FPS // 4:
            raise ValueError("Audio and video frame counts disagree")
        usable = min(count, decoded)
        events = [e for e in events if e["frame"] < usable]
        meta = Source(id=source_id, width=geo.width, height=geo.height, frames=count, fps=FPS)
        chosen = select_frames(usable, events, budget)
        detector = FaceDetector()
        samples = []
        size = geo.scaled(1600)
        if save_frames:
            (stage / "frames").mkdir()
        with decode(source, size, chosen) as frames:
            for n, image in zip(chosen, frames, strict=True):
                item = {"frame": n, "reasons": chosen[n], "faces": detector.detect(image, geo)}
                if lang:
                    tokens, wh = read_screen(image, lang)
                    item["ocr"] = observations(tokens, wh, geo, include_text)
                if save_frames:
                    name = f"frames/{n:08d}.png"
                    Image.fromarray(cv.cvtColor(image, cv.COLOR_BGR2RGB)).save(stage / name)
                    item["image"] = name
                samples.append(item)
        candidates = camera_candidates(samples)
        sensitive = [
            sample["frame"] for sample in samples if sample.get("ocr", {}).get("privacy_candidates")
        ]
        report = {
            "version": "1.0",
            "source": meta.model_dump(),
            "rotation_degrees": geo.rotation,
            "decoded_frames": decoded,
            "analysis_size": list(size),
            "frame_budget": budget,
            "ocr_languages": lang,
            "includes_text": include_text,
            "includes_images": save_frames,
            "audio": audio,
            "events": events,
            "samples": samples,
            "camera_candidates": candidates,
            "privacy": {
                "review_required": True,
                "candidate_frames": sensitive,
                "coverage": "sampled" if lang else "unchecked",
            },
            "warnings": warnings,
        }
        (stage / "analysis.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        stage.rename(output)
    return report
