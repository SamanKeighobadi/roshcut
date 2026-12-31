"""Local Tesseract data and conservative candidates for manual privacy review."""

import os
import re
import shutil
import subprocess as sp
from dataclasses import dataclass

import cv2 as cv


@dataclass(frozen=True)
class Token:
    text: str
    x: int
    y: int
    w: int
    h: int
    score: float


def languages(mode):
    if mode == "off":
        return None
    if not shutil.which("tesseract"):
        if mode == "auto":
            return None
        raise ValueError("Install Tesseract or use --ocr off")
    data = sp.check_output(["tesseract", "--list-langs"], timeout=15, text=True)
    available = set(data.splitlines()[1:])
    if mode == "auto":
        return "+".join(k for k in ("eng", "fas") if k in available) or None
    if not set(mode.split("+")) <= available:
        raise ValueError(f"Tesseract language data missing for {mode}")
    return mode


def read_screen(image, lang):
    h, w = image.shape[:2]
    factor = min(2.0, 2048 / max(h, w))
    gray = cv.cvtColor(image, cv.COLOR_BGR2GRAY)
    gray = cv.resize(gray, None, fx=factor, fy=factor, interpolation=cv.INTER_CUBIC)
    ok, encoded = cv.imencode(".png", gray, [cv.IMWRITE_PNG_COMPRESSION, 1])
    if not ok:
        raise ValueError("Unable to prepare OCR input")
    tokens = _recognize(encoded.tobytes(), lang)
    if not tokens:
        # Sparse layout can ignore a bright one-line popup on a dark desktop.
        contrast = cv.morphologyEx(
            gray, cv.MORPH_BLACKHAT, cv.getStructuringElement(cv.MORPH_RECT, (15, 15))
        )
        ok, fallback = cv.imencode(".png", contrast, [cv.IMWRITE_PNG_COMPRESSION, 1])
        if ok:
            tokens = _recognize(fallback.tobytes(), lang)
    return tokens, gray.shape[::-1]


def _recognize(png, lang):
    cmd = ["tesseract", "stdin", "stdout", "-l", lang, "--psm", "11", "-c", "tessedit_create_tsv=1"]
    result = sp.run(
        cmd,
        input=png,
        env={**os.environ, "OMP_THREAD_LIMIT": "1"},
        capture_output=True,
        timeout=40,
        check=True,
    )
    if not result.stdout.startswith(b"level\t"):
        raise ValueError("Tesseract did not produce TSV output")
    tokens = []
    for line in result.stdout.decode("utf-8").splitlines()[1:]:
        fields = line.split("\t", 11)
        if len(fields) != 12 or fields[0] != "5" or not fields[-1].strip():
            continue
        x, y, w, h = map(int, fields[6:10])
        if w and h:
            tokens.append(Token(fields[-1], x, y, w, h, round(float(fields[10]) / 100, 3)))
    return tokens


EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
PHONE = re.compile(r"\+?\d[\d() .-]{7,}\d")
FIELD = re.compile(
    r"\b(ssid|wi-?fi|password|passcode|api[ _-]?key|token|رمز|گذرواژه)\b", re.IGNORECASE
)


def observations(tokens, size, geo, include_text=False):
    """Keep raw text in memory only unless explicitly requested. Mask flagged rows."""
    private = []
    suppressed = set()
    for token in tokens:
        text = token.text
        if not (
            EMAIL.search(text)
            or FIELD.search(text)
            or PHONE.fullmatch(text)
            or re.fullmatch("airplane", text, re.IGNORECASE)
            or ("@" in text and len(text) > 3 and any(c.isalnum() for c in text))
        ):
            continue
        row = [
            j
            for j, t in enumerate(tokens)
            if abs(t.y + t.h / 2 - token.y - token.h / 2) <= max(t.h, token.h) * 0.65
            and t.h <= max(token.h * 2, 8)
        ]
        if text.lower() == "airplane":
            if not any(tokens[j].text.lower() == "mode" for j in row):
                continue
            # The first column of desktop quick settings can expose an SSID.
            left = [
                tokens[j]
                for j in row
                if tokens[j].x < token.x and token.x - tokens[j].x < 28 * token.h
            ]
            if not left:
                continue
            kind = "network_panel"
            x = max(0, min(t.x for t in left) - 3 * token.h)
            right = token.x
        else:
            kind = "email" if "@" in text else "phone" if PHONE.fullmatch(text) else "private_field"
            x = min(tokens[j].x for j in row) - token.h
            right = max(tokens[j].x + tokens[j].w for j in row) + token.h
        suppressed.update(row)
        top = min(tokens[j].y for j in row) - token.h
        bottom = max(tokens[j].y + tokens[j].h for j in row) + token.h
        box = geo.project((x, top, right - x, bottom - top), size)
        if not any(p["box"] == box and p["category"] == kind for p in private):
            private.append({"category": kind, "box": box, "ocr_score": token.score})
    lines = []
    for i, t in enumerate(tokens[:256]):
        entry = {"box": geo.project((t.x, t.y, t.w, t.h), size), "ocr_score": t.score}
        if include_text and i not in suppressed:
            entry["text"] = t.text
        lines.append(entry)
    return {"tokens": lines, "truncated": len(tokens) > len(lines), "privacy_candidates": private}
