import json
import sys

import numpy as np
import pytest

from bench import gate
from bench.gate import HOLD, RELEASE, UNCLEAR, Heard, change, compared, decided, interval, newly_lost, report
from bench.patients import SENTENCES

VOICES = ("elara", "julius", "viktoria", "fabian")
CASES = [("phone", said.name, voice) for said in SENTENCES for voice in VOICES]
TEXT = {said.name: said.text for said in SENTENCES}


def perfect(wait=0.8):
    return {case: Heard(TEXT[case[1]], wait, False) for case in CASES}


def spoiled(share, seed=0, wait=0.8, kinds=None):
    """A version that understands nothing in this share of the recordings."""
    chance = np.random.default_rng(seed)
    gone = {case for case in CASES if (kinds is None or case[1].startswith(kinds)) and chance.random() < share}
    return {case: Heard("" if case in gone else TEXT[case[1]], wait, False) for case in CASES}


def verdict(old, new):
    return decided(compared(old, new))


def test_the_same_version_twice_may_go_out():
    assert verdict(perfect(), perfect()) == RELEASE
    assert verdict(spoiled(0.1), spoiled(0.1)) == RELEASE


def test_a_version_that_loses_much_more_is_held_and_a_better_one_is_not():
    assert verdict(perfect(), spoiled(0.12)) == HOLD
    assert verdict(spoiled(0.12), perfect()) == RELEASE


def test_a_small_loss_that_could_be_chance_is_neither():
    """Five recordings get lost and three others arrive: that is what two equal versions look like, too."""
    old, new = perfect(), perfect()
    old |= {case: Heard("", 0.8) for case in CASES[10::88]}
    new |= {case: Heard("", 0.8) for case in CASES[::60]}
    assert verdict(old, new) == UNCLEAR
    assert "recordings would settle it" in report(old, new)


def test_one_broken_kind_is_not_hidden_by_the_others():
    """Yes and no fall apart, and at the same time names get better. The total does not show it."""
    old, new = spoiled(0.5, kinds="name"), spoiled(0.5, seed=1, kinds="yes or no")
    changes = compared(old, new)
    assert changes[0].verdict != HOLD
    assert next(c for c in changes if c.what.strip() == "yes or no").verdict == HOLD
    assert decided(changes) == HOLD


def test_speaking_into_the_callers_breaks_holds_a_faster_version():
    new = {case: Heard(heard.text, 0.5, case[1].startswith("slowly")) for case, heard in perfect().items()}
    changes = {c.what: c for c in compared(perfect(), new)}
    assert changes["the turn ended too early"].verdict == HOLD
    assert changes["seconds until the turn is over"].difference == pytest.approx(-0.3)
    assert verdict(perfect(), new) == HOLD


def test_a_few_more_turns_that_end_too_early_could_be_chance():
    early = {case[1] for case in CASES[::100]}
    new = {case: Heard(heard.text, 0.8, case[1] in early and case[2] == "elara") for case, heard in perfect().items()}
    changes = {c.what: c for c in compared(perfect(), new)}
    assert 0 < changes["the turn ended too early"].difference < gate.EARLY_MARGIN
    assert changes["the turn ended too early"].verdict == UNCLEAR == verdict(perfect(), new)


