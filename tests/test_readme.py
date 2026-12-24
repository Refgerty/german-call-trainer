"""The numbers in the README come from files, and this counts them again."""

from pathlib import Path

import pytest

from bench import doubt, gate
from bench.patients import SENTENCES, errors

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")
SAID = {said.name: said for said in SENTENCES}
CHANGES = {
    "none, the same version again": "today_again",
    "answers sooner: 0.6 instead of 0.8": "answers_sooner",
    "waits while a number is not complete": "waits_for_numbers",
    "expects English too": "english_too",
    "Nova-3 in the place of Flux": "nova",
    "Nova-3, doctors and medicines as key terms": "nova_with_doctors_and_medicines",
    "Nova-3, only the medicines as key terms": "nova_with_medicines",
}


def heard(version, line="phone"):
    return {case: what for case, what in gate.loaded(ROOT / f"bench/runs/{version}.json").items() if case[0] == line}


def row(change):
    """The line of the table for one change, from the saved answers of both versions."""
    changes = gate.compared(heard("today"), heard(CHANGES[change]))
    found = {c.what.strip(): c for c in changes}
    lost, cut, wait = (found.get(name) for name in ("what had to arrive was lost", "the turn ended too early", "seconds until the turn is over"))
    shares = [f"{100 * c.before:.1f} → {100 * c.after:.1f} %" if c else "" for c in (lost, cut)]
    seconds = f"{wait.before:.2f} → {wait.after:.2f} s" if wait else ""
    return f"| {change} | {shares[0]} | {shares[1]} | {seconds} | {gate.decided(changes).lower()} |"


@pytest.mark.parametrize("change", CHANGES)
def test_the_table_of_the_gate_is_what_the_files_say(change):
    assert row(change) in README


def early(version, start=""):
    return sum(what.early for (_, name, _), what in heard(version).items() if name.startswith(start))


def lost(version, kind, line="phone"):
    return sum(gate.lost(case, what) for case, what in heard(version, line).items() if SAID[case[1]].kind == kind)


def wrong_words(version):
    counted = [errors(SAID[name].text, what.text) for (_, name, _), what in heard(version).items()]
    return 100 * sum(wrong for wrong, _ in counted) / sum(words for _, words in counted)


def test_the_sentences_below_the_table_say_the_same():
    text, all_lost = " ".join(README.split()), sum(gate.lost(case, what) for case, what in heard("today").items())
    by_key_terms = [name for (_, name, _), _ in gate.newly_lost(heard("nova"), heard("nova_with_doctors_and_medicines"))]
    for words in (
        f"{wrong_words('today'):.0f} % of the words were wrong, and {100 * all_lost / 264:.0f} % of the calls lost the thing",
        f"in {early('answers_sooner')} of 264 recordings the caller was still speaking. Before it was {early('today')}.",
        f"sure that this was all, in {early('today', 'slowly')} of 24 recordings.",
        f"(`dictated.py`): {early('waits_for_numbers', 'slowly')} of 24.",
        f"{lost('english_too', 'yes or no')} of 40 were lost instead of {lost('today', 'yes or no')}.",
        f"With a good microphone it was {lost('english_too', 'yes or no', 'microphone')},",
        f"Nova-3 lost {lost('nova', 'phone number', 'microphone')} of 40 phone numbers, over the phone {lost('nova', 'phone number')}.",
        f"{lost('doctors_and_medicines_as_key_terms', 'medicine')} of 32 medicines lost instead of {lost('today', 'medicine')}.",
        f"without key terms that is {['no', 'one', 'two', 'three', 'four'][len(by_key_terms)]} recordings, and in all of them it is Frau Jansen.",
    ):
        assert words in text
    assert set(by_key_terms) == {"name 12"}
    assert lost("nova_with_doctors_and_medicines", "medicine") == lost("nova_with_medicines", "medicine") == 0


@pytest.mark.parametrize(("shown", "line"), [("phone in a quiet room", "phone"), ("phone in the street", "street"), ("good microphone", "microphone")])
def test_the_table_of_asking_back_is_what_the_files_say(shown, line):
    whole = sum(doubt.tallied(doubt.written(doubt.FIRST, line), doubt.written(doubt.SECOND, line)).values(), doubt.Tally())
    assert f"| {shown} | {whole.wrong} | {whole.unnoticed} | {whole.asked} | {whole.for_nothing} |" in README
