"""Whoever reads out a number stops after every group. That is not the end of the answer.

"Null eins sieben eins ... drei neun zwei ...": the recogniser is sure each time that the turn is over, and the other side
would answer into the number. So it remembers what it asked for and waits for the next group until the number is complete.
Whoever spells a name stops after every letter, and nobody knows how many there are.
"""

from __future__ import annotations

import re

from .german import digits, tokens

PHONE, BIRTH, SPELLED = "phone number", "date of birth", "spelled name"
FOR_THE_NEXT_GROUP = 2.0  # seconds after the last word
_ASKS_FOR = {
    PHONE: re.compile(r"\b(telefon|handy|mobil|rückruf)?nummer\b", re.IGNORECASE),
    BIRTH: re.compile(r"\bgeburts(datum|tag)\b|\bgeboren\b", re.IGNORECASE),
    SPELLED: re.compile(r"\bbuchstabier", re.IGNORECASE),
}


def asked_for(words: str) -> str | None:
    """What the caller will read out piece by piece now. If there are two questions, people answer the last one."""
    last = {what: max((hit.end() for hit in sign.finditer(words)), default=0) for what, sign in _ASKS_FOR.items()}
    what = max(last, key=lambda name: last[name])
    return what if last[what] else None


def unfinished(asked: str | None, so_far: str) -> bool:
    """Is the number still missing something? Most German ones have 10 digits or more, a mobile one has 11.

    An answer without any digit counts as unfinished, too: the recogniser first wrote "Nur wieder bei Note" for "Null drei
    null" and was sure that this was all. The price is two seconds for whoever has a shorter number or says something else.
    """
    if not so_far.strip():
        return False
    if asked == PHONE:
        dialled = digits(so_far)
        return len(dialled) < (11 if dialled.startswith("01") else 10)
    if asked == BIRTH:
        return sum(word.isdigit() for word in tokens(so_far)) < 3  # day, month and year
    return asked == SPELLED
