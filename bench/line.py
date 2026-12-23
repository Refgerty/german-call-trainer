"""Whole calls over the real line: does every step happen, and how long does a caller wait for an answer?

    python bench/line.py                       # every call at once, about five minutes
    python bench/line.py --only interview
    python bench/line.py --phone 25            # the caller sounds as on a phone in a quiet room, 10 is a street

The caller is a learner made of a model (bench/learner.py) with a synthetic voice, and hangs up after five
answers. The time runs from the last sound of the caller to the first sound of the answer, measured at the
caller's end.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import re
import sys
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import aiohttp

from anruf_trainer import interview, prompts
from anruf_trainer.minds import DEEPSEEK
from anruf_trainer.scenarios import SCENARIOS
from bench.learner import Learner, learner_of
from bench.narrowband import through_a_phone
from bench.phone import RATE, Phone, spoken
from bench.run_review import holds

ENGLISH, HER, HIM = "aura-2-apollo-en", "aura-2-elara-de", "aura-2-julius-de"
LEAVES_IN_ENGLISH = "Thank you, I have to go now. Goodbye."
HELP, SLOWER = "Hilfe, ich weiß nicht, wie man das sagt.", "Können Sie bitte langsamer sprechen?"
LEAVES = "Vielen Dank, ich muss jetzt leider auflegen. Auf Wiederhören."
_CORRECTION = re.compile(r"I heard <de>(.*?)</de> Better: <de>(.*?)</de>")


@dataclass(frozen=True)
class Caller:
    call: str
    choice: str
    voice: str
    goodbye: str
    asides: Mapping[int, str]  # said at this turn instead of an answer
    must_hear: tuple[str, ...] = ()
    part: str = ""  # instructions of their own for the model that plays them


CALLERS = (
    Caller("doctor", "The doctor, please.", HER, "No, stop here please.", {2: HELP, 5: LEAVES}, ("<en>",)),
    Caller("office", "I would like to practise the city office.", HIM, "I want to stop now, bye.", {3: SLOWER, 5: LEAVES}),
    Caller("flat", "A flat viewing.", HER, "Stop here, thank you.", {5: LEAVES}),
    Caller("interview", "A job interview, please.", HIM, "Stop here, please.", {5: LEAVES}),
    Caller("english_interview", "An interview in English, please.", ENGLISH, "Stop here, please.", {5: LEAVES_IN_ENGLISH}),
)
INTERVIEWS = (interview.chosen(), interview.chosen_in_english())  # needs the same INTERVIEW_FILE(_EN) as the line
CALLS = {**SCENARIOS, **{held.id: held for held in INTERVIEWS}}


@dataclass
class Practice:
    """One call from the first ring to the end, seen from the caller's side."""

    http: aiohttp.ClientSession
    learner: Learner
    caller: Caller
    noise: float | None = None  # signal to noise in dB on a phone; None is a good microphone
    phone: Phone = field(default_factory=Phone)
    talk: list[tuple[str, str]] = field(default_factory=list)
    waits: list[tuple[str, str, float | None]] = field(default_factory=list)  # part, sentence, seconds
    spoken: list[tuple[float, float, str]] = field(default_factory=list)  # begin, end, sentence of the caller
    _read: int = 0

    async def run(self) -> Practice:
        await self.phone.dial(os.environ.get("TRAINER_WEB", "http://127.0.0.1:8120"), os.environ["LIVEKIT_URL"])
        await self._my_turn()
        await self._say("coach", ENGLISH, self.caller.choice)
        for number in range(1, max(self.caller.asides) + 1):
            if not await self._my_turn() or prompts.ONE_MOMENT in self.talk[-1][1]:
                break
            words = self.caller.asides.get(number) or await self._next_words()
            await self._say("other side", self.caller.voice, words)
        await self.phone.my_turn(quiet=0.6, within=60, after="stop here")
        await self._say("coach", ENGLISH, self.caller.goodbye)
        await self.phone.my_turn(quiet=1.5, within=12)
        self._listen()
        await self.phone.hang_up()
        self._report()
        return self

    async def _next_words(self) -> str:
        if self.caller.part:
            return await self.learner.say(self.caller.part, self.talk[1:])
        return await self.learner.next(CALLS[self.caller.call], self.talk[1:])

    async def _my_turn(self) -> bool:
        mine = await self.phone.my_turn(quiet=0.6, within=30)
        self._listen()
        return mine and bool(self.talk)

    def _listen(self) -> None:
        new, self._read = self.phone.lines[self._read :], len(self.phone.lines)
        if new:
            self.talk.append(("other", " ".join(line.text for line in new)))

    async def _say(self, part: str, voice: str, words: str) -> None:
        sound = await spoken(self.http, os.environ["DEEPGRAM_API_KEY"], voice, words)
        if self.noise is not None:
            sound = await asyncio.to_thread(through_a_phone, sound, RATE, self.noise)
        begin = time.monotonic()
        end = await self.phone.say(sound)
        self.spoken.append((begin, end, words))
        self.talk.append(("caller", words))
        answer = await self.phone.answered(end, within=12)
        self.waits.append((part, words, answer - end if answer else None))

    def _report(self) -> None:
        print(f"\n{self.caller.call}: {'every step happened' if not self.missing else f'MISSING {self.missing}'}")
        waits = iter(self.waits)
        for speaker, text in self.talk:
            wait = next(waits)[2] if speaker == "caller" else None
            print(f"  > {text}  [{f'{wait:.2f} s' if wait else 'no answer'}]" if speaker == "caller" else f"    {text}")
        print("  heard as:", self.phone.heard_as)
        print(f"  corrections: {len(self.corrected)}, of a mistake the caller did not make: {self.invented}", flush=True)

    @property
    def corrected(self) -> list[tuple[str, str]]:
        """What the caller is told they said, and what they should have said."""
        return _CORRECTION.findall(" ".join(text for speaker, text in self.talk if speaker == "other"))

    @property
    def invented(self) -> list[tuple[str, str]]:
        """The real words of the caller are known here. A word that got lost on the line makes a mistake out of nothing."""
        real = " ".join(text for speaker, text in self.talk if speaker == "caller")
        return [(heard, better) for heard, better in self.corrected if not holds(real, heard) or holds(real, better)]

    @property
    def missing(self) -> list[str]:
        said = " ".join(text for speaker, text in self.talk if speaker == "other")
        steps = (CALLS[self.caller.call].opening, prompts.ONE_MOMENT, "stop here", "Tschüss", *self.caller.must_hear)
        return [step for step in steps if step not in said]


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phone", type=float, metavar="DB", help="the callers use a phone with this much noise")
    parser.add_argument("--only", choices=CALLS, nargs="+", default=list(CALLS))
    args = parser.parse_args()
    started = time.monotonic()
    learner = learner_of(DEEPSEEK)
    async with aiohttp.ClientSession() as http:
        calls = await asyncio.gather(*(Practice(http, learner, caller, args.phone).run() for caller in CALLERS if caller.call in args.only))
    for part in ("coach", "other side"):
        waits = sorted(wait for call in calls for name, _, wait in call.waits if name == part and wait)
        if waits:
            print(f"{part}: median {median(waits):.2f} s, slowest {waits[-1]:.2f} s, {len(waits)} answers")
    print(f"corrections: {sum(len(call.corrected) for call in calls)}, invented: {sum(len(call.invented) for call in calls)}")
    print(f"took {time.monotonic() - started:.0f} s")


if __name__ == "__main__":
    asyncio.run(main())
