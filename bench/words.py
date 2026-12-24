"""What different versions of the ears make of the same patients. The results go into files for bench/gate.py.

    python bench/words.py "today"                                   # over a phone, about a minute
    python bench/words.py "today" --line microphone street          # the same recordings on another line
    python bench/words.py "today" --only "phone number 5" --show    # one sentence again

Everything is said once by four synthetic voices and kept, so each version hears exactly the same sound.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from dataclasses import dataclass, replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import aiohttp
import numpy as np

from anruf_trainer.dictated import FOR_THE_NEXT_GROUP, unfinished
from anruf_trainer.engines import BOTH, GERMAN_ONLY, KEYTERMS
from bench.ears import KEY, Heard, at_16k, flux, nova
from bench.narrowband import through_a_phone
from bench.patients import ARRIVED, CHANGED, MISSING, SENTENCES, outcome
from bench.phone import RATE, spoken

VOICES = ("aura-2-elara-de", "aura-2-julius-de", "aura-2-viktoria-de", "aura-2-fabian-de")
NOISE = {"microphone": None, "phone": 25.0, "street": 10.0}
_AT_ONCE = 40
_TIMEOUT = 3.0  # after so much silence the turn is over in any case
_EARLY = 0.2  # seconds before the last sound
_BEFORE, _AFTER = 0.5, 1.5  # seconds of an open line around the words, with its noise
# What a practice would add. Three patients have names that sound like one of the doctors: Wegner, Krause, Jansen.
DOCTORS = ("Doktor Wagner", "Doktor Krüger", "Doktor Jensen")
MEDICINES = ("Ramipril", "Metformin", "Ibuprofen", "Bisoprolol", "Pantoprazol", "Candesartan", "Simvastatin", "Torasemid", "Überweisung", "Rezept")


@dataclass(frozen=True)
class Version:
    ears: str = "flux"
    languages: tuple[str, ...] = GERMAN_ONLY
    terms: tuple[str, ...] = KEYTERMS
    over: float = 0.8  # so sure that the turn is over
    numbers: bool = False  # knows that it asked for a number, and waits until the number is complete


VERSIONS = {
    "today": Version(),
    "today again": Version(),
    "answers sooner": Version(over=0.6),
    "waits for numbers": Version(numbers=True),
    "english too": Version(languages=BOTH),
    "no key terms": Version(terms=()),
    "doctors and medicines as key terms": Version(terms=KEYTERMS + DOCTORS + MEDICINES),
    "nova": Version(ears="nova", terms=()),
    "nova with doctors and medicines": Version(ears="nova", terms=DOCTORS + MEDICINES),
    "nova with medicines": Version(ears="nova", terms=MEDICINES),
}


def on_the_line(voice: np.ndarray, noise: float | None) -> np.ndarray:
    open_line = np.concatenate([np.zeros(int(RATE * _BEFORE), np.int16), voice, np.zeros(int(RATE * _AFTER), np.int16)])
    return at_16k(open_line if noise is None else through_a_phone(open_line, RATE, noise))


def ended(heard: Heard, version: Version, asked: str, end: float) -> tuple[float, bool]:
    """How long after the last word the turn is over, and whether that was while the caller still spoke."""
    over, last_word, before = end + _TIMEOUT, 0.0, ""
    for (moment, sure), so_far in zip(heard.curve, heard.so_far, strict=True):
        if so_far != before:
            last_word, before = moment, so_far
        waits = version.numbers and unfinished(asked, so_far) and moment - last_word < FOR_THE_NEXT_GROUP
        if sure >= version.over and moment > _BEFORE + 0.3 and not waits:
            over = moment
            break
    return round(max(0.0, over - end), 2), over < end - _EARLY


async def heard_by(version: Version, http: aiohttp.ClientSession, audio: np.ndarray, few: asyncio.Semaphore) -> Heard:
    if version.ears == "nova":
        return Heard(await nova(http, audio, "de", few, version.terms))
    async with few:
        return await flux(http, audio, version.languages, version.terms)


def judged(version: Version, heard: Heard, asked: str, seconds: float) -> list:
    """What goes into the file. Nova only writes down what was said and does not decide when a turn is over."""
    if version.ears == "nova":
        return [heard.text]
    # Three seconds after the last word the recogniser starts a new turn and sometimes hears an "Ich" in the noise.
    # By then the other side has long been speaking.
    text = next((so_far for (moment, _), so_far in zip(reversed(heard.curve), reversed(heard.so_far)) if moment <= seconds), "")
    return [text, *ended(heard, version, asked, seconds - _AFTER)]


def written_from(name: str) -> dict[str, Version]:
    """Versions that only wait longer or shorter need no recognition of their own. The first of them brings them along."""
    version = VERSIONS[name]
    alike = {n: v for n, v in VERSIONS.items() if replace(v, over=version.over, numbers=version.numbers) == version}
    return {n: v for n, v in alike.items() if n == name or v != version} if name == next(iter(alike)) else {name: version}


def keep(folder: Path, name: str, version: Version, heard: dict) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name.replace(' ', '_')}.json"
    before = json.loads(path.read_text(encoding="utf-8"))["heard"] if path.exists() else {}
    setup = {"ears": version.ears, "languages": version.languages, "terms": version.terms, "over": version.over, "numbers": version.numbers}
    everything = {"version": name, "date": time.strftime("%Y-%m-%d"), "setup": setup, "heard": before | heard}
    path.write_text(json.dumps(everything, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("version", choices=VERSIONS)
    parser.add_argument("--line", nargs="+", choices=NOISE, default=["phone"])
    parser.add_argument("--only", help="part of the name of a sentence; nothing is written to a file")
    parser.add_argument("--show", action="store_true")
    parser.add_argument("--out", type=Path, default=Path("/out/runs"))
    args = parser.parse_args()
    version, few = VERSIONS[args.version], asyncio.Semaphore(_AT_ONCE)
    cases = [(said, voice) for said in SENTENCES if (args.only or "") in said.name for voice in VOICES]
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=60)) as http:
        voices = await asyncio.gather(*(spoken(http, KEY, voice, said.text, pause=0.8) for said, voice in cases))
        for line in args.line:
            started = time.monotonic()
            sounds = [on_the_line(voice, NOISE[line]) for voice in voices]
            heard = await asyncio.gather(*(heard_by(version, http, sound, few) for sound in sounds))
            results = [outcome(said, judged(version, what, said.asked, len(sound) / 16000)[0]) for (said, _), what, sound in zip(cases, heard, sounds, strict=True)]
            print(f"{args.version}, {line}: {results.count(ARRIVED)} of {len(results)} arrived, {results.count(CHANGED)} changed, "
                  f"{results.count(MISSING)} missing, {time.monotonic() - started:.0f} s", flush=True)  # fmt: skip
            for name, other in written_from(args.version).items():
                by_name: dict[str, dict[str, list]] = {}
                for (said, voice), what, sound, result in zip(cases, heard, sounds, results, strict=True):
                    entry = judged(other, what, said.asked, len(sound) / 16000)
                    by_name.setdefault(said.name, {})[voice.split("-")[2]] = entry
                    if args.show:
                        print(f"  {result:8} {said.name}, {voice.split('-')[2]}: {said.text} -> {entry}")
                if not args.only:
                    keep(args.out, name, other, {line: by_name})


if __name__ == "__main__":
    asyncio.run(main())
