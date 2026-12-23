from anruf_trainer.heard import Word, aligned
from anruf_trainer.state import Call


def words(text, sure=0.9):
    return tuple(Word(w, sure) for w in text.split())


def test_the_words_go_to_the_turn_they_were_heard_in():
    call = Call()
    call.hear(words("Guten Tag."))
    call.caller_said("Guten Tag.")
    call.hear(words("Am Dienstag."))
    call.caller_said("Am Dienstag.")
    assert [w.text for w in call.turns[1].words] == ["Am", "Dienstag."]


def test_words_that_never_became_a_turn_do_not_leak_into_the_next_one():
    assert aligned("Am Dienstag.", words("Hallo hallo Am Dienstag.")) == words("Am Dienstag.")


def test_words_that_do_not_add_up_to_the_text_are_not_used():
    assert aligned("Am Montag.", words("Am Dienstag.")) == ()
    assert aligned("", words("Am Dienstag.")) == ()


def test_a_time_that_the_recognition_wrote_as_one_word_still_fits():
    assert aligned("um 16:40 Uhr", words("um 16:40 Uhr")) == words("um 16:40 Uhr")


def test_a_new_practice_starts_with_an_empty_page():
    call = Call()
    assert call.begin("doctor")
    call.caller_said("Guten Tag.")
    call.other_said("Guten Tag.")
    assert len(call.turns) == 2
    assert not call.begin("doctor")
    assert call.turns == ()
