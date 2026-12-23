"""Does the interviewer let people think? Answers with pauses in them, over the real line.

    python bench/pauses.py                 # against a line that is up (tools/line.sh start), about a minute

Four callers give the same four answers, each with one silence in it: after a whole sentence or in the middle of
one. Counted is whether the interviewer speaks before the answer is over, and how long the caller then waits.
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
import numpy as np

from bench.narrowband import through_a_phone
from bench.phone import RATE, Phone, spoken

ENGLISH, VOICES = "aura-2-apollo-en", ("aura-2-elara-de", "aura-2-julius-de", "aura-2-elara-de", "aura-2-julius-de")
CHOICE = "A job interview, please."
SENTENCE, MIDDLE = "after a sentence", "in the middle of one"
ANSWERS = (  # "|" is where the caller stops to think
    (SENTENCE, "Ich bin Pavel, Softwareentwickler. | Es geht um die Stelle im Team Server."),
    (MIDDLE, "Ich habe zuerst die alten Logs gelöscht und dann | ein kleines Skript geschrieben, das bei achtzig Prozent warnt."),
    (SENTENCE, "An einem Freitag war die Festplatte voll. | Vierzig Minuten lang konnte niemand etwas bestellen."),
    (MIDDLE, "Mein Chef wollte alles sofort umstellen, und ich war | der Meinung, dass wir bis Januar warten sollten."),
)


@dataclass(frozen=True)
class Answer:
    kind: str
    pause: float
    cut: bool  # the interviewer spoke before it was over
    wait: float | None
    reply: str


async def call(http: aiohttp.ClientSession, voice: str, pauses: list[float], noise: float | None) -> list[Answer]:
    phone, key, given = Phone(), os.environ["DEEPGRAM_API_KEY"], []
    choice = await spoken(http, key, ENGLISH, CHOICE)
    sounds = [[await spoken(http, key, voice, part.strip()) for part in text.split("|")] for _, text in ANSWERS]
    await phone.dial(os.environ.get("TRAINER_WEB", "http://127.0.0.1:8120"), os.environ["LIVEKIT_URL"])
    try:
        await phone.my_turn(quiet=0.6, within=30)
        await phone.answered(await phone.say(choice), within=12)
        for (kind, _), (before, after), pause in zip(ANSWERS, sounds, pauses, strict=True):
            if not await phone.my_turn(quiet=0.8, within=40):
                break
            sound = np.concatenate([before, np.zeros(int(RATE * pause), np.int16), after])
            if noise is not None:
                sound = await asyncio.to_thread(through_a_phone, sound, RATE, noise)
            finished = await phone.say(sound)
            thinks = finished - (len(sound) - len(before)) / RATE
            cut = any(thinks < moment < finished for moment in phone.loud_at)
            answer = await phone.answered(finished, within=12)
            given.append(Answer(kind, pause, cut, answer - finished if answer else None, phone.lines[-1].text))
        return given
    finally:
        await phone.hang_up()


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pauses", type=float, nargs=4, default=[1.0, 1.5, 2.0, 2.5], metavar="SECONDS")
    parser.add_argument("--phone", type=float, metavar="DB", help="the callers use a phone with this much noise")
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()
    async with aiohttp.ClientSession() as http:
        turned = [args.pauses[i:] + args.pauses[:i] for i in range(len(VOICES))]  # every answer gets every pause once
        calls = await asyncio.gather(*(call(http, *who, args.phone) for who in zip(VOICES, turned, strict=True)))
    answers = [answer for given in calls for answer in given]
    for pause in args.pauses:
        parts = [
            f"{kind} {sum(a.cut for a in answers if (a.kind, a.pause) == (kind, pause))} of "
            f"{sum((a.kind, a.pause) == (kind, pause) for a in answers)}"
            for kind in (SENTENCE, MIDDLE)
        ]
        print(f"silent for {pause:.1f} s, interrupted: {', '.join(parts)}")
    waits = [answer.wait for answer in answers if answer.wait]
    print(f"{len(answers)} answers, then a wait of {median(waits):.2f} s (median), at most {max(waits):.2f} s, no reply {len(answers) - len(waits)}")
    if args.show:
        for answer in answers:
            print(answer)


if __name__ == "__main__":
    asyncio.run(main())