def test_a_turn_that_ended_too_early_says_nothing_about_the_wait():
    """Its wait is written down as 0 seconds, and a version that cuts everybody off would look like the fastest."""
    new = {case: Heard(heard.text, *((0.0, True) if case[2] == "elara" else (0.8, False))) for case, heard in perfect().items()}
    wait = next(c for c in compared(perfect(), new) if c.what == "seconds until the turn is over")
    assert (wait.after, wait.recordings) == (pytest.approx(0.8), len(CASES) * 3 // 4)


def test_a_slower_version_is_held():
    assert verdict(perfect(), perfect(wait=1.2)) == HOLD
    assert verdict(perfect(), perfect(wait=0.9)) == RELEASE


def test_a_recogniser_without_timing_is_judged_by_the_words():
    without = {case: Heard(heard.text) for case, heard in perfect().items()}
    assert not any("turn" in c.what for c in compared(perfect(), without))
    assert verdict(perfect(), without) == RELEASE


def test_four_voices_with_one_sentence_are_not_four_tests():
    """One sentence that fails with every voice says less than four different sentences that fail once."""
    names = np.repeat(np.arange(60), 4)
    one_sentence, four_sentences = np.zeros(240), np.zeros(240)
    one_sentence[:4] = 1
    four_sentences[[0, 40, 80, 120]] = 1
    width = lambda d: np.diff(interval(d, names, 0.95))[0]
    assert width(one_sentence) > 1.5 * width(four_sentences)


def test_what_is_still_needed_grows_when_the_difference_comes_near_the_margin():
    names = [str(i // 4) for i in range(240)]
    small = change("x", names, [0.0] * 240, [float(i % 97 == 0) for i in range(240)], 0.02, 0.95)
    assert small.verdict == UNCLEAR and small.needed > 240
    half_as_wide = (small.high - small.difference) / (0.02 - small.difference)
    assert small.needed == np.ceil(240 * half_as_wide**2)  # four times as many for half the width
    worse = change("x", names, [0.0] * 240, [float(i % 40 == 0) for i in range(240)], 0.02, 0.95)
    assert worse.needed is None


def test_only_recordings_that_both_have_heard_count():
    old, new = perfect(), {case: heard for case, heard in perfect().items() if case[2] == "elara"}
    assert compared(old, new)[0].recordings == len(SENTENCES)
    with pytest.raises(SystemExit):
        compared(old, {("street", "name 1", "elara"): Heard("")})


def test_the_new_failures_are_listed_with_what_was_heard():
    new = perfect() | {("phone", "yes or no 1", "julius"): Heard("nine", 0.8)}
    assert newly_lost(perfect(), new) == [(("phone", "yes or no 1", "julius"), "nine")]
    assert newly_lost(new, new) == []  # it was lost before
    assert 'phone, yes or no 1, julius: "Nein." -> "nine"' in report(perfect(), new)


def test_two_files_and_an_exit_code(tmp_path, monkeypatch, capsys):
    paths = []
    for name, version in (("old", perfect()), ("new", spoiled(0.2))):
        heard = {}
        for (line, said, voice), what in version.items():
            heard.setdefault(line, {}).setdefault(said, {})[voice] = [what.text, what.wait, what.early]
        paths.append(tmp_path / f"{name}.json")
        paths[-1].write_text(json.dumps({"heard": heard}), encoding="utf-8")
    codes = []
    for argv in ([*paths], [paths[0], paths[0]], [paths[1], paths[0], "--line", "phone"]):
        monkeypatch.setattr(sys, "argv", ["gate.py", *map(str, argv)])
        codes.append(gate.main())
    assert codes == [1, 0, 0]
    assert "HOLD" in capsys.readouterr().out


def test_one_line_can_be_looked_at_alone(tmp_path, monkeypatch, capsys):
    """On the phone everything is as before, with a microphone everything is lost."""
    paths = [tmp_path / "old.json", tmp_path / "new.json"]
    for path, text in zip(paths, ("Nein.", ""), strict=True):
        heard = {line: {"yes or no 1": {voice: [words, 0.8, False] for voice in VOICES}} for line, words in (("phone", "Nein."), ("microphone", text))}
        path.write_text(json.dumps({"heard": heard}), encoding="utf-8")
    codes = []
    for line in (["--line", "phone"], ["--line", "microphone"], []):
        monkeypatch.setattr(sys, "argv", ["gate.py", *map(str, paths), *line])
        codes.append(gate.main())
    assert codes == [0, 1, 1]


def test_the_gate_itself_seldom_lets_a_bad_version_out():
    """Two hundred versions that really lose five more in a hundred, and two hundred that lose nothing more."""
    rng, names = np.random.default_rng(5), np.repeat(np.arange(60), 4)
    released = {0.0: 0, 0.05: 0}
    for worse in released:
        for _ in range(200):
            hard = np.repeat(rng.beta(0.5, 5, 60), 4)  # some sentences are hard for every version
            old, new = rng.random(240) < hard, rng.random(240) < np.clip(hard + worse, 0, 1)
            low, high = interval(new.astype(float) - old, names, 0.95)
            released[worse] += high <= gate.LOST_MARGIN
    assert released[0.05] <= 4
