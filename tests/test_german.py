import pytest

from anruf_trainer.german import digits, number, plain, tokens


@pytest.mark.parametrize(
    ("word", "value"),
    [
        ("null", 0), ("eins", 1), ("zwo", 2), ("sechzehn", 16), ("siebzehn", 17), ("vierzehn", 14), ("dreissig", 30),
        ("einundzwanzig", 21), ("funfundsiebzig", 75), ("hundert", 100), ("sechshundert", 600), ("tausend", 1000),
        ("zweitausendeins", 2001), ("zweitausendneunzehn", 2019), ("neunzehnhundertvierundsiebzig", 1974),
        ("hundertfunfundzwanzig", 125), ("ersten", 1), ("dritter", 3), ("siebten", 7), ("achte", 8), ("zwolfter", 12),
        ("zwanzigsten", 20), ("einundzwanzigste", 21), ("achtundzwanzigsten", 28), ("dreissigste", 30),
    ],
)  # fmt: skip
def test_german_numbers(word, value):
    assert number(word) == value


@pytest.mark.parametrize("word", ["ein", "eine", "einen", "seit", "und", "heute", "erstmal", "leider", "tausendmal", "rente", "karte"])
def test_other_words_are_not_numbers(word):
    assert number(word) is None


@pytest.mark.parametrize(
    "written",
    ["dritten Mai neunzehnhundertneunzig", "3. Mai 1990", "3.5.1990", "dritter fünfter neunzehnhundert neunzig"],
)
def test_one_date_in_four_spellings(written):
    assert tokens(written) == ["3", "5", "1990"]


@pytest.mark.parametrize(
    ("written", "time"),
    [
        ("Viertel nach zehn", ["10", "15"]), ("10:15 Uhr", ["10", "15"]), ("zehn Uhr fünfzehn", ["10", "15"]),
        ("halb neun", ["8", "30"]), ("8 Uhr 30", ["8", "30"]), ("Viertel vor neun", ["8", "45"]),
        ("dreiviertel neun", ["8", "45"]), ("zehn vor elf", ["10", "50"]), ("elf Uhr", ["11"]),
    ],
)  # fmt: skip
def test_one_time_in_several_spellings(written, time):
    assert tokens(written) == time


def test_a_phone_number_is_what_you_would_dial():
    assert digits("null zwei zwei eins, siebenundvierzig zehn, fünfundsechzig acht") == "02214710658"
    assert digits("0221 4710 658") == "02214710658"
    assert digits("Null eins sieben sechs, null vier null") == "0176040"


def test_doses():
    assert tokens("Bisoprolol 2,5 mg") == tokens("Bisoprolol zwei Komma fünf Milligramm")
    assert tokens("Metformin tausend") == ["metformin", "1000"]


def test_names_lose_their_dots_and_nothing_else():
    assert plain("Öztürk") == plain("Ozturk") and plain("Yılmaz") == "yilmaz" and plain("Weiß") == "weiss"
    assert tokens("Wagner") != tokens("Wegner")


def test_one_article_stays_a_word():
    assert tokens("Ich brauche einen Termin um eins.") == ["ich", "brauche", "einen", "termin", "um", "1"]
