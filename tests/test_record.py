"""What the demo page shows must be what happened in the call: the right order, the right moments, nothing added."""

from types import SimpleNamespace

import numpy as np

from bench.line import CALLERS, HELP, LEAVES
from bench.phone import Line
from bench.record import staying, story
from bench.tape import CALLER, RATE, Tape


def _call(lines, spoken, waits):
    tape = Tape()
    tape.add(CALLER, 100.0, np.zeros(RATE // 50, np.int16))
    return SimpleNamespace(phone=SimpleNamespace(tape=tape, lines=lines), spoken=spoken, waits=waits)


def test_both_sides_are_put_in_the_order_they_were_heard():
    call = _call(
        [Line("Praxis Doktor Weber.", 102.0), Line("Wie ist Ihr Name?", 109.5)],
        [(105.0, 108.0, "Guten Tag.")],
        [("other side", "Guten Tag.", 1.5)],
    )
    assert [(part["at"], part["who"], part["text"]) for part in story(call)] == [
        (2.0, "agent", "Praxis Doktor Weber."),
        (5.0, "caller", "Guten Tag."),
        (9.5, "agent", "Wie ist Ihr Name?"),
    ]


def test_the_wait_stands_at_the_sentence_that_was_answered():
    call = _call([Line("Ja?", 101.0)], [(103.0, 104.0, "Hallo.")], [("other side", "Hallo.", 1.234)])
    assert [part.get("wait") for part in story(call)] == [None, 1.23]


def test_a_sentence_without_an_answer_says_so_and_is_not_dropped():
    call = _call([], [(103.0, 104.0, "Hallo.")], [("other side", "Hallo.", None)])
    assert story(call) == [{"at": 3.0, "until": 4.0, "who": "caller", "text": "Hallo.", "wait": None}]


def test_lines_without_words_are_left_out():
    assert story(_call([Line("  ", 101.0)], [], [])) == []


def test_a_caller_who_stays_leaves_later_but_still_asks_for_help():
    doctor = CALLERS[0]
    assert staying(doctor, 9).asides == {2: HELP, 9: LEAVES}
    assert doctor.asides == {2: HELP, 5: LEAVES}
