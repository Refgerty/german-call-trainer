"""The recording must sound like the call did: both voices, at the right moment, without holes or jumps."""

import numpy as np

from bench.tape import AGENT, CALLER, RATE, Tape

FRAME = np.full(RATE // 50, 1000, np.int16)
STEP = len(FRAME) / RATE


def _talk(tape, side, start, frames, late=0.0):
    for number in range(frames):
        tape.add(side, start + number * STEP + late * (number % 2), FRAME)


def test_nothing_recorded_is_an_empty_tape():
    assert len(Tape().sound()) == 0


def test_the_first_sound_starts_the_tape():
    tape = Tape()
    _talk(tape, CALLER, 100.0, 5)
    assert len(tape.sound()) == 5 * len(FRAME)
    assert tape.at(100.5) == 0.5


def test_frames_that_arrive_a_little_late_leave_no_holes():
    tape = Tape()
    _talk(tape, AGENT, 0.0, 50, late=0.03)
    assert (tape.sound() == 1000).all()


def test_a_real_pause_stays_as_long_as_it_was():
    tape = Tape()
    _talk(tape, AGENT, 0.0, 10)
    _talk(tape, AGENT, 2.0, 10)
    sound = tape.sound()
    assert len(sound) == round((2.0 + 10 * STEP) * RATE)
    assert not sound[RATE : 2 * RATE - 1].any()


def test_two_voices_at_once_are_added_and_never_wrap_around():
    tape = Tape()
    loud = np.full(RATE // 50, 30000, np.int16)
    tape.add(CALLER, 0.0, loud)
    tape.add(AGENT, 0.0, loud)
    assert tape.sound().max() == np.iinfo(np.int16).max
    assert tape.sound().min() > 0


def test_a_sound_from_before_the_start_does_not_break_the_tape():
    tape = Tape()
    tape.add(CALLER, 10.0, FRAME)
    tape.add(AGENT, 9.99, FRAME)
    assert len(tape.sound()) == len(FRAME)
