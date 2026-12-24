import pytest

from anruf_trainer.dictated import BIRTH, PHONE, SPELLED, asked_for, unfinished


@pytest.mark.parametrize(
    ("words", "what"),
    [
        ("Gern. Wie ist Ihre Telefonnummer?", PHONE),
        ("Unter welcher Nummer erreichen wir Sie?", PHONE),
        ("Und Ihr Geburtsdatum, bitte.", BIRTH),
        ("Wann sind Sie geboren?", BIRTH),
        ("Danke für die Nummer. Und wann sind Sie geboren?", BIRTH),
        ("Geburtsdatum habe ich. Geben Sie mir noch Ihre Handynummer?", PHONE),
        ("Frau Jensen, richtig? Können Sie mir den Namen bitte buchstabieren?", SPELLED),
        ("Buchstabieren Sie bitte. Und wann sind Sie geboren?", BIRTH),
        ("Wie ist die Hausnummer?", None),  # one or two digits, nobody reads them out in groups
        ("Haben Sie Ihre Kundennummer?", None),  # nobody knows how long it is
        ("Worum geht es denn?", None),
        ("", None),
    ],
)
def test_the_last_question_says_what_the_caller_reads_out(words, what):
    assert asked_for(words) == what


@pytest.mark.parametrize(
    ("asked", "so_far", "expected"),
    [
        (PHONE, "null drei null", True),
        (PHONE, "null drei null zwei drei eins zwei fünf", True),
        (PHONE, "null drei null zwei drei eins zwei fünf vier acht sieben", False),
        (PHONE, "null eins sieben sechs null vier null sechs neun null", True),  # ten digits, but a mobile number
        (PHONE, "Nur wieder bei Note.", True),  # was "null drei null"
        (PHONE, "", False),
        (BIRTH, "dritter Mai", True),
        (BIRTH, "dritter Mai neunzehnhundertneunzig", False),
        (BIRTH, "Bitte vermeide.", True),  # was "dritter Mai"
        (SPELLED, "J wie Julius, a wie Anton", True),  # nobody knows how long a name is
        (SPELLED, "", False),
        ("name", "Kowalski", False),
        (None, "um neun", False),
    ],
)
def test_a_number_is_finished_when_it_is_long_enough(asked, so_far, expected):
    assert unfinished(asked, so_far) == expected
