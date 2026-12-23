"""What may be said about an answer, and which questions come."""

import json
import random

import pytest

from anruf_trainer import interview
from anruf_trainer.heard import Turn, Word
from anruf_trainer.interview import ANY_JOB, ANY_JOB_IN_ENGLISH, chosen, chosen_in_english, draw, from_file
from anruf_trainer.interview_review import (
    ADVICE,
    TOO_LONG_SECONDS,
    WHAT_NEXT,
    WHAT_NEXT_WITHOUT_GAP,
    Doubt,
    Gap,
    German,
    Told,
    aloud_german,
    aloud_told,
    check_german,
    check_told,
    the_talk,
)
from anruf_trainer.review import Fix, Good, Reason

ASKED = "Was ist einmal schiefgegangen?"


def spoken(text, seconds):
    words = text.split()
    return Turn("caller", text, tuple(Word(w, 1.0, seconds * i / len(words), seconds * (i + 1) / len(words)) for i, w in enumerate(words)))


TURNS = (
    Turn("other", "Guten Tag, wer sind Sie?"),
    spoken("Ich bin Marek und ich arbeite in ein Labor.", 6.0),
    Turn("other", f"Verstehe. {ASKED}"),
    spoken("Man sollte immer eine Kopie haben.", 5.0),
    Turn("other", "Und bei Ihnen, ganz konkret?"),
    spoken("Der Server war weg, zwei Tage lang.", 80.0),
)


def gap(lack="no_case", turn=4, said="immer eine Kopie haben"):
    return Gap(turn=turn, said=said, lack=lack)


def checked(gap=None, strong=None, turns=TURNS):
    return check_told(Told(strong=strong, gap=gap), turns)


def corrected(*fixes, turns=TURNS):
    return check_german(German(fixes=list(fixes)), turns)


def test_the_weak_answer_is_read_with_its_question_and_one_piece_of_advice():
    text = aloud_told(checked(gap()))
    assert text.startswith("That was 3 questions.")
    assert f"<de>{ASKED}</de> You said: <de>Immer eine Kopie haben.</de> {ADVICE['no_case']}" in text


@pytest.mark.parametrize(("wrong", "reason"), [
    (gap(said="immer zwei Kopien haben"), Reason.NOT_SAID),
    (gap(turn=3, said="einmal schiefgegangen"), Reason.NOT_SAID),       # the interviewer's own words
    (gap("no_number"), Doubt.NUMBER_WAS_THERE),                         # "zwei Tage", one answer later
])
def test_what_cannot_be_shown_is_not_said(wrong, reason):
    result = checked(wrong)
    assert result.gap is None and result.dropped == ((wrong.said, reason),)
    assert "practise again" not in aloud_told(result)


@pytest.mark.parametrize("number", [
    "fünfzehn Fälle", "3 Leute", "vierzig Prozent", "die Hälfte", "zweihundert Anrufe",
    "fifteen cases", "two thirds", "forty percent", "a dozen calls",
])  # fmt: skip
def test_every_kind_of_number_counts(number):
    turns = (Turn("other", ASKED), Turn("caller", f"Das waren {number} am Ende."))
    assert checked(gap("no_number", 2, "am Ende"), turns=turns).gap is None


def test_a_word_that_was_misheard_costs_the_quote_but_not_the_advice():
    words = tuple(Word(word, 0.2 if word == "Kopie" else 1.0) for word in TURNS[3].text.split())
    turns = (*TURNS[:3], Turn("caller", TURNS[3].text, words), *TURNS[4:])
    text = aloud_told(checked(gap(), turns=turns))
    assert "You said" not in text and ADVICE["no_case"] in text


def test_a_long_answer_is_measured_and_not_guessed():
    result = checked()
    assert result.longest == 80.0 > TOO_LONG_SECONDS
    assert "about 80 seconds" in aloud_told(result)
    assert "seconds" not in aloud_told(checked(turns=TURNS[:4]))


def test_without_a_stopwatch_the_words_are_counted():
    turns = (Turn("other", ASKED), Turn("caller", "ja und dann " * 88))
    assert checked(turns=turns).longest == pytest.approx(120.0)


def test_the_german_is_checked_like_in_every_other_call():
    fixes = (
        Fix(turn=2, said="in ein Labor", better="in einem Labor", why="In for a place takes einem"),
        Fix(turn=2, said="mit ein Auto", better="mit einem Auto", why="Never said"),
    )
    result = corrected(*fixes)
    assert [fix.said for fix in result.fixes] == ["in ein Labor"]
    assert aloud_german(result, ASKED).startswith("One thing to fix.")


@pytest.mark.parametrize(("weak_question", "next_step"), [(ASKED, WHAT_NEXT), (None, WHAT_NEXT_WITHOUT_GAP)])
def test_the_next_round_can_start_with_the_weak_question(weak_question, next_step):
    assert aloud_german(corrected(), weak_question).endswith(next_step)


def test_what_would_convince_is_read_with_its_reason():
    strong = Good(turn=6, said="Der Server war weg", why="A real case")
    assert "This was strong: <de>Der Server war weg.</de> A real case." in aloud_told(checked(strong=strong))


GOODBYE = (Turn("other", "Was war das Schwierigste?"), Turn("caller", "Vielen Dank, ich muss jetzt leider auflegen."))


def test_a_goodbye_is_no_answer_to_the_last_question():
    turns = (*TURNS, *GOODBYE, Turn("other", "Alles klar, tschüss."))
    result = checked(gap("not_answered", 8, "ich muss jetzt leider auflegen"), turns=turns)
    assert result.gap is None and result.questions == 3
    assert the_talk(turns) == TURNS and the_talk(GOODBYE) == ()


