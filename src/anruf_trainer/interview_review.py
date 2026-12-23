"""The review of a practice interview: what the answers still lack, and what of that can be proved.

The model proposes one strong moment, one weak answer and mistakes in the German. Code decides: the quotes are in the
caller's own turns, "there was no number" is dropped if there was one, a correction may not bring in another word for
the same thing, and how long an answer took is measured.

What they told and how they said it are two requests at the same time. In one, a long interview took 18 seconds to
read and up to 25. Apart, the first half is there after 5 or 6, and the second while the first is read aloud.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field
from quoteguard import tokenize

from .heard import Turn
from .interview import Interview
from .review import (
    HOW_TO_WRITE_A_MISTAKE,
    SURE_ENOUGH,
    WHAT_COUNTS,
    Checked,
    Fix,
    Good,
    Reason,
    Review,
    check,
    corrections,
    doubt,
    sentence,
)
from .speech import Lang, without_tags

TOO_LONG_SECONDS = 75
_WORDS_PER_SECOND = 2.2  # only for answers whose time was not measured
_SHORT_QUESTION = 8
_NEAR = 4  # turns before and after an answer that may belong to the same topic
WHAT_NEXT = "Do you want another round that starts with this question, a phone call, or stop here?"
WHAT_NEXT_WITHOUT_GAP = "Do you want another round with other questions, a phone call, or stop here?"
NOT_WEIGHED = "Sorry, I can't say anything about your answers right now."
NOT_CHECKED = "I could not check your German this time."

Lack = Literal["no_case", "no_own_part", "no_number", "no_ending", "not_answered"]
ADVICE: dict[Lack, str] = {
    "no_case": "That is general. Put one real case in it: where it was, what broke, and what you did.",
    "no_own_part": "I could not tell what you did yourself. Name the step that was yours.",
    "no_number": "There was no number in it. One number that you can explain makes the story real.",
    "no_ending": "I did not hear how it ended. Say what came out of it, also if it was not good.",
    "not_answered": "That was about something else. Answer the question first, in one sentence, then explain.",
}
_NUMBER = re.compile(
    r"\d|\b(?:zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|elf|zwölf|hälfte|drittel|viertel|doppelt|halb\w*)\b"
    r"|(?:zehn|zwanzig|dreißig|vierzig|fünfzig|sechzig|siebzig|achtzig|neunzig|hundert|tausend|million\w*|prozent)\b"
    r"|\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|dozen|half|third|quarter|twice|double)s?\b"
    r"|(?:teen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|percent)\b",
    re.IGNORECASE,
)


class Gap(BaseModel):
    turn: int = Field(description="number of the caller's turn that shows it best")
    said: str = Field(description="the caller's exact words from that turn, three to ten words")
    lack: Lack = Field(description="what was missing")


class Told(BaseModel):
    """What the answers were worth."""

    strong: Good | None = Field(description="the caller's words that would convince an interviewer most")
    gap: Gap | None = Field(description="the one topic where the answers stayed weakest; empty if every answer held")


class German(BaseModel):
    """How they were said."""

    fixes: list[Fix] = Field(description="mistakes in the German, the most useful one first; empty if there are none")


class Doubt(str, Enum):
    NUMBER_WAS_THERE = "the answer had a number"
    OTHER_WORD = "another word for the same thing is no correction"


@dataclass(frozen=True)
class CheckedTold:
    questions: int
    longest: float
    strong: Good | None
    gap: Gap | None
    asked: str  # the question of the weak answer
    quote_is_sure: bool
    dropped: tuple[tuple[str, Reason | Doubt], ...]


@dataclass(frozen=True)
class CheckedGerman:
    fixes: tuple[Fix, ...]
    dropped: tuple[tuple[str, Reason | Doubt], ...]


_HELD: dict[Lang, tuple[str, str, str]] = {  # the language, who the caller is, what is no answer
    "de": ("German", "The caller is learning German.", "Man sollte immer testen"),
    "en": ("English", "English is not the caller's first language.", "You should always test"),
}


def _about(interview: Interview) -> str:
    language, caller, _ = _HELD[interview.language]
    job = f"for this job: {interview.job}" if interview.job else "for the job they name in it"
    return f"""You review a practice job interview, held in {language} on the phone, {job}. {caller} \
You get it as numbered turns; "Other side" is the interviewer. Your review is read to the caller right after it."""


def told_instructions(interview: Interview) -> str:
    language, _, no_answer = _HELD[interview.language]
    return f"""{_about(interview)}

