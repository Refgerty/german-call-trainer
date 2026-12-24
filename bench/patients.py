"""What patients say when they call a practice, with the one thing in [brackets] that has to arrive.

Nobody in here exists. The phone numbers are the ones that the Bundesnetzagentur keeps free for films, so a
mistake in this test never rings at somebody's home.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from anruf_trainer.dictated import BIRTH, PHONE
from anruf_trainer.german import digits, tokens

NAME, TIME, MEDICINE, ANSWER = "name", "appointment", "medicine", "yes or no"
SLOWLY = "slowly"
_SAID = {
    NAME: (
        "Guten Tag, hier ist [Yılmaz].",
        "Mein Name ist [Kowalski].",
        "Hier spricht [Schneider], guten Morgen.",
        "Mein Name ist Fatma [Öztürk].",
        "Ich rufe für meine Mutter an, Frau [Lehmann].",
        "Hier ist [Wegner], ich bin bei Ihnen in Behandlung.",
        "Ich heiße [Hoffmann].",
        "Es geht um meinen Vater, Herrn [Petrović].",
        "Guten Morgen, [Demir] ist mein Name.",
        "Hier ist [Krause], ich hatte schon angerufen.",
        "Mein Name ist [Bäcker], ich bin neu bei Ihnen.",
        "Hier ist Frau [Jansen] aus der Gartenstraße.",
    ),
    BIRTH: (
        "Geboren am [dritten Mai neunzehnhundertneunzig].",
        "Ich bin am [siebzehnten November neunzehnhundertvierundsiebzig] geboren.",
        "Mein Geburtsdatum ist der [einundzwanzigste erste achtundsechzig].",
        "Der [zwölfte zwölfte fünfundfünfzig].",
        "Das ist der [zweite Juli zweitausendeins].",
        "Geboren bin ich am [dreißigsten Juni neunzehnhundertdreiundachtzig].",
        "Am [neunten neunten neunundneunzig].",
        "Meine Tochter ist am [achtundzwanzigsten Februar zweitausendneunzehn] geboren.",
        "Ich bin vom [vierzehnten dritten zweiundsechzig].",
        "Am [ersten April neunzehnhundertsiebenundvierzig].",
    ),
    PHONE: (
        "Meine Nummer ist [null drei null, zwei drei eins zwei fünf, vier acht sieben].",
        "Ja, die [null eins sieben eins, drei neun zwei null null, sechs vier].",
        "Sie erreichen mich unter [null zwei zwei eins, vier sieben eins null, drei neun zwei].",
        "Das ist die [null vier null, sechs sechs neun sechs neun, fünf eins acht].",
        "Meine Nummer ist die [null acht neun, neun neun neun neun acht, sieben zwei sechs].",
        "Rufen Sie mich zurück unter [null sechs neun, neun null null null neun, eins fünf drei].",
        "Die Handynummer ist [null eins sieben sechs, null vier null sechs neun null, acht fünf].",
        "Das wäre die [null zwei zwei eins, siebenundvierzig zehn, fünfundsechzig acht].",
        "Moment, [null dreißig, dreiundzwanzig zwölf, sechsundfünfzig null neun].",
        "Meine Nummer ist [null vier null, sechs sechs neun sechs neun, zwo null zwo].",
    ),
    TIME: (
        "Ja, [Donnerstag um Viertel nach zehn] passt.",
        "[Dienstag um halb neun] wäre gut.",
        "Geht auch [Mittwoch um vierzehn Uhr dreißig]?",
        "Ich nehme den Termin am [Montag um acht Uhr fünfzehn].",
        "Lieber am [Freitag um elf Uhr].",
        "Ich möchte den Termin am [fünfzehnten Januar] absagen.",
        "Können wir den Termin auf den [siebten Februar] verschieben?",
        "Dann am [zwanzigsten um Viertel vor neun].",
        "Nein, nicht am Dienstag, am [Donnerstag].",
        "Der [Dienstag um neun] passt mir.",
    ),
    MEDICINE: (
        "Ich brauche ein Rezept für [Ramipril fünf Milligramm].",
        "Ich brauche wieder [Metformin tausend].",
        "Ein Rezept für [Ibuprofen sechshundert], bitte.",
        "Ich nehme [Bisoprolol zwei Komma fünf].",
        "[Pantoprazol vierzig], wie immer.",
        "Meine Mutter braucht [Candesartan acht Milligramm].",
        "Es geht um [Simvastatin zwanzig].",
        "Ich habe keine Tabletten mehr, [Torasemid zehn].",
    ),
    ANSWER: (
        "[Nein].",
        "[Ja].",
        "[Nein], danke.",
        "[Ja], gern.",
        "[Doch], das stimmt.",
        "Das ist [nicht] dringend.",
        "Ich war noch [nie] bei Ihnen.",
        "Ich habe [keine] Überweisung.",
        "[Gesetzlich].",
        "Ich bin [privat] versichert.",
    ),
}
# Somebody who reads a number out makes a break after every group.
_IN_GROUPS = (
    (PHONE, "null drei null ... zwei drei eins zwei fünf ... vier acht sieben"),
    (PHONE, "null eins sieben eins ... drei neun zwei ... null null sechs vier"),
    (PHONE, "null zwei zwei eins ... vier sieben eins null ... drei neun zwei"),
    (PHONE, "null eins sieben sechs ... null vier null ... sechs neun null ... acht fünf"),
    (BIRTH, "dritter Mai ... neunzehnhundertneunzig"),
    (NAME, "Kowalski ... Maria Kowalski"),
)
_ALSO = {"yilmaz": "yilmas", "lehmann": "lehman", "petrovic": "petrowitsch petrovitsch petrovich", "backer": "becker"} | {
    "hoffmann": "hofmann hoffman hofman", "jansen": "janssen",
}  # fmt: skip; names that sound the same


@dataclass(frozen=True)
class Said:
    """One sentence. `text` is what is spoken, `part` is what must arrive, `asked` is what the practice wanted to know."""

    name: str
    kind: str
    text: str
    part: str
    asked: str


def _sentences() -> tuple[Said, ...]:
    said = [
        Said(f"{kind} {number}", kind, re.sub(r"[\[\]]", "", marked), re.search(r"\[(.+)\]", marked).group(1), kind)
        for kind, sentences in _SAID.items()
        for number, marked in enumerate(sentences, 1)
    ]
    slow = [Said(f"{SLOWLY} {n}", SLOWLY, text, text.replace(" ...", ""), asked) for n, (asked, text) in enumerate(_IN_GROUPS, 1)]
    return (*said, *slow)


SENTENCES = _sentences()
ARRIVED, CHANGED, MISSING = "arrived", "changed", "missing"


def outcome(said: Said, heard: str) -> str:
    """Did the part arrive? If not: does something else stand there, or is there a gap that can be noticed?"""
    if said.kind == PHONE:
        wanted, got = digits(said.part), digits(heard)
        return ARRIVED if wanted == got else CHANGED if len(got) >= len(wanted) else MISSING
    wanted, sentence, got = (_short_years(tokens(text)) for text in (said.part, said.text, heard))
    start = next(i for i in range(len(sentence)) if sentence[i : i + len(wanted)] == wanted)
    there = aligned(sentence, got)[start : start + len(wanted)]
    pairs = [(want, have) for want, have in zip(wanted, there, strict=True) if want != "um"]  # "Montag und neun" has arrived
    if all(_same(want, have) for want, have in pairs):
        return ARRIVED
    return MISSING if any(have is None for _, have in pairs) else CHANGED


def _short_years(words: list[str]) -> list[str]:
    """"03" is the month 3. In a phone number the zero counts, there `digits` is used."""
    return [str(int(word)) if word.isdigit() else word for word in words]


def _same(wanted: str, got: str | None) -> bool:
    return got is not None and (wanted == got or got in _ALSO.get(wanted, "").split())


def aligned(wanted: list[str], got: list[str]) -> list[str | None]:
    """For each wanted word the one that was written in its place, or None if there is nothing."""
    cost = [[i + j if i == 0 or j == 0 else 0 for j in range(len(got) + 1)] for i in range(len(wanted) + 1)]
    for i in range(1, len(wanted) + 1):
        for j in range(1, len(got) + 1):
            replaced = cost[i - 1][j - 1] + (not _same(wanted[i - 1], got[j - 1]))
            cost[i][j] = min(replaced, cost[i - 1][j] + 1, cost[i][j - 1] + 1)
    there: list[str | None] = [None] * len(wanted)
    i, j = len(wanted), len(got)
    while i and j:
        if cost[i][j] == cost[i - 1][j - 1] + (not _same(wanted[i - 1], got[j - 1])):
            i, j = i - 1, j - 1
            there[i] = got[j]
        elif cost[i][j] == cost[i - 1][j] + 1:
            i -= 1
        else:
            j -= 1
    return there


def errors(said: str, heard: str) -> tuple[int, int]:
    """Wrong, missing and added words, and how many words there were."""
    wanted, got = _short_years(tokens(said)), _short_years(tokens(heard))
    row = list(range(len(got) + 1))
    for i, want in enumerate(wanted, 1):
        before, row[0] = row[0], i
        for j, have in enumerate(got, 1):
            before, row[j] = row[j], min(before + (not _same(want, have)), row[j] + 1, row[j - 1] + 1)
    return row[-1], len(wanted)

