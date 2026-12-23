"""Rings the trainer the way a phone provider does, over LiveKit SIP. No number is needed and nobody has to be paid.

    python bench/by_phone.py                  # an English interview, against a line that is up
    python bench/by_phone.py --calls 2 --listen     # only hears what the line says first

The server calls itself: one leg goes out and comes back in over the same trunk and rule that tools/phone.py makes for a
real number. So the caller has nothing but their ears, at 8000 samples a second. What they heard is recorded and written
down by a recogniser afterwards.
"""

from __future__ import annotations

import argparse
import asyncio
import io
import os
import secrets
import sys
import time
import wave
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from statistics import median

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[1] / "tools")]

import aiohttp
import numpy as np
from livekit import api
from livekit.protocol.sip import SIP_TRANSPORT_UDP

import phone as number
from bench.phone import RATE, Phone, spoken
from bench.tape import AGENT, Tape

LINE, CALLER = "+4900000000001", "+4900000000002"  # made up, they never leave this machine
HERE = "127.0.0.1"
VOICE = "aura-2-apollo-en"
OVER = 1.7  # seconds of silence after which the caller speaks; between two sentences the line is shorter
SCRIPT = (
    "An interview in English, please.",
    "I look after the servers of a small online shop. Last month the payment page was down for an hour, and I was on call.",
    "First I looked at the log files. A certificate had run out the night before. I renewed it and wrote a check that warns us.",
    "It warns us two weeks before a certificate runs out. Since then it has happened twice, and nobody noticed anything.",
    "Thank you, I have to go now. Goodbye.",
    "Stop here, please.",
)


@dataclass
class Ears(Phone):
    """On a phone there is no text and nobody says whose turn it is. Only silence does."""

    spoke: float = 0.0
    waits: list[float] = field(default_factory=list)
    tape: Tape = field(default_factory=Tape)

    def _record(self, side: str, moment: float, samples: np.ndarray) -> None:
        if side == AGENT:  # the caller knows their own words
            super()._record(side, moment, samples)

    async def silence(self, within: float) -> bool:
        limit = time.monotonic() + within
        while time.monotonic() < limit and not self.closed.is_set():
            heard = [moment for moment in self.loud_at[-1:] if moment > self.spoke]
            if heard and time.monotonic() - heard[0] > OVER:
                return True
            await asyncio.sleep(0.02)
        return False


@asynccontextmanager
async def a_line(livekit: api.LiveKitAPI):
    """The trunk and the rule of a real number, only that the calls come from this machine. Gone afterwards."""
    sip = livekit.sip
    out = api.SIPOutboundTrunkInfo(name="bench out", address=f"{HERE}:5060", numbers=[CALLER], transport=SIP_TRANSPORT_UDP)
    await number.open_for(sip, LINE, [f"{HERE}/32"])
    way_out = await sip.create_outbound_trunk(api.CreateSIPOutboundTrunkRequest(trunk=out))
    try:
        yield way_out.sip_trunk_id
    finally:
        await sip.delete_trunk(api.DeleteSIPTrunkRequest(sip_trunk_id=way_out.sip_trunk_id))
        await number.close(sip, LINE)


async def ring(http: aiohttp.ClientSession, livekit: api.LiveKitAPI, way_out: str, script: tuple[str, ...]) -> Ears:
    ears, room = Ears(), f"bench-{secrets.token_hex(4)}"
    sounds = [await spoken(http, os.environ["DEEPGRAM_API_KEY"], VOICE, words) for words in script]
    ticket = api.AccessToken().with_identity("caller").with_grants(api.VideoGrants(room_join=True, room=room)).to_jwt()
    await ears.enter(os.environ["LIVEKIT_URL"], ticket)
    ears.room.on("participant_disconnected", lambda *_: ears.closed.set())
    dialled = time.monotonic()
    call = api.CreateSIPParticipantRequest(
        sip_trunk_id=way_out, sip_call_to=LINE, room_name=room, participant_identity="line", wait_until_answered=True
    )
    await livekit.sip.create_sip_participant(call, timeout=30)
    answered = time.monotonic()
    for sound in sounds:
        if not await ears.silence(within=60):
            break
        ears.spoke = await ears.say(sound)
        if heard := await ears.answered(ears.spoke, within=15):
            ears.waits.append(heard - ears.spoke)
    ended_by_the_line = await _within(ears.closed.wait(), 45)
    first = f"{ears.loud_at[0] - answered:.2f} s" if ears.loud_at else "never"
    print(f"\npicked up after {answered - dialled:.2f} s, first sound after {first}, the line hung up: {ended_by_the_line}")
    print("  waits:", ", ".join(f"{wait:.2f}" for wait in ears.waits))
    if ears.loud_at:
        print("  heard:", await written(http, ears.tape.sound()), flush=True)
    await ears.hang_up()
    await livekit.room.delete_room(api.DeleteRoomRequest(room=room))
    return ears


async def _within(work, seconds: float) -> bool:
    try:
        await asyncio.wait_for(work, seconds)
    except TimeoutError:
        return False
    return True


async def written(http: aiohttp.ClientSession, samples: np.ndarray) -> str:
    file = io.BytesIO()
    with wave.open(file, "wb") as sound:
        sound.setnchannels(1)
        sound.setsampwidth(2)
        sound.setframerate(RATE)
        sound.writeframes(samples.tobytes())
    async with http.post(
        "https://api.eu.deepgram.com/v1/listen",
        params={"model": "nova-3", "language": "en", "punctuate": "true", "mip_opt_out": "true"},
        headers={"Authorization": f"Token {os.environ['DEEPGRAM_API_KEY']}", "Content-Type": "audio/wav"},
        data=file.getvalue(),
    ) as answer:
        answer.raise_for_status()
        return (await answer.json())["results"]["channels"][0]["alternatives"][0]["transcript"]


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--calls", type=int, default=1)
    parser.add_argument("--listen", action="store_true", help="the caller says nothing but goodbye")
    args = parser.parse_args()
    script = ("Goodbye.",) if args.listen else SCRIPT
    async with aiohttp.ClientSession() as http, api.LiveKitAPI() as livekit, a_line(livekit) as way_out:
        calls = [await ring(http, livekit, way_out, script) for _ in range(args.calls)]
    waits = [wait for call in calls for wait in call.waits]
    if waits:
        print(f"\n{len(waits)} answers: median {median(waits):.2f} s, slowest {max(waits):.2f} s")


if __name__ == "__main__":
    asyncio.run(main())
