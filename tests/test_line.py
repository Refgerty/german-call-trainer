"""The measurement itself: when is a correction one that the caller did not deserve?"""

from types import SimpleNamespace

from bench.line import Practice


def _invented(said: str, heard: str, better: str) -> bool:
    review = f"One thing to fix. I heard <de>{heard}</de> Better: <de>{better}</de> The rule."
    call = Practice(None, None, None, phone=SimpleNamespace(), talk=[("caller", said), ("other", review)])
    return bool(call.invented)


def test_a_mistake_the_caller_made_is_a_fair_correction():
    assert not _invented("Ich brauche ein Termin, bitte.", "Ich brauche ein Termin.", "Ich brauche einen Termin.")


def test_words_the_caller_never_said_are_invented():
    assert _invented("Am Mittwoch in zwei Wochen.", "Mit Wochen zwei Wochen.", "Mittwoch in zwei Wochen.")


def test_a_lost_word_is_invented_too_although_every_quoted_word_was_said():
    assert _invented("Muss ich auch ein Formular ausfüllen?", "Ich auch ein Formular ausfüllen.", "Muss ich auch ein Formular ausfüllen?")
