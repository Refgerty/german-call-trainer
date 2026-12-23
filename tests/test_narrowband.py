import numpy as np
import pytest

pytest.importorskip("av")

from bench.narrowband import _alaw, _at, _band, through_a_phone

RATE = 24000
SECONDS = np.arange(RATE) / RATE


def tone(hertz, size=8000):
    return size * np.sin(2 * np.pi * hertz * SECONDS)


def power(samples, low, high):
    spectrum, hertz = np.abs(np.fft.rfft(samples)) ** 2, np.fft.rfftfreq(len(samples), 1 / RATE)
    return spectrum[(hertz >= low) & (hertz < high)].sum()


def test_only_the_middle_of_the_voice_gets_through():
    heard = _band(tone(100) + tone(1000) + tone(6000), RATE)
    assert power(heard, 900, 1100) > 1000 * power(heard, 5000, 7000)
    assert power(heard, 900, 1100) > 100 * power(heard, 50, 150)


def test_changing_the_rate_keeps_a_tone():
    there_and_back = _at(_at(tone(1000), RATE, 8000), 8000, RATE)
    assert np.allclose(there_and_back, tone(1000), atol=1.0)


def test_a_law_costs_a_little():
    assert 0 < np.abs(_alaw(tone(1000)) - tone(1000)).max() < 400


def test_a_call_keeps_the_length_and_the_words_in_place():
    words = (tone(700) * (np.sin(2 * np.pi * 3 * SECONDS) > 0)).astype(np.int16)
    heard = through_a_phone(words, RATE)
    assert heard.dtype == np.int16 and len(heard) == len(words)
    loud = lambda s: np.abs(s.astype(float)).reshape(-1, RATE // 50).mean(axis=1) > 1500
    assert (loud(words) == loud(heard)).mean() > 0.9
