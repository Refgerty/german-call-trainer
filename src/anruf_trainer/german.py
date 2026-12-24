"""One spelling for things that mean the same on the phone.

A recogniser writes "null eins sieben", "0 1 7" or "017", and "halb neun", "8:30" or "acht Uhr dreißig". For the person
who has to call back all of these are the same, so they have to look the same before anything is compared.
"""

from __future__ import annotations

import re
import unicodedata

_ONES = {"ein": 1, "zwei": 2, "zwo": 2, "drei": 3, "vier": 4, "funf": 5, "sechs": 6, "sieben": 7, "acht": 8, "neun": 9}
_TEENS = {"zehn": 10, "elf": 11, "zwolf": 12, "sechzehn": 16, "siebzehn": 17} | {
    f"{word}zehn": 10 + number for word, number in _ONES.items() if number not in (1, 2, 6, 7)
}
_TENS = {"zwanzig": 20, "dreissig": 30, "vierzig": 40, "funfzig": 50, "sechzig": 60, "siebzig": 70, "achtzig": 80, "neunzig": 90}
_SMALL = {"null": 0, "eins": 1} | _ONES | _TEENS
_BELOW_100 = _SMALL | _TENS | {f"{one}und{ten}": _ONES[one] + _TENS[ten] for one in _ONES for ten in _TENS}
_ALONE = {word: number for word, number in _BELOW_100.items() if word != "ein"}  # "ein Termin" is not a number
_ORDINALS = {"erst": 1, "dritt": 3, "siebt": 7, "acht": 8}
_MONTHS = "januar februar marz april mai juni juli august september oktober november dezember".split()
_SAME = {"mg": "milligramm", "janner": "1", "montags": "montag"} | {month: str(i) for i, month in enumerate(_MONTHS, 1)}
_BIG = re.compile(r"(?:(?P<thousands>\w*?)tausend)?(?:und)?(?:(?P<hundreds>\w*?)hundert)?(?:und)?(?P<rest>\w*)")
_PARTS = re.compile(r"\d+|[a-z]+")


def plain(text: str) -> str:
    """Lower case, without the dots: "Öztürk" and "Ozturk" sound the same to whoever looks for the file."""
    text = text.lower().replace("ß", "ss").replace("ı", "i")
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def number(word: str) -> int | None:
    """What a word of `plain` text counts to, also as in "am dritten", or None."""
    if word in _ALONE:
        return _ALONE[word]
    stem = re.sub(r"e[nrsm]?$", "", word)
    if stem != word:
        if stem in _ORDINALS:
            return _ORDINALS[stem]
        for ending, table in (("st", _BELOW_100), ("t", _SMALL)):
            if stem.endswith(ending) and stem[: -len(ending)] in table:
                return table[stem[: -len(ending)]]
        return None
    if "hundert" not in word and "tausend" not in word:
        return None
    thousands, hundreds, rest = _BIG.fullmatch(word).group("thousands", "hundreds", "rest")
    counted = [_BELOW_100.get(part or empty) for part, empty in ((thousands, "ein"), (hundreds, "ein"), (rest, "null"))]
    if None in counted:
        return None
    return counted[0] * 1000 * ("tausend" in word) + counted[1] * 100 * ("hundert" in word) + counted[2]


def tokens(text: str) -> list[str]:
    """The words in one spelling, numbers as digits, a time as hour and minutes."""
    text = re.sub(r"(?<=\d),(?=\d)", " komma ", plain(text))
    words = [_SAME.get(word, word) for word in _PARTS.findall(text)]
    words = [str(n) if (n := number(word)) is not None else word for word in words]
    return _times(_joined(words))


def _joined(words: list[str]) -> list[str]:
    """"neunzehnhundert neunzig" is one year, even if it was written as two words."""
    out: list[str] = []
    for word in words:
        if out and word.isdigit() and out[-1].isdigit() and len(word) <= 2 and word[0] != "0" and _round(out[-1]):
            out[-1] = str(int(out[-1]) + int(word))
        else:
            out.append(word)
    return out


def _round(written: str) -> bool:
    return len(written) == 4 and written.endswith("00")


def _times(words: list[str]) -> list[str]:
    out: list[str] = []
    rest = [word for word in words if word != "uhr"]
    while rest:
        first, second, third = (rest + ["", "", ""])[:3]
        hour = third if third.isdigit() else second
        if first == "halb" and second.isdigit():
            out, rest = [*out, str(int(second) - 1), "30"], rest[2:]
        elif first == "dreiviertel" and second.isdigit():
            out, rest = [*out, str(int(second) - 1), "45"], rest[2:]
        elif second in ("nach", "vor") and third.isdigit() and (first == "viertel" or first in ("5", "10", "20")):
            minutes = 15 if first == "viertel" else int(first)
            time = (int(hour), minutes) if second == "nach" else (int(hour) - 1, 60 - minutes)
            out, rest = [*out, *map(str, time)], rest[3:]
        else:
            out, rest = [*out, first], rest[1:]
    return out


def digits(text: str) -> str:
    """Only the digits, as you would dial them."""
    return "".join(word for word in tokens(text) if word.isdigit())
