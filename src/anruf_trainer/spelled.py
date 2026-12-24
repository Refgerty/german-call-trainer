"""Puts a name together that somebody spells on the phone.

A single letter gets lost there, and S and F sound the same. "S wie Samuel" does not get lost. So the word counts and not
the letter in front of it: one recogniser wrote "a wie Richard", and that is an R.
"""

from __future__ import annotations

import re

_WORDS = re.compile(r"[a-zäöüß]+")
_AS_IN, _TWICE = "wie", ("doppel", "zweimal")
_AT_LEAST = 2  # letters, or nobody was spelling: "Hier ist Herr K."


def spelled(heard: str) -> str:
    """The letters in small print, or nothing if there are none."""
    words, letters, times = _WORDS.findall(heard.lower()), "", 1
    while words:
        first, as_in, example = (words + ["", "", ""])[:3]
        letter = example[:1] if as_in == _AS_IN else first if len(first) == 1 else ""
        letters += letter * times
        times = 2 if first in _TWICE else 1
        words = words[3 if as_in == _AS_IN and example else 1 :]
    return letters if len(letters) >= _AT_LEAST else ""
