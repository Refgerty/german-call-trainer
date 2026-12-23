"""The review of a practice call: what the model may claim, and what is thrown out before it is spoken.

A learner believes the trainer. A correction of something they never said is worse than no correction,
so every claim has to pass checks that need no model: the words are in the caller's own turn, the speech
recognition was sure about them, and the better version differs in a way one can hear.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from enum import Enum

from pydantic import BaseModel, Field
from quoteguard import tokenize

from .heard import Turn, marked, said_in, sureness
from .prompts import WHAT_NEXT
from .scenarios import Scenario
from .speech import without_tags

MAX_FIXES = 3
SURE_ENOUGH = 0.75
MAX_WORDS_ALOUD = 12


class Good(BaseModel):
    turn: int = Field(description="number of the caller's turn")
    said: str = Field(description="the caller's exact words from that turn")
    why: str = Field(description="why it works, one short English sentence of at most ten words")


class Fix(BaseModel):
    turn: int = Field(description="number of the caller's turn")
    said: str = Field(description="the caller's exact words from that turn, only the part with the mistake")
    better: str = Field(description="the same part, corrected, nothing else changed")
    why: str = Field(description="the rule behind it, one short English sentence of at most twelve words")


class Review(BaseModel):
    reached: bool = Field(description="whether the caller got what they called for")
    good: Good | None = Field(description="one thing the caller said that works well on a German phone call")
    fixes: list[Fix] = Field(description="mistakes, the most useful one first; empty if there are none")


class Reason(str, Enum):
    NOT_SAID = "the caller did not say it"
    NOT_SURE = "the recognition was not sure"
    NOT_AUDIBLE = "both versions sound the same"
    TOO_LONG = "too long to be read aloud"
    REPEATED = "the same mistake again"


@dataclass(frozen=True)
class Checked:
    reached: bool
    good: Good | None
    fixes: tuple[Fix, ...]
    dropped: tuple[tuple[str, Reason], ...]


WHAT_COUNTS = """What counts as a mistake: something in the caller's German that a German listener would notice. Wrong word order, \
a wrong verb form or helping verb, a wrong article or case, a wrong word, or a sentence that sounds rude on the phone.

What does not count
- Spelling, capital letters, commas and full stops. The caller spoke, a machine wrote it down.
- Hesitations, repeated words and sentences that break off. That is how people talk.
- Something added after the end of a sentence: "Ich möchte die Wohnung sehen, am Samstag." is fine as it is.
- Short answers such as "Am Dienstag." or "Gesetzlich." They are normal on the phone.
- English, asking for help, and sentences the caller only repeated from a hint.
- Names, and words followed by (?). The machine was not sure what it heard there. Never build a mistake on them.
- A wrong word that sounds almost like the right one, such as "Anwendung" for "Anmeldung". The machine misheard it.
- No "bitte" or no "Entschuldigung", and a friendly goodbye that comes early. But "Ich will ..." for a wish does \
count: on the phone it is "Ich möchte ..." or "Ich hätte gern ..."."""

HOW_TO_WRITE_A_MISTAKE = f"""- said: copy the words exactly as they stand in the turn, without (?), only the part with the mistake, two to eight words.
- better: the same part with only the mistake corrected. It has to be something people really say.
- why: plain English for someone who does not know grammar terms. Put German words in <de></de>.
- At most {MAX_FIXES} mistakes, the most useful one first. If the caller made none, leave the list empty. Never look \
for something to fill it."""


def instructions(scenario: Scenario) -> str:
    return f"""You review a practice phone call. The caller is learning German and called {scenario.place}. They \
wanted {scenario.goal}. You get the call as numbered turns. Your review is read to the caller right after the call.

{WHAT_COUNTS}

