"""Puts a name together that somebody spells on the phone.

A single letter gets lost there, and S and F sound the same. "S wie Samuel" does not get lost. So the word counts and not
the letter in front of it: one recogniser wrote "a wie Richard", and that is an R.

In the alphabet of cities, the German standard since 2022, an Ä is "Umlaut Aachen". That arrived as "nord aachen", "laut
aachen" and "ungarn aachen". But an A is "A wie Aachen", so Aachen without a "wie" in front of it can only be an Ä.
"""

from __future__ import annotations

import re

_WORDS = re.compile(r"[a-zäöüß]+")
_AS_IN, _TWICE, _DOTTED = "wie", ("doppel", "zweimal"), "umlaut"
_DOTTED_CITIES = {"aachen": "ä", "offenbach": "ö", "unna": "ü"}
_DOTS = str.maketrans("aou", "äöü")
_AT_LEAST = 2  # letters, or nobody was spelling: "Hier ist Herr K."


def spelled(heard: str) -> str:
    """The letters in small print, or nothing if there are none."""
    words, letters, times = [*_WORDS.findall(heard.lower()), ""], "", 1
    at = 0
    while at < len(words) - 1:
        word, following = words[at : at + 2]
        letter, used = _letter(word, following)
        letters += letter * times
        times = 2 if word in _TWICE else 1 if letter else times
        at += used
    return letters if len(letters) >= _AT_LEAST else ""


def _letter(word: str, following: str) -> tuple[str, int]:
    """The letter that begins here, or none, and how many words that takes."""
    if word == _AS_IN and following and following != _DOTTED:
        return following[0], 2
    if word == _DOTTED and following and following not in _DOTTED_CITIES:
        return following[0].translate(_DOTS), 2
    if word in _DOTTED_CITIES:
        return _DOTTED_CITIES[word], 1
    return (word if len(word) == 1 and following != _AS_IN else ""), 1
