import pytest

from anruf_trainer.spelled import spelled


@pytest.mark.parametrize(
    ("heard", "name"),
    [
        ("j wie julius a wie anton n wie nordpol s wie samuel e wie emil n wie nordpol", "jansen"),
        ("K wie Kaufmann, r wie Richard, a wie Anton, u wie Ulrich, s wie Samuel, e wie Emil.", "krause"),
        ("ö wie ökonom z wie zacharias t wie theodor ü wie übermut r wie richard k wie kaufmann", "öztürk"),
        ("N wie Nora, S wie Siegfried", "ns"),
    ],
)
def test_reads_a_name_that_is_spelled_with_words(heard: str, name: str) -> None:
    assert spelled(heard) == name


@pytest.mark.parametrize(
    ("heard", "name"),
    [
        ("k wie kaufmann a wie richard a wie anton u wie ulrich s wie samuel e wie emil", "krause"),
        ("Car wie Kaufmann, r wie Richard, a wie Anton, u wie Ulrich, s wie Samuel, e wie Emil.", "krause"),
        ("i wie y i wie ida l wie ludwig m wie martha a wie anton z wie zachavia", "yilmaz"),
        ("und wie y i wie ida l wie ludwig m wie martha a wie anton z wie zacharias", "yilmaz"),
    ],
)
def test_believes_the_word_and_not_the_letter_in_front_of_it(heard: str, name: str) -> None:
    """Real lines of both recognisers. A letter is a tenth of a second long, a word is not."""
    assert spelled(heard) == name


@pytest.mark.parametrize(
    ("heard", "name"),
    [
        ("J a n s e n.", "jansen"),
        ("Ja, das ist j a n s e n", "jansen"),
        ("H o doppel f m a doppel n", "hoffmann"),
        ("l e h m a doppel n wie nordpol", "lehmann"),
    ],
)
def test_reads_bare_letters(heard: str, name: str) -> None:
    assert spelled(heard) == name


@pytest.mark.parametrize("heard", ["", "Nein, Jansen.", "Mein Name ist Jansen, so wie der Fußballer.", "Wie bitte?", "Hier ist Herr K."])
def test_finds_nothing_where_nobody_spells(heard: str) -> None:
    assert spelled(heard) == ""
