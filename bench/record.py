"""Records whole calls for the demo page: the sound of both sides, who said what when, how long each answer took.

    python bench/record.py doctor flat --phone 25     # all at once, writes /out/recordings/<call>.wav and <call>.json
    python bench/record.py english_interview --phone 25 --turns 12 --applicant advice --length "one or two sentences"

The caller is the learner from bench/line.py: a model with a synthetic voice. No person is recorded. With --turns 9
they stay until they have what they called for, and hang up only if that takes longer than nine answers.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import aiohttp

from anruf_trainer.minds import DEEPSEEK
from bench.learner import HOW_THEY_ANSWER, applicant, learner_of
from bench.line import CALLERS, CALLS, Caller, Practice
from bench.phone import Phone
from bench.tape import RATE, Tape

OUT = Path(os.environ.get("RECORDINGS", "/out/recordings"))


def story(call: Practice) -> list[dict]:
    """Both sides in the order they were heard, in seconds from the start of the recording."""
    at = call.phone.tape.at
    theirs = [{"at": round(at(line.started), 2), "who": "agent", "text": line.text} for line in call.phone.lines]
    mine = [
        {
            "at": round(at(begin), 2),
            "until": round(at(end), 2),
            "who": "caller",
            "text": words,
            "wait": None if wait is None else round(wait, 2),
        }
        for (begin, end, words), (_, _, wait) in zip(call.spoken, call.waits, strict=True)
    ]
    return sorted((part for part in theirs + mine if part["text"].strip()), key=lambda part: part["at"])


def staying(caller: Caller, turns: int) -> Caller:
    """The same caller, but they hang up at this turn at the earliest."""
    leaves_at = max(caller.asides)
    others = {turn: words for turn, words in caller.asides.items() if turn != leaves_at}
    return replace(caller, asides=others | {turns: caller.asides[leaves_at]})


async def record(http: aiohttp.ClientSession, name: str, args: argparse.Namespace) -> None:
    caller = staying(next(caller for caller in CALLERS if caller.call == name), args.turns)
    if args.applicant:
        caller = replace(caller, part=applicant(CALLS[name], args.applicant, args.length))
    call = Practice(http, learner_of(DEEPSEEK), caller, args.phone, Phone(tape=Tape()))
    await call.run()
    OUT.mkdir(parents=True, exist_ok=True)
    call.phone.tape.save(OUT / f"{name}.wav")
    facts = {
        "call": name,
        "phone_noise_db": args.phone,
        "seconds": round(len(call.phone.tape.sound()) / RATE, 1),
        "corrections": call.corrected,
        "invented": call.invented,
        "missing": call.missing,
        "heard_as": call.phone.heard_as,
        "story": story(call),
    }
    (OUT / f"{name}.json").write_text(json.dumps(facts, ensure_ascii=False, indent=1), encoding="utf-8")


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("calls", nargs="+", choices=[caller.call for caller in CALLERS])
    parser.add_argument("--phone", type=float, metavar="DB")
    parser.add_argument("--turns", type=int, default=5, help="the caller hangs up at this answer at the latest")
    parser.add_argument("--applicant", choices=HOW_THEY_ANSWER, help="for an interview: how the caller answers")
    parser.add_argument("--length", help='how much they say at once, such as "one or two sentences"')
    args = parser.parse_args()
    async with aiohttp.ClientSession() as http:
        await asyncio.gather(*(record(http, name, args) for name in args.calls))


if __name__ == "__main__":
    asyncio.run(main())
