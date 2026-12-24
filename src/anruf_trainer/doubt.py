"""Two recognisers wrote down the same answer. If they do not agree, one of them is wrong, and it pays to ask back.

On a phone line one recogniser alone gets a name, a date or a number wrong in more than a quarter of the answers, and
nobody notices. Two seldom mishear in the same way: see bench/doubt.py for what is still wrong when both agree, and
bench/second_time.py for what arrives after the other side has asked back.
"""

from __future__ import annotations

import re

from .dictated import BIRTH, PHONE
from .german import digits, tokens
from .spelled import spelled

NAME, TIME = "name", "appointment"
_ASKS_FOR = {
    PHONE: re.compile(r"\b(telefon|handy|mobil|rückruf)?nummer\b", re.IGNORECASE),
    BIRTH: re.compile(r"\bgeburts(datum|tag)\b|\bgeboren\b", re.IGNORECASE),
    TIME: re.compile(r"\bpasst\b|\bwelche[rn] tag\b|\bwann\b|\btermin\b|\buhrzeit\b", re.IGNORECASE),
    NAME: re.compile(r"\b(vor|nach|familien)?namen?\b|\bheißen sie\b|\bbuchstabier", re.IGNORECASE),
}
_DAYS = frozenset(tokens("montag dienstag mittwoch donnerstag freitag samstag sonnabend sonntag heute morgen übermorgen"))
NO_AS_NINE = re.compile(r"\s*(neun|nine|9)\W*(?=null|0)", re.IGNORECASE)
# One recogniser writes these down and the other one leaves them out. They never change what the answer means.
_SMALL = frozenset(
    tokens("äh ähm hm ja also so und guten tag morgen hallo der die das dem den am um vom von ist bin ich mein name")
)


def asked_about(question: str) -> str | None:
    """What the answer will be about, if it is something to write down. People answer the last question first."""
    last = {what: max((hit.end() for hit in sign.finditer(question)), default=0) for what, sign in _ASKS_FOR.items()}
    what = max(last, key=lambda name: last[name])
    return what if last[what] else None


def doubtful(asked: str | None, first: str, second: str) -> bool:
    """Do the two disagree about the thing that was asked for? Without a second opinion there is no doubt."""
    if asked is None or not first.strip() or not second.strip():
        return False
    return _what_counts(asked, first) != _what_counts(asked, second)


def second_time(asked: str | None, first: str, second: str) -> str:
    """The answer after asking back, where it can be read more clearly than it was written down. Otherwise nothing.

    The second recogniser gets a spelled name right far more often than the one that leads the conversation. And a "Nein" in
    front of a number arrives as "neun": then the caller seems to have one digit more.
    """
    if asked == NAME and (letters := spelled(second) or spelled(first)):
        return f"{letters.capitalize()}: {', '.join(letters.upper())}."
    if asked == PHONE and (no := NO_AS_NINE.match(first)):
        return f"Nein. {digits(first[no.end() :])}."
    return ""


def _what_counts(asked: str, answer: str) -> str | list[str]:
    if asked == PHONE:
        return digits(answer)
    if asked in (BIRTH, TIME):
        return [_short(word) for word in tokens(answer) if word.isdigit() or word in _DAYS]
    return [word for word in tokens(answer) if word not in _SMALL]


def _short(word: str) -> str:
    """"03" is the month 3."""
    return str(int(word)) if word.isdigit() else word
