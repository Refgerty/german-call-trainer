"""What was said on the call, and how sure the speech recognition was about each word.

It lives in memory for the length of the call and is never written to disk.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from difflib import SequenceMatcher
from typing import Literal

from quoteguard import Transcript, Verdict, tokenize, verify

Speaker = Literal["caller", "other"]
_HESITATIONS = frozenset({"äh", "ähm", "öh", "hm", "hmm", "mhm", "mm"})


@dataclass(frozen=True)
class Word:
    text: str
    sure: float
    start: float = 0.0  # seconds since the call began
    end: float = 0.0


@dataclass(frozen=True)
class Turn:
    speaker: Speaker
    text: str
    words: tuple[Word, ...] = ()

    @property
    def seconds(self) -> float:
        """How long it took to say, pauses included. 0 if the recognition gave no times."""
        return max(0.0, self.words[-1].end - self.words[0].start) if self.words else 0.0


def said_in(quote: str, turn: Turn) -> bool:
    """True if the turn holds the quote word for word."""
    if not tokenize(quote):
        return False
    report = verify(f'"{_plain(quote)}"', _transcript([turn]), claimed_speaker=turn.speaker, min_words=1)
    return bool(report.findings) and report.findings[0].verdict is Verdict.VERBATIM


def sureness(quote: str, turn: Turn) -> float:
    """How sure the recognition was about the least certain word of the quote, 0 if it is not there."""
    wanted = tokenize(quote)
    tokens = [(token, word.sure) for word in turn.words for token in tokenize(word.text)]
    best = 0.0
    for start in range(len(tokens) - len(wanted) + 1):
        window = tokens[start : start + len(wanted)]
        if wanted and [token for token, _ in window] == wanted:
            best = max(best, min(sure for _, sure in window))
    return best


def aligned(text: str, words: Sequence[Word]) -> tuple[Word, ...]:
    """The words that make up the text, or nothing if no stretch of them adds up to it."""
    wanted = tokenize(text)
    tokens = [tokenize(word.text) for word in words]
    for start in range(len(words) if wanted else 0):
        collected: list[str] = []
        for end in range(start, len(words)):
            collected += tokens[end]
            if collected == wanted:
                return tuple(words[start : end + 1])
            if len(collected) >= len(wanted):
                break
    return ()


def heard_twice(turns: Sequence[Turn], again: str) -> tuple[Turn, ...]:
    """The same turns, but a word that a second recogniser did not write down like this is not sure at all.

    Where only the second one heard a word, the first one lost it, and the words around the gap prove nothing.
    """
    words = {i: t.words or _words(t.text) for i, t in enumerate(turns) if t.speaker == "caller"}
    places = [(i, n, token) for i, spoken in words.items() for n, word in enumerate(spoken) for token in tokenize(word.text)]
    doubtful: set[tuple[int, int]] = set()
    for start, end, other in _differences([token for *_, token in places], tokenize(again)):
        doubtful |= {places[at][:2] for at in range(start, end)}
        if len(other) > end - start and not _HESITATIONS.issuperset(other):
            doubtful |= {places[at][:2] for at in _beside(end, [turn for turn, *_ in places])}
    return tuple(
        replace(turn, words=tuple(replace(w, sure=0.0) if (i, n) in doubtful else w for n, w in enumerate(words[i])))
        if i in words
        else turn
        for i, turn in enumerate(turns)
    )


def _differences(first: Sequence[str], second: Sequence[str]) -> Iterator[tuple[int, int, Sequence[str]]]:
    """Which words of the first the second one wrote differently, and how. "Onlineshop" and "Online-Shop" are the same."""
    for kind, start, end, other_start, other_end in SequenceMatcher(None, first, second, autojunk=False).get_opcodes():
        other = second[other_start:other_end]
        if kind != "equal" and "".join(first[start:end]) != "".join(other):
            yield start, end, other


def _beside(gap: int, turns: Sequence[int]) -> range:
    """The word after the gap, and between two turns also the one before: the lost word may belong to either."""
    inside_a_turn = 0 < gap < len(turns) and turns[gap - 1] == turns[gap]
    return range(gap if inside_a_turn else max(0, gap - 1), min(gap + 1, len(turns)))


def _words(text: str) -> tuple[Word, ...]:
    return tuple(Word(word, 1.0) for word in text.split())


def marked(turn: Turn, floor: float) -> str:
    """The turn as text, with every word below the floor followed by (?)."""
    if not turn.words:
        return turn.text
    return " ".join(f"{word.text} (?)" if word.sure < floor else word.text for word in turn.words)


def _transcript(turns: Iterable[Turn]) -> Transcript:
    return Transcript.from_turns([(turn.speaker, turn.text) for turn in turns])


def _plain(quote: str) -> str:
    """Quotation marks inside the quote would end it early."""
    return "".join(char for char in quote if char not in "\"“”„«»")

