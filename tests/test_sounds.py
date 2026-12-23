import numpy as np

from anruf_trainer.sounds import ringing, speech_start

RATE = 24000


def speech(seconds, level=3000):
    time = np.arange(int(RATE * seconds)) / RATE
    return (np.sin(2 * np.pi * 200 * time) * level).astype(np.int16)


def silence(seconds):
    return np.zeros(int(RATE * seconds), np.int16)


def test_the_quiet_start_is_found_and_a_little_of_it_is_kept():
    start = speech_start(np.concatenate([silence(0.42), speech(0.3)]), RATE)
    assert 0.36 <= start / RATE <= 0.40


def test_speech_that_starts_at_once_is_not_cut():
    assert speech_start(speech(0.2), RATE) == 0


def test_the_click_at_the_beginning_is_not_speech():
    click = np.full(22, 9000, np.int16)
    start = speech_start(np.concatenate([click, silence(0.42), speech(0.3)]), RATE)
    assert 0.36 <= start / RATE <= 0.40


def test_a_quiet_piece_has_no_start():
    assert speech_start(silence(0.2), RATE) is None
    assert speech_start(np.zeros(5, np.int16), RATE) is None


def test_the_phone_rings_once_and_then_waits():
    ring = ringing(RATE)
    assert len(ring) == int(RATE * 1.6)
    assert np.abs(ring[: RATE // 2]).max() > 1000
    assert not ring[RATE:].any()
