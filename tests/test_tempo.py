import numpy as np
import pytest

pytest.importorskip("av")

from anruf_trainer.tempo import Slower

RATE = 24000


def tone(seconds, hertz=200):
    time = np.arange(int(RATE * seconds)) / RATE
    return (np.sin(2 * np.pi * hertz * time) * 8000).astype(np.int16)


def stretched(samples, tempo, piece=960):
    slower = Slower(RATE, tempo)
    pieces = [slower.feed(samples[i : i + piece]) for i in range(0, len(samples), piece)]
    return np.concatenate([*pieces, slower.close()])


def test_slower_speech_takes_longer():
    assert len(stretched(tone(2), 0.8)) / RATE == pytest.approx(2.5, abs=0.08)


def test_the_pitch_stays_the_same():
    slow = stretched(tone(2), 0.8)
    spectrum = np.abs(np.fft.rfft(slow[RATE // 2 : RATE // 2 + RATE]))
    assert spectrum.argmax() == pytest.approx(200, abs=3)


def test_the_first_sound_does_not_wait_for_the_end():
    slower = Slower(RATE, 0.8)
    ready = sum(len(slower.feed(tone(0.04))) for _ in range(10))
    assert ready > RATE * 0.2
