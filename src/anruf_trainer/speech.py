"""One line of speech, two languages.

The model writes plain text and marks the parts that belong to the other language:
`<de>...</de>` inside English speech, `<en>...</en>` inside German speech. A German sentence read by
an English voice is hard to understand and impossible to repeat, so every part goes to a voice of
its own language. The text arrives in small pieces while the model is still writing, and a tag may
be cut in half between two pieces.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

Lang = Literal["de", "en"]

_TAGS = ("<de>", "</de>", "<en>", "</en>")
_TAG = re.compile("|".join(re.escape(tag) for tag in _TAGS), re.IGNORECASE)
_NOT_SPOKEN = re.compile(r"[*_#`]+")


@dataclass(frozen=True)
class Run:
    """A stretch of text in one language."""

    lang: Lang
    text: str


class Splitter:
    """Turns a stream of text pieces into runs of one language each."""

    def __init__(self, base: Lang) -> None:
        self._open: tuple[Lang, ...] = (base,)
        self._held = ""

    def feed(self, piece: str) -> list[Run]:
        text = self._held + piece
        cut = _start_of_half_tag(text)
        self._held = text[cut:]
        return self._split(text[:cut])

    def close(self) -> list[Run]:
        """What is still held back turned out not to be a tag: it is spoken as it is."""
        text, self._held = self._held, ""
        return self._split(text)

    def _split(self, text: str) -> list[Run]:
        runs: list[Run] = []
        position = 0
        for match in _TAG.finditer(text):
            runs += self._run(text[position : match.start()])
            self._step(match.group(0).lower())
            position = match.end()
        return runs + self._run(text[position:])

    def _run(self, text: str) -> list[Run]:
        spoken = _NOT_SPOKEN.sub("", text)
        return [Run(self._open[-1], spoken)] if spoken else []

    def _step(self, tag: str) -> None:
        lang: Lang = "de" if "de" in tag else "en"
        if not tag.startswith("</"):
            self._open = (*self._open, lang)
        elif len(self._open) > 1 and self._open[-1] == lang:
            self._open = self._open[:-1]


def split(text: str, base: Lang) -> list[Run]:
    """All runs of a finished text, neighbours of the same language joined, blanks dropped."""
    splitter = Splitter(base)
    joined: list[Run] = []
    for run in splitter.feed(text) + splitter.close():
        if joined and joined[-1].lang == run.lang:
            joined[-1] = Run(run.lang, joined[-1].text + run.text)
        else:
            joined.append(run)
    return [Run(run.lang, run.text.strip()) for run in joined if run.text.strip()]


def without_tags(text: str) -> str:
    return _TAG.sub("", text)


def _start_of_half_tag(text: str) -> int:
    """Where the text ends with the beginning of a tag; its full length if it does not."""
    start = text.rfind("<")
    if start < 0:
        return len(text)
    tail = text[start:].lower()
    unfinished = any(tag.startswith(tail) and tag != tail for tag in _TAGS)
    return start if unfinished else len(text)
