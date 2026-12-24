import json
import os

import numpy as np
import pytest

pytest.importorskip("av")
pytest.importorskip("livekit")
os.environ.setdefault("DEEPGRAM_API_KEY", "not a key")

from bench import gate
from bench.ears import Heard
from bench.patients import ANSWER, PHONE, SENTENCES
from bench.phone import RATE
from bench.words import VERSIONS, Version, ended, judged, keep, on_the_line, written_from


def heard(*curve):
    """(second, how sure, what was written down so far)"""
    return Heard(curve[-1][2], [(moment, sure) for moment, sure, _ in curve], [text for *_, text in curve])


def over(curve, end, limit=0.8, asked=ANSWER, **more):
    return ended(heard(*curve), Version(over=limit, **more), asked, end)


def test_the_turn_is_over_when_it_is_sure_enough():
    curve = [(0.1, 0.9, ""), (1.0, 0.1, "Nein"), (2.0, 0.65, "Nein."), (2.6, 0.85, "Nein.")]
    assert over(curve, 1.5, 0.6) == (0.5, False)
    assert over(curve, 1.5, 0.8) == (1.1, False)


def test_being_sure_while_the_caller_still_speaks_is_too_early():
    assert over([(1.0, 0.7, "Nein"), (3.0, 0.9, "Nein, danke")], 2.8, 0.6) == (0.0, True)
    assert over([(2.7, 0.9, "Nein, danke")], 2.8, 0.6) == (0.0, False)


def test_never_being_sure_costs_the_whole_timeout():
    assert over([(1.0, 0.2, "Nein")], 1.5) == (3.0, False)


GROUPS = [(1.5, 0.3, "null drei null"), (2.0, 0.9, "null drei null"), (3.0, 0.2, "null drei null zwei drei eins zwei fünf"),
          (3.6, 0.9, "null drei null zwei drei eins zwei fünf"), (5.0, 0.3, "null drei null zwei drei eins zwei fünf vier acht sieben"),
          (5.5, 0.9, "null drei null zwei drei eins zwei fünf vier acht sieben")]  # fmt: skip


def test_somebody_in_the_middle_of_a_number_is_not_interrupted():
    assert over(GROUPS, 4.9, asked=PHONE) == (0.0, True)
    assert over(GROUPS, 4.9, asked=PHONE, numbers=True) == (0.6, False)
    assert over(GROUPS, 4.9, asked=ANSWER, numbers=True) == (0.0, True)


def test_somebody_who_stops_in_the_middle_of_a_number_is_answered_after_two_seconds():
    stopped = [(1.5, 0.3, "null drei null"), (2.0, 0.9, "null drei null"), (3.4, 0.95, "null drei null"), (3.6, 0.95, "null drei null")]
    assert over(stopped, 1.4, asked=PHONE, numbers=True) == (2.2, False)


def test_a_line_is_open_before_and_after_the_words():
    voice = (8000 * np.sin(np.arange(RATE) / 10)).astype(np.int16)
    clean, noisy = on_the_line(voice, None), on_the_line(voice, 10.0)
    assert len(clean) == len(noisy) == 3 * 16000
    assert not clean[:7000].any() and np.abs(noisy[1000:7000]).mean() > 50


def test_only_waiting_differs_so_one_recognition_is_enough():
    assert list(written_from("today")) == ["today", "answers sooner", "waits for numbers"]
    assert list(written_from("nova")) == ["nova"]
    assert list(written_from("today again")) == ["today again"]  # or it would write over the ones of "today"
    nein = heard((1.0, 0.7, "Nein."), (1.4, 0.9, "Nein."))
    assert judged(VERSIONS["today"], nein, ANSWER, 2.4) == ["Nein.", 0.5, False]
    assert judged(VERSIONS["answers sooner"], nein, ANSWER, 2.4) == ["Nein.", 0.1, False]
    assert judged(VERSIONS["nova"], nein, ANSWER, 2.4) == ["Nein."]


def test_what_is_heard_long_after_the_last_word_is_not_part_of_the_answer():
    late = heard((1.0, 0.3, "Nein."), (1.6, 0.9, "Nein."), (4.8, 0.1, "Nein. Ich"))
    assert judged(VERSIONS["today"], late, ANSWER, 2.5) == ["Nein.", 0.6, False]


def test_a_second_line_is_added_to_the_file_and_the_gate_can_read_it(tmp_path):
    for line in ("phone", "street"):
        keep(tmp_path, "key terms", Version(), {line: {SENTENCES[0].name: {"elara": ["Guten Tag", 0.5, False]}}})
    loaded = gate.loaded(tmp_path / "key_terms.json")
    assert loaded == {(line, SENTENCES[0].name, "elara"): gate.Heard("Guten Tag", 0.5, False) for line in ("phone", "street")}
    assert json.loads((tmp_path / "key_terms.json").read_text(encoding="utf-8"))["setup"]["over"] == 0.8
