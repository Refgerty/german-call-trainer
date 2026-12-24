"""Two recognisers listen during the call. Does the other side ask back where it has to, and only there?

    python bench/ask_back.py --phone 25     # against a line with the stand-in (tools/line.sh start fake), about three minutes

Four callers are asked for their name, their date of birth and their phone number, and answer with sentences from
bench/patients.py. What the first recogniser wrote down is compared with what was said. The stand-in for the model asks
back when it is told to, so this measures the decision and not the wording. bench/doubt.py gives the same table for
finished recordings, where both recognisers had all the time they wanted. A name is spelled the second time, with a word for
each letter, and the stand-in says back which name reached it.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import aiohttp

from bench.doubt import Tally, shown
from anruf_trainer.german import plain
from bench.narrowband import through_a_phone
from bench.patients import ARRIVED, BIRTH, NAME, PHONE, SENTENCES, Said, outcome
from bench.phone import RATE, Phone, spoken
from bench.second_time import WORDS, ways

ENGLISH, VOICES = "aura-2-apollo-en", ("aura-2-elara-de", "aura-2-julius-de", "aura-2-viktoria-de", "aura-2-fabian-de")
CHOICE = "The doctor, please."
ASKED_BACK = "nicht genau verstanden"  # the stand-in says this if it is told to ask back
ASKS_FOR = {
    NAME: ("Ich brauche ein Rezept.", "Ihr Name"),
    BIRTH: ("Ich bin neu bei Ihnen.", "Geburtsdatum"),
    PHONE: ("Können Sie mich bitte zurückrufen?", "Telefonnummer"),
}


@dataclass(frozen=True)
class Answer:
    said: Said
    heard: str
    asked: bool
    wait: float | None
    second_time: str | None = None  # the name that reached the model after asking back
    second_wait: float | None = None


def drawn(caller: int, each: int) -> list[Said]:
    """Every caller gets other sentences, and the kinds take turns."""
    kinds = {kind: [said for said in SENTENCES if said.kind == kind] for kind in ASKS_FOR}
    return [kinds[kind][(caller * each + turn) % len(kinds[kind])] for turn in range(each) for kind in ASKS_FOR]


async def call(http: aiohttp.ClientSession, voice: str, sentences: list[Said], noise: float | None) -> list[Answer]:
    phone, key, given = Phone(), os.environ["DEEPGRAM_API_KEY"], []
    choice = await spoken(http, key, ENGLISH, CHOICE)

    async def sound(text: str):
        samples = await spoken(http, key, voice, text)
        return samples if noise is None else await asyncio.to_thread(through_a_phone, samples, RATE, noise)

    sounds = [
        (await sound(ASKS_FOR[said.kind][0]), await sound(said.text), await sound(ways(said).get(WORDS, said.text)))
        for said in sentences
    ]
    await phone.dial(os.environ.get("TRAINER_WEB", "http://127.0.0.1:8120"), os.environ["LIVEKIT_URL"])
    try:
        await phone.my_turn(quiet=0.6, within=30)
        await phone.answered(await phone.say(choice), within=12)
        for said, (request, answer, once_more) in zip(sentences, sounds, strict=True):
            await phone.my_turn(quiet=0.8, within=40)
            await phone.answered(await phone.say(request), within=12)
            if not await phone.my_turn(quiet=0.6, within=12, after=ASKS_FOR[said.kind][1]):
                break
            words, lines = len(phone.heard_as), len(phone.lines)
            finished = await phone.say(answer)
            began = await phone.answered(finished, within=12)
            await phone.my_turn(quiet=0.8, within=20)
            asked = any(ASKED_BACK in line.text for line in phone.lines[lines:])
            heard, reached, later, lines = " ".join(phone.heard_as[words:]), None, None, len(phone.lines)
            if asked:
                spelled = await phone.say(once_more)
                later = (await phone.answered(spelled, within=12) or spelled) - spelled or None
                await phone.my_turn(quiet=0.8, within=20)
                reached = " ".join(line.text for line in phone.lines[lines:]).removeprefix("Danke, ")
            given.append(Answer(said, heard, asked, began - finished if began else None, reached, later))
        return given
    finally:
        await phone.hang_up()


def counted(answers: list[Answer]) -> dict[str, Tally]:
    kinds: dict[str, Tally] = {}
    for answer in answers:
        wrong = outcome(answer.said, answer.heard) != ARRIVED
        one = Tally(1, wrong, wrong and not answer.asked, answer.asked, answer.asked and not wrong)
        kinds[answer.said.kind] = kinds.get(answer.said.kind, Tally()) + one
    return kinds


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--each", type=int, default=3, help="so many names, dates and numbers per caller")
    parser.add_argument("--phone", type=float, metavar="DB", help="the callers use a phone with this much noise")
    parser.add_argument("--shift", type=int, default=0, help="another voice says each sentence: 0 to 3")
    parser.add_argument("--words", action="store_true", help="show what was heard where it went wrong or was asked about")
    args = parser.parse_args()
    async with aiohttp.ClientSession() as http:
        calls = await asyncio.gather(
            *(call(http, voice, drawn(caller + args.shift, args.each), args.phone) for caller, voice in enumerate(VOICES))
        )
    answers = [answer for given in calls for answer in given]
    print(shown("live", counted(answers)))
    waits = [answer.wait for answer in answers if answer.wait]
    print(f"wait after the last word: {median(waits):.2f} s median, {max(waits):.2f} s at most")
    spelled = [answer for answer in answers if answer.asked and answer.said.kind == NAME]
    right = [plain(answer.second_time or "").strip(". ") == plain(answer.said.part) for answer in spelled]
    print(f"names that were spelled after asking back: {sum(right)} of {len(right)} arrived")
    if later := [answer.second_wait for answer in spelled if answer.second_wait]:
        print(f"wait after the last letter: {median(later):.2f} s median, {max(later):.2f} s at most")
    for answer in answers if args.words else ():
        if answer.asked or outcome(answer.said, answer.heard) != ARRIVED:
            print(f"{'asked' if answer.asked else '  -  '} {answer.said.text!r} -> {answer.heard!r} -> {answer.second_time!r}")


if __name__ == "__main__":
    asyncio.run(main())
