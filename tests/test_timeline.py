import numpy as np
import pytest

from roshcut.captions import load_words, srt
from roshcut.timeline import RATE, SPF, Span, Word, cut_pcm, plan, remap


def speech():
    x = np.full(3 * RATE, 1000, dtype="<i2")
    x[RATE : 2 * RATE] = 0
    return x


def test_trim_and_remap(tmp_path):
    pcm = speech()
    spans = plan(pcm, [])
    assert spans == [Span(0, 33, 0), Span(57, 90, 33)]
    words = remap([Word("سلام", 0.2, 0.7), Word("خوبی؟", 2.2, 2.7)], spans)
    assert words[1].start == pytest.approx(1.4)
    assert srt([words]).endswith("00:00:00,200 --> 00:00:01,900\nسلام خوبی؟\n\n")
    p = tmp_path / "out.raw"
    cut_pcm(pcm, spans, p)
    assert p.stat().st_size == 66 * SPF * 2


def test_word_protection_and_no_cuts():
    assert plan(speech(), [Word("آرام", 0.9, 2.1)]) == [Span(0, 90, 0)]
    assert plan(speech(), [], minimum=None) == [Span(0, 90, 0)]


def test_edge_pauses_and_silent_input():
    x = np.zeros(3 * RATE, dtype="<i2")
    assert plan(x, []) == [Span(0, 90, 0)]
    x[RATE : 2 * RATE] = 1000
    assert plan(x, []) == [Span(27, 63, 0)]


@pytest.mark.parametrize(
    "data",
    [
        "{}",
        '[{"text":"x","start":1,"end":0}]',
        '[{"text":"a","start":0,"end":1},{"text":"b","start":0.5,"end":2}]',
    ],
)
def test_bad_words(data, tmp_path):
    p = tmp_path / "bad.json"
    p.write_text(data)
    with pytest.raises((TypeError, ValueError)):
        load_words(p)