How to write it
- reached: true only if the caller has everything they wanted at the end of the call. Go through every part of it. If \
they hung up before, or if one part never came up, it is false.
{HOW_TO_WRITE_A_MISTAKE}
- good: one short sentence of the caller, at most ten words, that a German would find polite, clear or natural, \
copied exactly. If there is none, leave it out."""


def as_numbered_turns(turns: Sequence[Turn], floor: float = SURE_ENOUGH) -> str:
    names = {"caller": "Caller", "other": "Other side"}
    return "\n".join(
        f"{index}. {names[turn.speaker]}: {marked(turn, floor) if turn.speaker == 'caller' else without_tags(turn.text)}"
        for index, turn in enumerate(turns, start=1)
    )


def check(review: Review, turns: Sequence[Turn], floor: float = SURE_ENOUGH) -> Checked:
    """Keeps only what the caller demonstrably said and what the machine demonstrably heard."""
    fixes: list[Fix] = []
    dropped: list[tuple[str, Reason]] = []
    for fix in review.fixes:
        reason = doubt(fix.said, fix.turn, turns, floor) or _nothing_to_hear(fix) or _repeated(fix, fixes)
        if reason:
            dropped.append((fix.said, reason))
        elif len(fixes) < MAX_FIXES:
            fixes.append(fix)
    good = review.good
    if good:
        reason = doubt(good.said, good.turn, turns, floor)
        if reason:
            dropped.append((good.said, reason))
            good = None
    return Checked(review.reached, good, tuple(fixes), tuple(dropped))


def doubt(quote: str, number: int, turns: Sequence[Turn], floor: float) -> Reason | None:
    """Why these words must not be held against the caller, or None if they were clearly said in that turn."""
    if len(tokenize(quote)) > MAX_WORDS_ALOUD:
        return Reason.TOO_LONG
    if not 1 <= number <= len(turns):
        return Reason.NOT_SAID
    turn = turns[number - 1]
    if turn.speaker != "caller" or not said_in(quote, turn):
        return Reason.NOT_SAID
    if turn.words and sureness(quote, turn) < floor:
        return Reason.NOT_SURE
    return None


def _nothing_to_hear(fix: Fix) -> Reason | None:
    return Reason.NOT_AUDIBLE if tokenize(fix.said) == tokenize(fix.better) else None


def _repeated(fix: Fix, before: Sequence[Fix]) -> Reason | None:
    same = (tokenize(fix.said) == tokenize(kept.said) or _mistakes(fix) & _mistakes(kept) for kept in before)
    return Reason.REPEATED if any(same) else None


def _mistakes(fix: Fix) -> set[tuple[str, ...]]:
    """The words that go, each with the word after it: "ein Termin" and "ein Hund" are two mistakes."""
    said = tokenize(fix.said)
    changes = SequenceMatcher(None, said, tokenize(fix.better), autojunk=False).get_opcodes()
    return {tuple(said[start : end + 1]) for kind, start, end, *_ in changes if kind in ("replace", "delete")}


_COUNT = {1: "One thing to fix.", 2: "Two things to fix.", 3: "Three things to fix."}
_ORDER = ("First:", "Second:", "Third:")


def aloud(checked: Checked, scenario: Scenario) -> str:
    """The review as it is spoken, German parts tagged for the German voice."""
    parts = [f"Well done, {scenario.done}." if checked.reached else f"Good try. {_first_up(scenario.not_done)}."]
    if checked.good:
        parts.append(f"This was good: <de>{sentence(checked.good.said)}</de> {sentence(checked.good.why)}")
    return " ".join([*parts, *corrections(checked.fixes), WHAT_NEXT])


def corrections(fixes: Sequence[Fix]) -> list[str]:
    if not fixes:
        return ["I found no mistake that I am sure about."]
    parts = [_COUNT[len(fixes)]]
    for index, fix in enumerate(fixes):
        order = f"{_ORDER[index]} " if len(fixes) > 1 else ""
        heard = f"I heard <de>{sentence(fix.said)}</de> Better: <de>{sentence(fix.better)}</de>"
        parts.append(f"{order}{heard} {sentence(fix.why)}")
    return parts


def sentence(text: str) -> str:
    text = _first_up(text.strip())
    return text if text[-1:] in ".?!" else f"{text}."


def _first_up(text: str) -> str:
    return text[:1].upper() + text[1:]
