import pytest

from anruf_trainer.dictated import BIRTH, PHONE
from anruf_trainer.doubt import NAME, TIME, asked_about, doubtful
from bench.doubt import FIRST, SECOND, Tally, tallied, written


@pytest.mark.parametrize(
    ("question", "asked"),
    [
        ("Wie ist Ihr Name, bitte?", NAME),
        ("Wie heißen Sie?", NAME),
        ("Können Sie mir Vorname und Nachname sagen?", NAME),
        ("Und Ihr Geburtsdatum?", BIRTH),
        ("Wann sind Sie geboren?", BIRTH),
        ("Unter welcher Telefonnummer erreichen wir Sie?", PHONE),
        ("Dienstag um acht Uhr zwanzig oder Donnerstag, was passt Ihnen?", TIME),
        ("Wie ist Ihr Name und Ihr Geburtsdatum?", BIRTH),
        ("Waren Sie schon einmal bei uns?", None),
        ("", None),
    ],
)
def test_knows_what_the_answer_is_about(question: str, asked: str | None) -> None:
    assert asked_about(question) == asked


@pytest.mark.parametrize(
    ("asked", "first", "second"),
    [
        (NAME, "Hier ist Frau Jansen.", "hier ist frau jensen"),
        (NAME, "Mein Name ist Fatma Öztürk.", "mein name ist fatma ostrock"),
        (PHONE, "0302312548.", "030 23125487"),
        (BIRTH, "Am dritten Mai 1990.", "am dritten mai 1919"),
        (BIRTH, "Geboren am dritten Mai 1990.", "geboren am dreizehnten mai 1990"),
        (TIME, "Dienstag um halb neun.", "donnerstag um halb neun"),
    ],
)
def test_asks_back_where_they_disagree(asked: str, first: str, second: str) -> None:
    assert doubtful(asked, first, second)
    assert doubtful(asked, second, first)


@pytest.mark.parametrize(
    ("asked", "first", "second"),
    [
        (NAME, "Äh, ja, mein Name ist Kowalski.", "mein name ist kowalski"),
        (NAME, "Guten Morgen, Schneider.", "schneider"),
        (PHONE, "Meine Nummer ist 030 231 25487.", "meine nummer null drei null zwei drei eins zwei fünf vier acht sieben"),
        (BIRTH, "Der 12.12.55.", "das ist der zwölfte zwölfte fünfundfünfzig"),
        (TIME, "Dienstag um halb neun wäre super.", "ja dienstag um halb neun wäre gut"),
        (None, "Ich habe Rückenschmerzen.", "ich habe kopfschmerzen"),
        (NAME, "Hier ist Frau Jansen.", ""),
        (NAME, "", "jansen"),
    ],
)
def test_does_not_ask_where_it_makes_no_difference(asked: str | None, first: str, second: str) -> None:
    assert not doubtful(asked, first, second)


def test_adds_up() -> None:
    assert Tally(1, 1, 0, 1, 0) + Tally(1, 0, 0, 1, 1) == Tally(2, 1, 0, 2, 1)


@pytest.mark.parametrize("line", ["phone", "microphone", "street"])
def test_every_wrong_answer_is_either_asked_about_or_unnoticed(line: str) -> None:
    kinds = tallied(written(FIRST, line), written(SECOND, line))
    for tally in kinds.values():
        assert tally.wrong - tally.unnoticed == tally.asked - tally.for_nothing
    assert sum(tally.answers for tally in kinds.values()) == 264


def test_two_recognisers_leave_few_mistakes_unnoticed_on_the_phone() -> None:
    whole = sum(tallied(written(FIRST, "phone"), written(SECOND, "phone")).values(), Tally())
    assert (whole.wrong, whole.unnoticed, whole.asked, whole.for_nothing) == (74, 9, 78, 13)
