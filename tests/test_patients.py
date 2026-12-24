import re

import pytest

from anruf_trainer.dictated import unfinished
from anruf_trainer.german import digits
from bench.patients import ANSWER, ARRIVED, BIRTH, CHANGED, MISSING, NAME, PHONE, SENTENCES, SLOWLY, TIME, aligned, errors, outcome

FOR_FILMS = r"030231254\d\d|03023125\d{3}|06990009\d{3}|04066969\d{3}|02214710\d{3}|08999998\d{3}|01713920\d{3}|0176040690\d\d"


def said(kind, words):
    return next(s for s in SENTENCES if s.kind == kind and words in s.text)


def test_every_sentence_is_understood_if_it_arrives_as_it_was_said():
    for sentence in SENTENCES:
        assert outcome(sentence, sentence.text.replace(" ...", "")) == ARRIVED, sentence
        assert errors(sentence.text, sentence.text)[0] == 0


def test_an_empty_answer_is_a_gap_and_never_a_value():
    assert {outcome(sentence, "") for sentence in SENTENCES} == {MISSING}


def test_a_digit_too_many_is_another_number():
    number = said(PHONE, "vier acht sieben")
    assert outcome(number, number.text + " Eins.") == CHANGED


def test_every_phone_number_is_one_that_nobody_has():
    numbers = [digits(s.part) for s in SENTENCES if s.kind == PHONE]
    numbers += [digits(s.part) for s in SENTENCES if s.kind == SLOWLY and s.asked == PHONE]
    assert len(numbers) == 14
    for number in numbers:
        assert re.fullmatch(FOR_FILMS, number), number


def test_every_sentence_has_a_name_of_its_own():
    assert len({s.name for s in SENTENCES}) == len(SENTENCES) == len({s.text for s in SENTENCES}) == 66


@pytest.mark.parametrize(
    ("kind", "words", "heard", "expected"),
    [
        (PHONE, "vier acht sieben", "Meine Nummer ist 030 23125 487.", ARRIVED),
        (PHONE, "vier acht sieben", "meine nummer ist null drei null zwei drei eins zwei fünf vier acht", MISSING),
        (PHONE, "vier acht sieben", "meine nummer ist null drei null zwei drei eins zwei fünf vier acht zwei", CHANGED),
        (PHONE, "fünfundsechzig acht", "Das wäre die 0221 4710 658.", ARRIVED),
        (BIRTH, "dritten Mai", "geboren am 03.05.1990", ARRIVED),
        (BIRTH, "dritten Mai", "geboren am dritten mai neunzehnhundertneunundneunzig", CHANGED),
        (BIRTH, "dritten Mai", "geboren am dritten mai", MISSING),
        (TIME, "halb neun", "Dienstag um 8:30 Uhr wäre gut", ARRIVED),
        (TIME, "halb neun", "Donnerstag um halb neun wäre gut", CHANGED),
        (TIME, "halb neun", "Dienstag um neun wäre gut", MISSING),
        (TIME, "halb neun", "Dienstag und halb neun wäre gut", ARRIVED),
        (NAME, "Bäcker", "Mein Name ist Becker, ich bin neu bei Ihnen.", ARRIVED),
        (NAME, "Wegner", "Hier ist Wagner, ich bin bei Ihnen in Behandlung.", CHANGED),
        (ANSWER, "dringend", "Das ist dringend.", MISSING),
        (ANSWER, "Überweisung", "Ich habe eine Überweisung.", CHANGED),
        (ANSWER, "privat", "Ich bin privat versichert", ARRIVED),
    ],
)
def test_what_became_of_the_part(kind, words, heard, expected):
    assert outcome(said(kind, words), heard) == expected


def test_every_number_in_the_test_is_finished_at_its_end():
    assert not [s.name for s in SENTENCES if unfinished(s.asked, s.text.replace(" ...", ""))]


def test_words_are_put_next_to_the_ones_they_replaced():
    assert aligned(["am", "montag", "um", "9"], ["montag", "um", "8"]) == [None, "montag", "um", "8"]
    assert aligned(["ja"], []) == [None]


def test_word_errors_count_wrong_missing_and_added_words():
    assert errors("Das ist nicht dringend.", "das ist dringend") == (1, 4)
    assert errors("Nein.", "nein nein") == (1, 1)
    assert errors("am dritten Mai", "am 4. Mai") == (1, 3)