You look only at what they told, somebody else looks at their {language}. An interviewer believes a story: one real case, \
what the caller did themselves, a number, how it ended. Nobody believes advice such as "{no_answer}".
- strong: the words that would convince an interviewer most, four to twelve words that can stand alone, copied exactly. \
why: what makes them strong, one short plain English sentence of at most twelve words. Leave it out if there is nothing \
like that.
- gap: the one topic that stayed weakest, all answers about it taken together. What the caller added after a further \
question counts as said. The first question, who they are, counts as a topic, their own questions at the end do not. \
Leave it out if every answer held: never look for something to fill it.
  - turn and said: the answer where it shows best, copied exactly.
  - lack: no_case (only general words or advice, no real case), no_own_part (it stays unclear what the caller did \
themselves), no_number (a real case, but nothing to measure it by), no_ending (a real case, but not what came out of \
it), not_answered (they talked about something else)."""


def german_instructions(interview: Interview) -> str:
    return f"""{_about(interview)}

You look only at their German, somebody else looks at what they told.
{WHAT_COUNTS}
- In an interview also not: words from their trade, English ones too. "Ich will". "Wir" for "ich". "Ist gewesen" for \
"war". Anything a German could say like this, even if you would say it better. Most answers have no mistake at all.
What is left are plain mistakes: article, case, ending, the place of the verb, "haben" for "sein", a wrong small word.

