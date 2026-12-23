"""The page must show the call as it was: the right speaker, the wait at the right line, and nothing that can break it."""

import numpy as np
import pytest

from anruf_trainer.interview import ANY_JOB_IN_ENGLISH
from anruf_trainer.prompts import ONE_MOMENT
from anruf_trainer.scenarios import SCENARIOS
from demo.build import as_html, asked_for, clock, points, told
from demo.clip import _together, scenes, size_of
from demo.sound import heard, louder, save

FLAT = SCENARIOS["flat"]
STORY = [
    {"at": 1.0, "who": "agent", "text": "Hi, this is the trainer."},
    {"at": 5.0, "who": "caller", "text": "A flat viewing.", "until": 6.0, "wait": 1.63},
    {"at": 8.0, "who": "agent", "text": FLAT.opening},
    {"at": 12.0, "who": "caller", "text": "Ich möchte die Wohnung mit zwei Zimmer sehen.", "until": 15.0, "wait": 1.2},
    {"at": 16.0, "who": "agent", "text": "<en>You could say:</en> Ich habe keine Tiere. <en>Now you.</en>"},
    {"at": 20.0, "who": "caller", "text": "Auf Wiederhören.", "until": 21.0, "wait": None},
    {"at": 22.0, "who": "agent", "text": ONE_MOMENT},
    {"at": 30.0, "who": "agent", "text": "I heard <de>Mit zwei Zimmer.</de> Better: <de>Mit zwei Zimmern.</de>"},
]


def test_everybody_gets_their_own_name():
    assert [part.name for part in told(STORY, FLAT)] == [
        "Coach", "Caller", "Frau Brandt", "Caller", "Coach", "Caller", "Coach", "Coach",
    ]  # fmt: skip


def test_the_corrected_words_are_marked_where_the_caller_said_them():
    marked = [part.html for part in told(STORY, FLAT) if "<mark>" in part.html]
    assert marked == ['<span lang="de">Ich möchte die Wohnung <mark>mit zwei Zimmer</mark> sehen.</span>']


def test_an_interview_in_english_has_no_german_line_and_needs_no_translation():
    talk = [
        {"at": 1.0, "who": "agent", "text": "<en>You have applied for a job. It's ringing.</en>"},
        {"at": 8.0, "who": "agent", "text": ANY_JOB_IN_ENGLISH.opening},
        {"at": 12.0, "who": "caller", "text": "I am Pavel.", "until": 15.0, "wait": 2.9},
        {"at": 18.0, "who": "agent", "text": "What broke?"},
        {"at": 30.0, "who": "agent", "text": ONE_MOMENT},
    ]
    lines = told(talk, ANY_JOB_IN_ENGLISH)
    assert [line.name for line in lines] == ["Coach", "Daniel Reed", "Caller", "Daniel Reed", "Coach"]
    assert not any(line.german or 'lang="de"' in line.html for line in lines)


def test_the_language_of_every_part_is_known_to_a_screen_reader():
    hint = told(STORY, FLAT)[4].html
    assert hint == '<span lang="en">You could say:</span><span lang="de"> Ich habe keine Tiere. </span><span lang="en">Now you.</span>'


def test_text_from_the_call_cannot_become_markup():
    assert as_html('<script>alert("x")</script>', "en") == '<span lang="en">&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;</span>'


def test_a_german_line_without_a_translation_is_reported():
    with pytest.raises(KeyError, match="Auf Wiederhören"):
        asked_for({}, "Auf Wiederhören.")


def test_a_wait_of_nothing_is_not_shown_because_the_other_side_was_still_talking():
    over = [{"at": 1.0, "who": "caller", "text": "Stop here.", "until": 2.0, "wait": 0.01}]
    assert told(over, FLAT)[0].wait is None and told(STORY, FLAT)[1].wait == 1.63


def test_the_clock_counts_in_minutes():
    assert [clock(0), clock(59.9), clock(136.6)] == ["0:00", "0:59", "2:16"]


def test_every_point_of_a_review_gets_its_own_line():
    review = "Well done. This was good: <de>Danke.</de> Two things to fix. First: a. Second: b. Do you want the same call again?"
    assert points(review) == [
        "Well done.", "This was good: <de>Danke.</de>", "Two things to fix.", "First: a.", "Second: b.", "Do you want the same call again?",
    ]  # fmt: skip
    told = "This was strong: a. One answer to practise again. The question was: b? You said: c. That is general. Do you want another round?"
    assert points(told) == [
        "This was strong: a.", "One answer to practise again.", "The question was: b?", "You said: c. That is general.", "Do you want another round?",
    ]  # fmt: skip


def test_a_clip_shows_each_line_while_it_is_heard():
    lines = [line for line in told(STORY, FLAT) if line.at < 20]
    shown = scenes(lines, [(8.0, 14.0), (15.5, 18.0)])
    assert [(scene.start, scene.end, scene.said.name if scene.said else scene.card) for scene in shown] == [
        (8.0, 12.0, "Frau Brandt"), (12.0, 14.0, "Caller"), (14.0, 14.0, "A little later"), (15.5, 18.0, "Coach"),
    ]  # fmt: skip


def test_every_point_of_a_long_review_gets_its_own_picture():
    good = "This was good: <de>Ich habe keine Tiere.</de> Clear and short."
    review = [{"at": 30.0, "who": "agent", "text": f"{good} First: {'a' * 40} Second: {'b' * 40} Do you want the same call again?"}]
    shown = scenes(told(review, FLAT), [(29.5, 50.0)], changes=[34.0, 41.0])
    assert [(scene.start, scene.end, scene.opens) for scene in shown] == [(29.5, 34.0, True), (34.0, 41.0, False), (41.0, 50.0, False)]
    assert "First" in shown[1].said.html and "Second" in shown[2].said.html


def test_long_sentences_get_smaller_letters():
    sizes = [size_of("a" * length) for length in (20, 90, 160, 260)]
    assert sizes == sorted(sizes, reverse=True) and len(set(sizes)) == 4


def test_a_very_short_point_shares_a_picture_with_the_next_one():
    assert _together(["Three things to fix.", "First: " + "a" * 40, "Second: b."]) == ["Three things to fix.<br>First: " + "a" * 40, "Second: b."]


def test_quiet_speech_gets_louder_and_loud_speech_is_not_cut_off(tmp_path):
    save(tmp_path / "call.wav", np.array([1000, -1000, 16000, 32767], np.int16), 24000)
    samples, rate = heard(tmp_path / "call.wav")
    loud = louder(samples)
    assert rate == 24000 and loud[0] == pytest.approx(3000, abs=20) and loud[1] == -loud[0]
    assert loud[0] < loud[2] < loud[3] < 32767
