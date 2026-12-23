"""What the line remembers while a call is running. Nothing here is written to disk."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from .heard import Turn, Word, aligned, heard_twice


class Call:
    def __init__(self) -> None:
        self._turns: tuple[Turn, ...] = ()
        self._words: tuple[Word, ...] = ()
        self._again: str | None = None  # None: nobody listens a second time
        self._practised: frozenset[str] = frozenset()
        self.topics: frozenset[str] = frozenset()  # what an interviewer has already asked about
        self.weak_questions: Mapping[str, str] = {}  # for each interview the one to begin its next round with

    @property
    def turns(self) -> tuple[Turn, ...]:
        """The turns of the practice that is running or has just ended."""
        return self._turns

    @property
    def evidence(self) -> tuple[Turn, ...]:
        """The same turns, as sure as two recognisers are together. This is what a review may build on."""
        return self._turns if self._again is None else heard_twice(self._turns, self._again)

    def begin(self, scenario_id: str) -> bool:
        """Starts a practice with an empty page; True if the caller has not had this one yet."""
        first = scenario_id not in self._practised
        self._practised |= {scenario_id}
        self._turns, self._words = (), ()
        self._again = None if self._again is None else ""
        return first

    def remember_weak(self, scenario_id: str, question: str) -> None:
        """The question to begin the next round with; none if every answer held."""
        others = {name: asked for name, asked in self.weak_questions.items() if name != scenario_id}
        self.weak_questions = {**others, scenario_id: question} if question else others

    def hear(self, words: Iterable[Word]) -> None:
        """Words from the recognition; they belong to the caller's next turn."""
        self._words = (*self._words, *words)

    def hear_again(self, text: str) -> None:
        """What the second recogniser wrote down."""
        self._again = f"{self._again or ''} {text}".strip()

    def caller_said(self, text: str) -> None:
        self._turns = (*self._turns, Turn("caller", text, aligned(text, self._words)))
        self._words = ()

    def other_said(self, text: str) -> None:
        self._turns = (*self._turns, Turn("other", text))
