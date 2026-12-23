import pytest

from anruf_trainer.heard import Turn, Word, marked, said_in, sureness
from anruf_trainer.review import Fix, Good, Reason, Review, aloud, as_numbered_turns, check
from anruf_trainer.scenarios import DOCTOR
from anruf_trainer.speech import split


def heard(text, unsure=()):
    words = tuple(Word(w, 0.4 if w.strip(".,?") in unsure else 0.98) for w in text.split())
    return Turn("caller", text, words)


CALL = [
    Turn("other", "Praxis Doktor Weber, Keller, guten Tag."),
    heard("Guten Tag, ich habe gestern gegangen zum Arzt."),
    Turn("other", "Möchten Sie einen Termin?"),
    heard("Ja, ich möchte einen Termin, bitte."),
    heard("Am Montag ich kann nicht.", unsure=("kann",)),
]


def fix(turn, said, better="Ich bin gestern gegangen", why="With <de>gehen</de> use <de>sein</de>"):
    return Fix(turn=turn, said=said, better=better, why=why)


def review(*fixes, good=None, reached=True):
    return Review(reached=reached, good=good, fixes=list(fixes))


def test_a_mistake_the_caller_made_is_kept():
    result = check(review(fix(2, "ich habe gestern gegangen")), CALL)
    assert [f.said for f in result.fixes] == ["ich habe gestern gegangen"]
    assert result.dropped == ()


@pytest.mark.parametrize(
    ("turn", "said", "reason"),
    [
        (2, "ich habe gestern gefahren", Reason.NOT_SAID),
        (4, "ich habe gestern gegangen", Reason.NOT_SAID),
        (3, "Möchten Sie einen Termin", Reason.NOT_SAID),
        (9, "ich habe gestern gegangen", Reason.NOT_SAID),
        (0, "ich habe gestern gegangen", Reason.NOT_SAID),
        (5, "Am Montag ich kann nicht", Reason.NOT_SURE),
        (2, "", Reason.NOT_SAID),
    ],
)
def test_what_cannot_be_proven_is_dropped(turn, said, reason):
    result = check(review(fix(turn, said)), CALL)
    assert result.fixes == ()
    assert result.dropped == ((said, reason),)


def test_a_correction_nobody_can_hear_is_dropped():
    result = check(review(fix(4, "ich möchte einen Termin", better="Ich möchte einen Termin!")), CALL)
    assert result.dropped == (("ich möchte einen Termin", Reason.NOT_AUDIBLE),)


def test_words_from_two_turns_are_not_one_quote():
    turns = [heard("Ich habe gestern"), heard("gegangen zum Arzt")]
    assert check(review(fix(1, "gestern gegangen")), turns).dropped[0][1] is Reason.NOT_SAID


def test_the_same_mistake_is_not_read_twice():
    twice = fix(2, "ich habe gestern gegangen")
    assert len(check(review(twice, twice), CALL).fixes) == 1


def test_at_most_three_fixes_are_read():
    turns = [heard("Ich habe gestern gegangen. Ich brauche ein Termin. Das ist mein Frau. Er hat fünf Jahre.")]
    mistakes = {
        "habe gestern gegangen": "bin gestern gegangen",
        "ein Termin": "einen Termin",
        "mein Frau": "meine Frau",
        "Er hat fünf Jahre": "Er ist fünf Jahre alt",
    }
    fixes = [fix(1, said, better=better) for said, better in mistakes.items()]
    assert len(check(review(*fixes), turns).fixes) == 3


def test_praise_needs_proof_too():
    invented = Good(turn=4, said="Könnten Sie das wiederholen?", why="Polite")
    result = check(review(good=invented), CALL)
    assert result.good is None
    assert result.dropped == ((invented.said, Reason.NOT_SAID),)


def test_the_spoken_review_keeps_german_for_the_german_voice():
    good = Good(turn=4, said="ich möchte einen Termin, bitte", why="Short and polite")
    text = aloud(check(review(fix(2, "ich habe gestern gegangen"), good=good), CALL), DOCTOR)
    german = [run.text for run in split(text, "en") if run.lang == "de"]
    assert german == [
        "Ich möchte einen Termin, bitte.",
        "Ich habe gestern gegangen.",
        "Ich bin gestern gegangen.",
        "gehen",
        "sein",
    ]
    assert "One thing to fix." in text


def test_a_call_without_mistakes_says_so():
    assert "no mistake that I am sure about" in aloud(check(review(), CALL), DOCTOR)


def test_an_unfinished_call_is_not_called_a_success():
    text = aloud(check(review(reached=False), CALL), DOCTOR)
    assert text.startswith("Good try. The appointment is not fixed yet.")


def test_the_model_sees_which_words_were_not_heard_clearly():
    lines = as_numbered_turns(CALL).splitlines()
    assert lines[0] == "1. Other side: Praxis Doktor Weber, Keller, guten Tag."
    assert lines[4] == "5. Caller: Am Montag ich kann (?) nicht."


def test_sureness_is_that_of_the_weakest_word_in_the_quote():
    turn = Turn("caller", "am Montag geht es", (Word("am", 0.9), Word("Montag", 0.6), Word("geht", 0.95), Word("es", 0.99)))
    assert sureness("Montag geht", turn) == 0.6
    assert sureness("geht es", turn) == 0.95
    assert sureness("Dienstag", turn) == 0.0


def test_quotes_are_compared_by_words_not_by_case_or_commas():
    assert said_in("Ja ich möchte", heard("Ja, ich möchte einen Termin."))
    assert not said_in("möchte Termin", heard("Ja, ich möchte einen Termin."))


def test_a_turn_without_word_scores_is_shown_as_it_is():
    assert marked(Turn("caller", "Guten Tag"), 0.75) == "Guten Tag"


def test_the_same_mistake_is_corrected_once():
    turns = (Turn("caller", "Am erste Dezember. Ich habe die Wohnung am erste Dezember genommen."),)
    first = Fix(turn=1, said="Am erste Dezember", better="Am ersten Dezember", why="After am it is ersten")
    again = Fix(turn=1, said="am erste Dezember genommen", better="am ersten Dezember gemietet", why="Rent is mieten")
    result = check(Review(reached=True, good=None, fixes=[first, again]), turns)
    assert result.fixes == (first,)
    assert result.dropped == (("am erste Dezember genommen", Reason.REPEATED),)


def test_a_word_added_at_the_end_does_not_make_two_mistakes_the_same():
    turns = (Turn("caller", "Ich habe gesehen Ihre Anzeige. Er hat fünf Jahre."),)
    fixes = [
        Fix(turn=1, said="Ich habe gesehen Ihre Anzeige", better="Ich habe Ihre Anzeige gesehen", why="gesehen goes last"),
        Fix(turn=1, said="Er hat fünf Jahre", better="Er ist fünf Jahre alt", why="Age takes sein"),
    ]
    assert check(Review(reached=True, good=None, fixes=fixes), turns).fixes == tuple(fixes)


def test_the_same_rule_with_another_word_is_another_mistake():
    turns = (Turn("caller", "Ich brauche ein Termin. Ich habe ein Hund."),)
    fixes = [
        Fix(turn=1, said="ein Termin", better="einen Termin", why="Termin takes einen here"),
        Fix(turn=1, said="ein Hund", better="einen Hund", why="Hund takes einen here"),
    ]
    assert check(Review(reached=True, good=None, fixes=fixes), turns).fixes == tuple(fixes)
