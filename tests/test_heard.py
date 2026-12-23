"""One recogniser mishears, two seldom mishear in the same way."""

from anruf_trainer.heard import Turn, Word, heard_twice
from anruf_trainer.review import Fix, Reason, Review, check
from anruf_trainer.state import Call


def caller(text, sure=0.97):
    return Turn("caller", text, tuple(Word(w, sure) for w in text.split()))


def unsure(turns):
    return [word.text for turn in turns for word in turn.words if word.sure == 0.0]


def test_what_both_wrote_down_stays_as_sure_as_it_was():
    turns = (Turn("other", "Worum geht es?"), caller("Mein Rücken tut seit eine Woche weh."))
    assert heard_twice(turns, "mein rücken tut seit eine woche weh") == turns


def test_a_word_the_second_one_wrote_differently_is_not_sure():
    turns = heard_twice((caller("Mit Wochen zwei Wochen und zehn Uhr."),), "mittwoch in zwei wochen um zehn uhr")
    assert unsure(turns) == ["Mit", "Wochen", "und"]
    assert unsure(heard_twice((caller("Ich brauche ein Termin."),), "ich brauche einen termin")) == ["ein"]


def test_a_word_that_only_the_second_one_heard_makes_the_place_unsure():
    assert unsure(heard_twice((caller("Ich komme Dienstag."),), "ich komme am dienstag")) == ["Dienstag."]


def test_words_between_two_turns_do_not_touch_the_next_turn():
    turns = (caller("Guten Tag."), Turn("other", "Ja?"), caller("Ich komme."))
    assert unsure(heard_twice(turns, "guten tag äh ich komme")) == []


def test_a_first_word_that_got_lost_makes_the_start_of_the_turn_unsure():
    """From a recorded call: the caller did say "Muss ich", and the review told them to add "Muss"."""
    turns = (caller("Mein Ausweis und die Bestätigung."), caller("ich auch ein Formular ausfüllen."))
    again = "mein ausweis und die bestätigung muss ich auch ein formular ausfüllen"
    assert unsure(heard_twice(turns, again)) == ["Bestätigung.", "ich"]


def test_a_word_lost_before_the_first_or_after_the_last_one_counts_too():
    assert unsure(heard_twice((caller("Ich kommen?"),), "kann ich kommen")) == ["Ich"]
    assert unsure(heard_twice((caller("Ich möchte die Wohnung."),), "ich möchte die wohnung sehen")) == ["Wohnung."]


def test_a_lost_word_beside_a_misheard_one_makes_the_next_word_unsure():
    """From a practice interview: "Dort war ich allein" arrived as "Bevor ich allein", and the review missed the verb."""
    turns = heard_twice((caller("Bevor ich allein verantwortlich"),), "dort war ich allein verantwortlich")
    assert unsure(turns) == ["Bevor", "ich"]


def test_one_word_written_as_two_is_the_same_word():
    assert unsure(heard_twice((caller("Ein Onlineshop ist das."),), "ein online shop ist das")) == []


def test_hesitations_are_not_lost_words():
    assert unsure(heard_twice((caller("Ich komme Dienstag."),), "ähm ich komme äh dienstag hm")) == []


def test_without_a_second_opinion_nothing_is_sure():
    assert unsure(heard_twice((caller("Guten Tag."),), "")) == ["Guten", "Tag."]


def test_a_turn_without_words_gets_them():
    assert heard_twice((Turn("caller", "Guten Tag."),), "guten morgen")[0].words == (Word("Guten", 1.0), Word("Tag.", 0.0))


def test_the_review_builds_only_on_what_both_heard():
    turns = heard_twice(
        (caller("Mit dem Krankenschwester. Ich habe eine Wohnung mit zwei Zimmer gesehen."),),
        "ich bin krankenschwester ich habe eine wohnung mit zwei zimmer gesehen",
    )
    invented = Fix(turn=1, said="Mit dem Krankenschwester", better="Als Krankenschwester", why="A job takes als")
    real = Fix(turn=1, said="mit zwei Zimmer", better="mit zwei Zimmern", why="After mit it is Zimmern")
    result = check(Review(reached=True, good=None, fixes=[invented, real]), turns)
    assert result.fixes == (real,)
    assert result.dropped == (("Mit dem Krankenschwester", Reason.NOT_SURE),)


def test_a_call_without_a_second_ear_is_taken_as_it_is():
    call = Call()
    call.begin("doctor")
    call.hear(caller("Guten Tag.").words)
    call.caller_said("Guten Tag.")
    assert call.evidence == call.turns


def test_a_call_with_a_second_ear_counts_what_both_heard():
    call = Call()
    call.begin("doctor")
    call.hear_again("")
    call.caller_said("Guten Tag.")
    assert unsure(call.evidence) == ["Guten", "Tag."]
    call.hear_again("guten")
    call.hear_again("tag")
    assert unsure(call.evidence) == []
    call.begin("doctor")
    call.caller_said("Hallo.")
    assert unsure(call.evidence) == ["Hallo."]  # the next practice needs its own second opinion


def test_the_length_of_an_answer_comes_from_its_words_with_the_pauses_in_it():
    words = (Word("Ich", 0.9, 12.0, 12.2), Word("habe", 0.9, 12.2, 12.5), Word("gewartet.", 0.9, 15.5, 16.0))
    assert Turn("caller", "Ich habe gewartet.", words).seconds == 4.0
    assert Turn("caller", "Ich habe gewartet.").seconds == 0.0
    assert Turn("caller", "Ich habe gewartet.", tuple(Word(word.text, word.sure) for word in words)).seconds == 0.0
