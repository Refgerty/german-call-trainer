"""The other side asked back. Does the right thing arrive the second time?

    python bench/second_time.py                          # reads bench/runs/second_time.json, needs no key
    python bench/second_time.py --record --line phone    # says everything once more, a few minutes

Everybody says it again, and a name in four more ways: letter by letter, and with a word for each letter. The word comes from
the spelling alphabet that everybody knows, from the one with cities that replaced it in 2022 (DIN 5009), or from the caller.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from dataclasses import replace
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src"), str(Path(__file__).resolve().parents[1])]

from anruf_trainer.dictated import PHONE
from anruf_trainer.doubt import NO_AS_NINE, doubtful
from anruf_trainer.german import plain
from anruf_trainer.spelled import spelled
from bench.doubt import FIRST, SECOND, written
from bench.patients import ANSWER, ARRIVED, NAME, SENTENCES, SLOWLY, Said, outcome

RUN = Path(__file__).with_name("runs") / "second_time.json"
AGAIN, LETTERS, WORDS, CITIES, OWN_WORDS = (
    "says it again", "letter by letter", "with the spelling alphabet", "with the alphabet of cities", "with words of their own"
)  # fmt: skip
LINES = ("phone", "street")
_LETTERS = dict(zip("abcdefghijklmnopqrstuvwxyzäöü", (
    "A Be Ze De E Eff Ge Ha I Jott Ka Ell Emm Enn O Pe Ku Err Ess Te U Vau We Ix Ypsilon Zett Ä Ö Ü".split()
), strict=True))  # fmt: skip
_ALPHABET = dict(zip("abcdefghijklmnopqrstuvwxyzäöü", (
    "Anton Berta Cäsar Dora Emil Friedrich Gustav Heinrich Ida Julius Kaufmann Ludwig Martha Nordpol Otto Paula Quelle Richard "
    "Samuel Theodor Ulrich Viktor Wilhelm Xanthippe Ypsilon Zacharias Ärger Ökonom Übermut".split()
), strict=True))  # fmt: skip
_CITIES = dict(zip("abcdefghijklmnopqrstuvwxyz", (
    "Aachen Berlin Chemnitz Düsseldorf Essen Frankfurt Goslar Hamburg Ingelheim Jena Köln Leipzig München Nürnberg Offenbach "
    "Potsdam Quickborn Rostock Salzwedel Tübingen Unna Völklingen Wuppertal Xanten Ypsilon Zwickau".split()
), strict=True))  # fmt: skip
_DOTTED = {"ä": "Umlaut Aachen", "ö": "Umlaut Offenbach", "ü": "Umlaut Unna"}
_FIRST_IDEA = dict(zip("abcdefghijklmnopqrstuvwxyzäöü", (
    "Anna Bernd Claudia Daniel Eva Felix Georg Hans Ina Jana Karl Lisa Maria Nina Olaf Peter Quark Robert Susanne Tom Uwe "
    "Vera Walter Xaver Yvonne Zebra Äpfel Öl Übung".split()
), strict=True))  # fmt: skip


def ways(said: Said) -> dict[str, str]:
    """What the caller says the second time, by the way of saying it."""
    part = said.part.replace(", ", " ... ") if said.kind == PHONE else said.part
    texts = {AGAIN: f"Nein, {part}."}
    if said.kind == NAME:
        letters = said.part.lower().replace("ı", "i").replace("ć", "c")
        texts[LETTERS] = ", ".join(_LETTERS[letter] for letter in letters) + "."
        for way, words in ((WORDS, _ALPHABET), (OWN_WORDS, _FIRST_IDEA)):
            texts[way] = ", ".join(f"{letter.upper()} wie {words[letter]}" for letter in letters) + "."
        texts[CITIES] = ", ".join(_DOTTED.get(letter) or f"{letter.upper()} wie {_CITIES[letter]}" for letter in letters) + "."
    return texts


def asked_again() -> list[tuple[Said, str, str]]:
    """Every sentence with something in it that the other side can ask back about."""
    return [(said, way, text) for said in SENTENCES if said.kind not in (ANSWER, SLOWLY) for way, text in ways(said).items()]


def arrived(said: Said, way: str, heard: str) -> bool:
    if way == AGAIN:
        return outcome(replace(said, text=ways(said)[AGAIN].replace(" ...", "")), heard) == ARRIVED
    return plain(spelled(heard)) == plain(said.part)


def second_answers(line: str, run: Path = RUN) -> dict[str, dict]:
    """What both recognisers wrote, by the way of saying it, the sentence and the voice."""
    return json.loads(run.read_text(encoding="utf-8"))["heard"][line]


def names_that_arrive(line: str, second_recogniser: bool = True) -> dict[str, tuple[int, int]]:
    """For every way of saying a name again: how many arrived, of how many."""
    names, counted = [said for said in SENTENCES if said.kind == NAME], {}
    for way in ways(names[0]):
        heard = second_answers(line)[way]
        right = [arrived(said, way, both[second_recogniser]) for said in names for both in heard[said.name].values()]
        counted[way] = (sum(right), len(right))
    return counted


def names_in_the_end(line: str, way: str = WORDS) -> tuple[int, int, int]:
    """How many names were right at once, how many are right after asking back where the two disagreed, and of how many."""
    first, second, again = written(FIRST, line), written(SECOND, line), second_answers(line)[way]
    at_once, in_the_end = [], []
    for said in (said for said in SENTENCES if said.kind == NAME):
        for voice, (heard, *_) in first[said.name].items():
            asked = doubtful(said.asked, heard, second[said.name][voice][0])
            at_once.append(outcome(said, heard) == ARRIVED)
            in_the_end.append(arrived(said, way, again[said.name][voice][1]) if asked else at_once[-1])
    return sum(at_once), sum(in_the_end), len(at_once)


def noes_heard_as_nine(line: str) -> tuple[int, int]:
    """"Nein, null drei null": how often did one of the two write "neun null drei null"?"""
    again = second_answers(line)[AGAIN]
    texts = [text for said in SENTENCES if said.kind == PHONE for both in again[said.name].values() for text in both]
    return sum(NO_AS_NINE.match(text) is not None for text in texts), len(texts)


def shown() -> str:
    rows = [f"{'names, the second time':28}" + "".join(f"{line:>10}" for line in LINES)]
    counts = {line: names_that_arrive(line) for line in LINES}
    rows += [f"{way:28}" + "".join(f"{'{} / {}'.format(*counts[line][way]):>10}" for line in LINES) for way in counts[LINES[0]]]
    more = {
        "right at once": lambda line: names_in_the_end(line)[::2],
        "right after asking back": lambda line: names_in_the_end(line)[1:],
        "a Nein that became a nine": noes_heard_as_nine,
    }
    rows += [f"{what:28}" + "".join(f"{'{} / {}'.format(*count(line)):>10}" for line in LINES) for what, count in more.items()]
    return "\n".join(rows)


async def record(line: str, only: list[str], out: Path) -> None:
    import aiohttp

    from bench.ears import KEY, flux, nova
    from bench.phone import spoken
    from bench.words import NOISE, VOICES, Version, on_the_line

    few, now = asyncio.Semaphore(40), Version()

    async def both(http: aiohttp.ClientSession, sound) -> list[str]:
        async with few:
            first = await flux(http, sound, now.languages, now.terms)
        return [first.text, await nova(http, sound, "de", few)]

    cases = [(said, way, text, voice) for said, way, text in asked_again() if way in only for voice in VOICES]
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=600)) as http:
        voices = await asyncio.gather(*(spoken(http, KEY, voice, text, pause=0.8) for *_, text, voice in cases))
        heard = await asyncio.gather(*(both(http, on_the_line(voice, NOISE[line])) for voice in voices))
    lines = json.loads(out.read_text(encoding="utf-8"))["heard"] if out.exists() else {}
    lines[line] = {way: said for way, said in lines.get(line, {}).items() if way not in only}
    for (said, way, _, voice), texts in zip(cases, heard, strict=True):
        lines[line].setdefault(way, {}).setdefault(said.name, {})[voice.split("-")[2]] = texts
    out.parent.mkdir(parents=True, exist_ok=True)
    everything = {"version": "second time", "date": time.strftime("%Y-%m-%d"), "heard": lines}
    out.write_text(json.dumps(everything, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{line}: {len(cases)} recordings")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--line", choices=LINES, default="phone")
    parser.add_argument("--way", nargs="+", default=[AGAIN, LETTERS, WORDS, CITIES, OWN_WORDS])
    parser.add_argument("--out", type=Path, default=Path("/out/runs/second_time.json"))
    args = parser.parse_args()
    asyncio.run(record(args.line, args.way, args.out)) if args.record else print(shown())
