"""Does the other side let somebody read out a number? Phone numbers and dates of birth, over the real line.

    python bench/dictate.py --phone 25     # against a line with the stand-in (tools/line.sh start fake), about two minutes

Four callers ask to be called back and read out their number, with a pause after every group, and then their date of
birth. Counted is whether the other side speaks before the last group, and how long the caller waits after it. The free
stand-in for the model asks the same questions every time.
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

from bench.narrowband import through_a_phone
from bench.phone import RATE, Phone, spoken

ENGLISH, VOICES = "aura-2-apollo-en", ("aura-2-elara-de", "aura-2-julius-de", "aura-2-viktoria-de", "aura-2-fabian-de")
CHOICE = "The doctor, please."
PHONE, BIRTH = "phone number", "date of birth"
ASKS_FOR = {PHONE: ("Können Sie mich bitte zurückrufen?", "Telefonnummer"), BIRTH: ("Ich bin neu bei Ihnen.", "Geburtsdatum")}
ANSWERS = (  # the numbers are kept free for films, nobody has them
    (PHONE, "Null acht neun ... neun neun neun ... neun acht ... eins vier drei."),
    (BIRTH, "Zwölfter Oktober ... neunzehnhundertfünfundachtzig."),
    (PHONE, "Null eins sieben sechs ... null vier null ... sechs neun null ... drei sieben."),
    (BIRTH, "Am achten März ... zweitausendzwei."),
)


@dataclass(frozen=True)
class Answer:
    kind: str
    cut: bool  # the other side spoke before the last group was over
    wait: float | None


async def call(http: aiohttp.ClientSession, voice: str, pause: float, noise: float | None) -> list[Answer]:
    phone, key, given = Phone(), os.environ["DEEPGRAM_API_KEY"], []
    choice = await spoken(http, key, ENGLISH, CHOICE)
    sounds = [[await spoken(http, key, voice, text, pause) for text in (ASKS_FOR[kind][0], answer)] for kind, answer in ANSWERS]
    if noise is not None:
        sounds = [[await asyncio.to_thread(through_a_phone, sound, RATE, noise) for sound in both] for both in sounds]
    await phone.dial(os.environ.get("TRAINER_WEB", "http://127.0.0.1:8120"), os.environ["LIVEKIT_URL"])
    try:
        await phone.my_turn(quiet=0.6, within=30)
        await phone.answered(await phone.say(choice), within=12)
        for (kind, _), (request, number) in zip(ANSWERS, sounds, strict=True):
            await phone.my_turn(quiet=0.8, within=40)
            await phone.answered(await phone.say(request), within=12)
            if not await phone.my_turn(quiet=0.6, within=12, after=ASKS_FOR[kind][1]):
                break
            finished = await phone.say(number)
            began = finished - len(number) / RATE
            cut = any(began < moment < finished for moment in phone.loud_at)
            answer = await phone.answered(finished, within=12)
            given.append(Answer(kind, cut, answer - finished if answer else None))
        return given
    finally:
        await phone.hang_up()


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pause", type=float, default=0.8, help="seconds after every group")
    parser.add_argument("--phone", type=float, metavar="DB", help="the callers use a phone with this much noise")
    args = parser.parse_args()
    async with aiohttp.ClientSession() as http:
        calls = await asyncio.gather(*(call(http, voice, args.pause, args.phone) for voice in VOICES))
    answers = [answer for given in calls for answer in given]
    for kind in ASKS_FOR:
        ones = [answer for answer in answers if answer.kind == kind]
        waits = [answer.wait for answer in ones if answer.wait and not answer.cut]
        after = f"{median(waits):.2f} s median, {max(waits):.2f} s at most" if waits else "nobody got to the end"
        print(f"{kind}: interrupted {sum(answer.cut for answer in ones)} of {len(ones)}, wait after the last group {after}")


if __name__ == "__main__":
    asyncio.run(main())
