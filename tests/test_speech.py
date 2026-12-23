import pytest

from anruf_trainer.speech import Run, Splitter, split, without_tags


def stream(pieces, base):
    splitter = Splitter(base)
    return [run for piece in pieces for run in splitter.feed(piece)] + splitter.close()


def spoken(runs):
    """Neighbouring runs of one language belong together: compare what each voice says."""
    result = []
    for run in runs:
        if result and result[-1][0] == run.lang:
            result[-1] = (run.lang, result[-1][1] + run.text)
        else:
            result.append((run.lang, run.text))
    return result


def test_german_quote_inside_english_speech_goes_to_the_german_voice():
    assert split("Say <de>Ich hätte gern einen Termin.</de> Now you.", "en") == [
        Run("en", "Say"),
        Run("de", "Ich hätte gern einen Termin."),
        Run("en", "Now you."),
    ]


def test_hint_inside_a_german_role_goes_to_the_english_voice():
    assert split("<en>You could say:</en> Bis Donnerstag.", "de") == [
        Run("en", "You could say:"),
        Run("de", "Bis Donnerstag."),
    ]


def test_german_inside_a_hint_returns_to_english_and_not_to_the_role():
    runs = split("<en>Try <de>Guten Tag</de> first.</en> Praxis Weber.", "de")
    assert [run.lang for run in runs] == ["en", "de", "en", "de"]


@pytest.mark.parametrize("size", [1, 2, 3, 5, 7])
def test_tags_cut_between_pieces_are_never_spoken(size):
    text = "Say <de>Guten Tag</de> now, <en>please</en>."
    pieces = [text[i : i + size] for i in range(0, len(text), size)]
    assert spoken(stream(pieces, "en")) == spoken(stream([text], "en"))
    assert "<" not in "".join(run.text for run in stream(pieces, "en"))


def test_text_without_a_tag_is_not_held_back():
    assert Splitter("en").feed("Which call") == [Run("en", "Which call")]


def test_a_lone_smaller_sign_is_spoken_in_the_end():
    splitter = Splitter("en")
    assert splitter.feed("1 <") == [Run("en", "1 ")]
    assert splitter.close() == [Run("en", "<")]


def test_a_closing_tag_that_was_never_opened_changes_nothing():
    assert split("Hello</de> there", "en") == [Run("en", "Hello there")]


def test_an_unclosed_tag_keeps_its_language_to_the_end():
    assert split("Say <de>Guten Tag", "en")[-1] == Run("de", "Guten Tag")


def test_markdown_signs_are_not_spoken():
    assert split("**Good** `call`", "en") == [Run("en", "Good call")]


def test_captions_show_no_tags():
    assert without_tags("Say <de>Guten Tag</de>.") == "Say Guten Tag."
