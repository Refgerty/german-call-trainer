import pytest

from anruf_trainer.dictated import BIRTH, PHONE
from anruf_trainer.doubt import NAME, TIME, asked_about, doubtful, second_time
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


@pytest.mark.parametrize(
    ("asked", "first", "second", "clearer"),
    [
        (
            NAME,
            "JTL News, a wie Anton, n wie Nordpol, s wie Samuel, e wie Emil, n wie Nordpol.",
            "j wie julius a wie anton n wie nordpol s wie samuel e wie emil n wie nordpol",
            "Jansen: J, A, N, S, E, N.",
        ),
        (NAME, "D wie Dora, e wie Emil, m wie Martha, i wie Ida, r wie Richard.", "", "Demir: D, E, M, I, R."),
        (NAME, "Nein, Jansen.", "nein jansen", ""),
        (PHONE, "neun null drei null zwei drei eins zwei fünf vier acht sieben", "", "Nein. 03023125487."),
        (PHONE, "Nine null drei null zwei drei eins zwei fünf vier acht sieben.", "", "Nein. 03023125487."),
        (PHONE, "Nein, null drei null zwei drei eins zwei fünf vier acht sieben.", "", ""),
        (PHONE, "neun neun neun acht sieben zwei sechs", "", ""),  # a number without an area code may begin with a nine
        (BIRTH, "Nein, am dritten Mai 1990.", "nein am dritten mai 1990", ""),
        (None, "K wie Kaufmann, o wie Otto.", "k wie kaufmann o wie otto", ""),
    ],
)
def test_the_second_time_some_things_can_be_read_more_clearly(asked, first: str, second: str, clearer: str) -> None:
    assert second_time(asked, first, second) == clearer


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