How to write a mistake down
{HOW_TO_WRITE_A_MISTAKE}"""


_LEAVES = re.compile(
    r"auflegen|aufhören|schluss machen|wiederhören|wiedersehen|wiederschauen|tschüss|\b(?:good)?bye\b|hang up|(?:have|need) to go",
    re.IGNORECASE,
)
_AND_THANKS = re.compile(
    r"dank|keine fragen|schönen|bis (?:dann|bald|morgen)|thank|no (?:more )?questions|have a (?:nice|good)"
    r"|^\W*(?:ja|nein|gut|okay|alles klar|yes|no|all right)\W*$",
    re.IGNORECASE,
)
_A_GOODBYE_IS_SHORT = 15  # words


def the_talk(turns: Sequence[Turn]) -> Sequence[Turn]:
    """The interview without its end: "Ich muss jetzt auflegen." is not a bad answer to the last question."""
    end = len(turns)
    while end and (turns[end - 1].speaker == "other" or _is_goodbye(turns[end - 1].text)):
        end -= 1
    return turns[:end]


def _is_goodbye(text: str) -> bool:
    """Nothing but a goodbye: "Man muss immer testen. Tschüss." still has an answer in it."""
    if len(tokenize(text)) > _A_GOODBYE_IS_SHORT or not _LEAVES.search(text):
        return False
    sentences = [part for part in re.split(r"[.!?]+", text) if part.strip()]
    return all(_LEAVES.search(part) or _AND_THANKS.search(part) for part in sentences)


def check_german(german: German, turns: Sequence[Turn], floor: float = SURE_ENOUGH) -> CheckedGerman:
    """Keeps only the mistakes that the caller did make."""
    plain = [fix for fix in german.fixes if not _brings_another_word(fix)]
    checked: Checked = check(Review(reached=True, good=None, fixes=plain), turns, floor)
    taste = ((fix.said, Doubt.OTHER_WORD) for fix in german.fixes if fix not in plain)
    return CheckedGerman(checked.fixes, (*taste, *checked.dropped))


def check_told(told: Told, turns: Sequence[Turn], floor: float = SURE_ENOUGH) -> CheckedTold:
    """Keeps only what can be shown in the turns."""
    turns = the_talk(turns)
    quoted: Checked = check(Review(reached=True, good=told.strong, fixes=[]), turns, floor)
    dropped: list[tuple[str, Reason | Doubt]] = [*quoted.dropped]
    gap, sure = told.gap, False
    if gap:
        reason = doubt(gap.said, gap.turn, turns, floor)
        sure = reason is None
        if reason in (Reason.NOT_SURE, Reason.TOO_LONG):
            reason = None  # the words are there, only not fit to be read aloud
        if not reason and gap.lack == "no_number" and _number_near(gap.turn, turns):
            reason = Doubt.NUMBER_WAS_THERE
        if reason:
            dropped.append((gap.said, reason))
            gap = None
    answers = _answers(turns)
    return CheckedTold(
        questions=_questions(turns),
        longest=max((_seconds(answer) for _, answer in answers), default=0.0),
        strong=quoted.good,
        gap=gap,
        asked=_question_before(gap.turn, turns) if gap else "",
        quote_is_sure=sure,
        dropped=tuple(dropped),
    )


def _number_near(number: int, turns: Sequence[Turn]) -> bool:
    """Also a little before and after: better no claim than a wrong one."""
    near = turns[max(0, number - 1 - _NEAR) : number + _NEAR]
    return any(_NUMBER.search(turn.text) for turn in near if turn.speaker == "caller")


def _question_before(number: int, turns: Sequence[Turn]) -> str:
    """What the caller had been asked. A short question needs the sentence before it to be understood."""
    asked = next((without_tags(turn.text) for turn in reversed(turns[: number - 1]) if turn.speaker == "other"), "")
    sentences = re.findall(r"[^.!?]+[.!?]+", asked)
    last = max((i for i, text in enumerate(sentences) if text.endswith("?")), default=None)
    if last is None:
        return ""
    alone = len(tokenize(sentences[last])) >= _SHORT_QUESTION or last == 0 or len(tokenize(sentences[last - 1])) < 3
    return "".join(sentences[last if alone else last - 1 : last + 1]).strip()


# Words that carry the grammar. A correction may swap these, but not the words that carry the meaning.
_SMALL = frozenset(
    """der die das den dem des ein eine einen einem einer eines kein keine keinen keinem keiner keines
    ich mich mir du dich dir er ihn ihm sie ihr ihnen es wir uns euch man sich mein meine meinen meinem meiner meines
    dein deine deinen deinem deiner sein seine seinen seinem seiner unser unsere unseren unserem unserer ihre ihren ihrem ihrer
    dieser diese dieses diesen diesem welcher welche welches welchen welchem was wer wen wem wo wohin woher wie wann warum
    an am ans auf aus bei beim bis durch für gegen hinter in im ins mit nach neben ohne seit über um unter vom von vor
    während wegen zu zum zur zwischen ab
    und oder aber denn sondern weil dass ob wenn als damit nachdem bevor obwohl deshalb
    nicht nichts noch schon nur auch so dann da dort hier
    bin bist ist sind seid war waren gewesen habe hast hat haben hatte hatten gehabt werde wirst wird werden wurde wurden
    worden geworden kann können konnte konnten muss müssen musste mussten soll sollen sollte sollten darf dürfen durfte
    möchte möchten wäre wären hätte hätten würde würden""".split()
)
_SAME_START = 0.6


def _brings_another_word(fix: Fix) -> bool:
    """ "passiert" for "aufgetreten" is a matter of taste, "Jahr" for "Jahren" is a mistake."""
    said = tokenize(fix.said)
    return any(word not in _SMALL and not any(_related(word, old) for old in said) for word in tokenize(fix.better))


def _related(word: str, other: str) -> bool:
    """The same word with another ending or prefix: "Zimmer" and "Zimmern", "gehen" and "gegangen"."""
    if word == other:
        return True
    shared = SequenceMatcher(None, word, other, autojunk=False).find_longest_match().size
    return shared >= max(3, _SAME_START * min(len(word), len(other)))


def _answers(turns: Sequence[Turn]) -> list[tuple[Turn, tuple[Turn, ...]]]:
    """Every question with what the caller said before the next one."""
    found: list[tuple[Turn, tuple[Turn, ...]]] = []
    for turn in turns:
        if turn.speaker == "other":
            found.append((turn, ()))
        elif found:
            question, answer = found[-1]
            found[-1] = (question, (*answer, turn))
    return [(question, answer) for question, answer in found if answer]


def _questions(turns: Sequence[Turn]) -> int:
    """How many questions got an answer. "Tell me about it." is one, "Take your time." in between is not a new one, and
    what the interviewer says when the caller asks something is none."""
    answered, open_question, caller_asked = 0, False, False
    for turn in turns:
        if turn.speaker == "caller":
            answered += open_question
            open_question, caller_asked = False, "?" in turn.text
        else:
            open_question = open_question or "?" in turn.text or not caller_asked
    return answered


def _seconds(answer: Sequence[Turn]) -> float:
    return sum(turn.seconds or len(tokenize(turn.text)) / _WORDS_PER_SECOND for turn in answer)


def aloud_told(checked: CheckedTold, language: Lang = "de") -> str:
    """The first half as it is spoken, German parts tagged for the German voice."""

    def quoted(text: str) -> str:
        return f"<de>{text}</de>" if language == "de" else text

    questions = "one question" if checked.questions == 1 else f"{checked.questions} questions"
    parts = [f"That was {questions}."]
    if checked.strong:
        parts.append(f"This was strong: {quoted(sentence(checked.strong.said))} {sentence(checked.strong.why)}")
    if gap := checked.gap:
        said = f" You said: {quoted(sentence(gap.said))}" if checked.quote_is_sure else ""
        question = f" The question was: {quoted(checked.asked)}" if checked.asked else ""
        parts.append(f"One answer to practise again.{question}{said} {ADVICE[gap.lack]}")
    if checked.longest > TOO_LONG_SECONDS:
        parts.append(
            f"Your longest answer took about {round(checked.longest, -1):.0f} seconds. Stay under a minute, then stop "
            "and wait for the next question."
        )
    return " ".join(parts)


def aloud_german(checked: CheckedGerman | None, weak_question: str | None) -> str:
    """The second half, and what can come next."""
    parts = corrections(checked.fixes) if checked else [NOT_CHECKED]
    return " ".join([*parts, what_next(weak_question)])


def what_next(weak_question: str | None) -> str:
    return WHAT_NEXT if weak_question else WHAT_NEXT_WITHOUT_GAP