def test_only_questions_count_as_questions():
    said = (
        Turn("other", "Hi, who are you?"),
        Turn("caller", "I am Pavel."),
        Turn("other", "Tell me about a hard bug."),  # no question mark, and still one
        Turn("other", "Take your time."),
        Turn("caller", "The disk was full."),
        Turn("other", "Do you have any questions for me?"),
        Turn("caller", "Yes. What does a normal day look like?"),
        Turn("other", "We are six people and work from home on three days."),
        Turn("caller", "Thank you. That is clear."),
        Turn("other", "Thanks, Pavel. We will be in touch."),
    )
    assert checked(turns=said).questions == 3


@pytest.mark.parametrize(("last", "is_an_answer"), [
    ("Nein, ich habe keine Fragen mehr. Danke, tschüss.", False),
    ("Alles klar. Auf Wiederhören!", False),
    ("Thank you. I have to go now. Goodbye.", False),
    ("You should always test. Bye.", True),
    ("Man muss immer gut testen. Tschüss.", True),
    ("Am schwierigsten war die Kopie von der alten Platte, das hat die halbe Nacht gedauert. Auf Wiederhören.", True),
])
def test_an_answer_with_a_goodbye_still_counts(last, is_an_answer):
    talk = the_talk((*TURNS, GOODBYE[0], Turn("caller", last)))
    assert (talk[-1].text == last) is is_an_answer


@pytest.mark.parametrize(("said", "better", "is_plain"), [
    ("das Problem ist passiert", "das Problem ist aufgetreten", False),
    ("ab dem ersten nächsten Monat", "ab dem ersten Tag des nächsten Monats", False),
    ("in ein Labor", "in einem Labor", True),
    ("seit zwei Jahre", "seit zwei Jahren", True),
    ("ich habe gegangen", "ich bin gegangen", True),
    ("weil ich habe das gemacht", "weil ich das gemacht habe", True),
    ("ich interessiere mich auf Technik", "ich interessiere mich für Technik", True),
    ("gestern ich gehe nach Hause", "gestern ging ich nach Hause", False),  # the price: such verbs look like another word
])
def test_another_word_for_the_same_thing_is_no_correction(said, better, is_plain):
    turns = (Turn("other", ASKED), Turn("caller", f"Also {said}."))
    result = corrected(Fix(turn=2, said=said, better=better, why="because"), turns=turns)
    assert bool(result.fixes) is is_plain
    assert result.dropped == (() if is_plain else ((said, Doubt.OTHER_WORD),))


@pytest.mark.parametrize(("turn", "question"), [
    ("Verstehe. Was haben Sie an dem Abend selbst getan, als alles stillstand?", "Was haben Sie an dem Abend selbst getan, als alles stillstand?"),
    ("Okay. Erzählen Sie von einem Fehler. Was war los?", "Erzählen Sie von einem Fehler. Was war los?"),
    ("Okay. Was war los?", "Was war los?"),
    ("Erzählen Sie einfach.", ""),
])
def test_the_question_is_taken_from_the_call_itself(turn, question):
    turns = (Turn("other", turn), Turn("caller", "Man sollte immer eine Kopie haben."))
    assert checked(gap(turn=2), turns=turns).asked == question


def test_new_topics_come_first():
    had = ANY_JOB.topics[:7]
    drawn = draw(ANY_JOB, had, random.Random(1))
    assert len(drawn) == 3 and set(ANY_JOB.topics[7:]) == set(drawn[:2]) and drawn[2] in had


def test_the_person_knows_the_topics_and_the_way_to_address_people():
    text = interview.role(ANY_JOB, ANY_JOB.topics[:2])
    assert f"1. {ANY_JOB.topics[0]}\n2. {ANY_JOB.topics[1]}" in text and 'with "Sie"' in text
    assert "the caller tells you" in text


def test_an_english_interview_has_no_german_in_it():
    text = interview.role(ANY_JOB_IN_ENGLISH, ANY_JOB_IN_ENGLISH.topics[:2])
    assert "English only" in text and '"Goodbye"' in text
    assert not any(word in text for word in ("German", "Sie", "Tschüss", "<en>", "Projekt"))


def test_each_language_has_its_own_file(tmp_path, monkeypatch):
    file = tmp_path / "mine.json"
    file.write_text(json.dumps({"job": "Cook", "topics": ["salt"]}), encoding="utf-8")
    monkeypatch.setenv("INTERVIEW_FILE_EN", str(file))
    mine = chosen_in_english()
    assert (mine.job, mine.language, mine.id, mine.voice) == ("Cook", "en", "english_interview", ANY_JOB_IN_ENGLISH.voice)
    assert chosen() is ANY_JOB


def test_an_interview_of_your_own_comes_from_a_file(tmp_path, monkeypatch):
    file = tmp_path / "mine.json"
    file.write_text(json.dumps({"job": "Köchin", "address": "du", "topics": ["Salz"]}), encoding="utf-8")
    monkeypatch.setenv("INTERVIEW_FILE", str(file))
    mine = chosen()
    assert (mine.job, mine.topics, mine.voice) == ("Köchin", ("Salz",), ANY_JOB.voice)
    assert "The job: Köchin." in interview.role(mine, draw(mine, ()))
    monkeypatch.delenv("INTERVIEW_FILE")
    assert chosen() is ANY_JOB


def test_a_typing_mistake_in_the_file_is_named(tmp_path):
    file = tmp_path / "mine.json"
    file.write_text(json.dumps({"topic": []}), encoding="utf-8")
    with pytest.raises(ValueError, match="topic"):
        from_file(file)
