"""What do the recognisers write down when a learner makes a mistake, and how soon do they know that a turn is over?

    python bench/ears.py                # the two recognisers of a call, about a minute
    python bench/ears.py --phone 25     # as they sound on a phone in a quiet room, 10 is a street
    python bench/ears.py --only flux flux+terms nova-multi parakeet     # the ones that were not chosen
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import aiohttp
import numpy as np
from quoteguard import tokenize

from anruf_trainer.engines import BOTH, GERMAN_ONLY, KEYTERMS
from anruf_trainer.heard import Turn, Word, heard_twice
from bench.narrowband import through_a_phone
from bench.phone import RATE, spoken

KEY = os.environ["DEEPGRAM_API_KEY"]
VOICES = ("aura-2-elara-de", "aura-2-julius-de")
ENGLISH_VOICE = "aura-2-apollo-en"
# (sentence, the words that must survive: the mistake for wrong sentences, everything for right ones)
WRONG = (
    ("Guten Tag, ich brauche ein Termin.", "ein Termin"),
    ("Ich habe seit eine Woche Rückenschmerzen.", "seit eine Woche"),
    ("Am Dienstag ich kann nicht.", "Dienstag ich kann nicht"),
    ("Können Sie mich helfen?", "mich helfen"),
    ("Ich habe gestern zur Arbeit gegangen.", "habe gestern"),
    ("Ich möchte kommen, weil ich habe Schmerzen.", "weil ich habe Schmerzen"),
    ("Kann ich bringen meine Karte später?", "bringen meine Karte"),
    ("Ich verstehe nicht dieses Wort.", "nicht dieses Wort"),
    ("Ich arbeite bei eine Firma in Köln.", "bei eine Firma"),
    ("Ich interessiere mich auf diese Wohnung.", "mich auf diese"),
    ("Ja, ich habe ein Hund.", "ein Hund"),
    ("Ich wohne dort seit ersten Dezember.", "seit ersten Dezember"),
    ("Mein Rücken tut seit eine Woche weh.", "seit eine Woche"),
    ("Ich bin am erste Dezember eingezogen.", "am erste Dezember"),
    ("Ich bin geboren am dritte Mai neunzehnhundertneunzig.", "am dritte Mai"),
    ("Ich arbeite in ein Krankenhaus.", "in ein Krankenhaus"),
    ("Ich suche eine Wohnung mit zwei Zimmer.", "zwei Zimmer"),
    ("Ich brauche ein Termin für die Anmeldung, bitte.", "ein Termin"),
    ("Muss meine Frau auch kommt?", "auch kommt"),
    ("Ich habe noch keine Bestätigung von mein Vermieter.", "von mein Vermieter"),
)
RIGHT = (
    "Guten Tag, ich hätte gern einen Termin.",
    "Ja, das passt mir gut.",
    "Gesetzlich.",
    "Hilfe.",
    "Nein.",
    "Was ist eine Wohnungsgeberbestätigung?",
    "Können Sie das bitte wiederholen?",
    "Vielen Dank, auf Wiederhören.",
    "Ich brauche einen Termin, bitte.",
    "Mein Rücken tut seit einer Woche weh.",
    "Ich bin am ersten Dezember eingezogen.",
    "Ich bin am dritten Mai neunzehnhundertneunzig geboren.",
    "Ich arbeite in einem Krankenhaus.",
    "Ich suche eine Wohnung mit zwei Zimmern.",
    "Am Dienstag kann ich nicht.",
    "Können Sie mir helfen?",
    "Ich bin gestern zur Arbeit gegangen.",
    "Ich möchte kommen, weil ich Schmerzen habe.",
    "Kann ich meine Karte später bringen?",
    "Ich verstehe dieses Wort nicht.",
    "Ich arbeite bei einer Firma in Köln.",
    "Ich interessiere mich für diese Wohnung.",
    "Ja, ich habe einen Hund.",
    "Ich wohne dort seit dem ersten Dezember.",
    "Ja, das passt gut. Mittwoch in zwei Wochen um zehn Uhr fünfzehn ist gut.",
    "Ich bin Krankenschwester und ich wohne allein.",
    "Mein Mann kommt mit, er hat keinen Termin.",
    "Was muss ich zu dem Termin mitbringen?",
    "Gibt es einen Aufzug in dem Haus?",
    "Ich habe noch keine Bestätigung von meinem Vermieter.",
    "Wann kann ich die Wohnung sehen?",
    "Der Montag um achtzehn Uhr ist mir lieber.",
    "Ich nehme den Termin am Donnerstag.",
    "Muss ich meinen Ausweis mitbringen?",
)
IN_THE_CALL = ("flux-de+terms", "nova-de")  # the conversation goes by the first, the review needs both
SHORT = (
    "Hilfe.", "Nein.", "Ja.", "Doch.", "Genau.", "Montag.", "Um neun.", "Zwei.", "Nein, danke.", "Privat.", "Ja, gern.",
)  # fmt: skip
ENGLISH = (
    "Help me.",
    "What does that mean?",
    "How do I say that?",
    "I don't know how to say that.",
    "Can you speak more slowly, please?",
    "Sorry, I don't understand.",
)
PAUSED = (
    "Ich hätte gern ... einen Termin nächste Woche.",
    "Mein Name ist ... Maria Lopez.",
    "Ich brauche ... wie sagt man ... eine Bestätigung.",
    "Am Dienstag ... kann ich leider nicht.",
)


@dataclass
class Heard:
    """What Flux reported: (seconds of audio so far, how sure it is that the turn is over)."""

    text: str = ""
    curve: list[tuple[float, float]] = field(default_factory=list)
    so_far: list[str] = field(default_factory=list)  # what was written down at each point of the curve


def at_16k(samples: np.ndarray) -> np.ndarray:
    count = int(len(samples) * 16000 / RATE)
    return np.interp(np.arange(count) * RATE / 16000, np.arange(len(samples)), samples).astype(np.int16)


async def flux(http: aiohttp.ClientSession, audio: np.ndarray, languages: tuple[str, ...], keyterms: tuple[str, ...]) -> Heard:
    """Streams in real time with a threshold that never fires, to see the whole curve."""
    params = [("model", "flux-general-multi"), ("encoding", "linear16"), ("sample_rate", "16000"), ("mip_opt_out", "true")]
    params += [("language_hint", lang) for lang in languages] + [("keyterm", term) for term in keyterms]
    params += [("eot_threshold", "1.0"), ("eot_timeout_ms", "3000")]
    heard, texts = Heard(), {}
    stream = np.concatenate([audio, np.zeros(16000 * 3, np.int16)])
    async with http.ws_connect(
        "wss://api.eu.deepgram.com/v2/listen", params=params, headers={"Authorization": f"Token {KEY}"}
    ) as ws:

        async def send() -> None:
            for start in range(0, len(stream), 1280):
                await ws.send_bytes(stream[start : start + 1280].tobytes())
                await asyncio.sleep(0.08)
            await ws.send_str(json.dumps({"type": "CloseStream"}))

        sending = asyncio.create_task(send())
        async for message in ws:
            if message.type is not aiohttp.WSMsgType.TEXT:
                break
            data = json.loads(message.data)
            if data.get("type") == "TurnInfo":
                texts[data["turn_index"]] = data.get("transcript") or texts.get(data["turn_index"], "")
                heard.curve.append((data["audio_window_end"], data["end_of_turn_confidence"]))
                heard.so_far.append(" ".join(filter(None, texts.values())))
        sending.cancel()
    heard.text = " ".join(filter(None, texts.values()))
    return heard


async def nova(http: aiohttp.ClientSession, audio: np.ndarray, language: str, few: asyncio.Semaphore, keyterms: tuple[str, ...] = ()) -> str:
    params = [("model", "nova-3"), ("language", language), ("encoding", "linear16"), ("sample_rate", "16000"), ("mip_opt_out", "true")]
    params += [("keyterm", term) for term in keyterms]
    async with few, http.post(
        "https://api.eu.deepgram.com/v1/listen",
        params=params,
        headers={"Authorization": f"Token {KEY}", "Content-Type": "audio/raw"},
        data=audio.tobytes(),
    ) as response:
        response.raise_for_status()
        return (await response.json())["results"]["channels"][0]["alternatives"][0]["transcript"]


async def parakeet(http: aiohttp.ClientSession, audio: np.ndarray, one: asyncio.Semaphore) -> str:
    async with one, http.post("http://127.0.0.1:8102/v1/transcribe", data=audio.tobytes()) as response:
        response.raise_for_status()
        return (await response.json())["text"]


def holds(text: str, part: str) -> bool:
    words, wanted = tokenize(text), tokenize(part)
    return any(words[i : i + len(wanted)] == wanted for i in range(len(words) - len(wanted) + 1))


def misheard(said: str, first: str, second: str) -> tuple[bool, bool]:
    """Is there a word in the first transcript that was never said? And does the second one confirm it?"""
    turn = Turn("caller", first, tuple(Word(word, 1.0) for word in first.split()))
    real, confirmed = (heard_twice((turn,), text)[0].words for text in (said, second))
    wrong = [word.sure == 0.0 for word in real]
    return any(wrong), any(never_said and word.sure > 0 for never_said, word in zip(wrong, confirmed, strict=True))


def together(cases: list[tuple[str, str, str, str]], first: list[str], second: list[str]) -> None:
    """What the review gets to see, because both recognisers of a call wrote it down."""
    pairs = list(zip(cases, first, second, strict=True))
    kept = [holds(a, part) and holds(b, part) for (kind, _, part, _), a, b in pairs if kind == "wrong"]
    good = [(said, a, *misheard(said, a, b)) for (kind, said, *_), a, b in pairs if kind == "right"]
    print(f"\nmistakes that both recognisers of a call wrote down: {sum(kept)}/{len(kept)}")
    print(f"correct sentences with a word that nobody said: {sum(g[2] for g in good)}/{len(good)}, "
          f"confirmed by the second recogniser: {sum(g[3] for g in good)}/{len(good)}")  # fmt: skip
    for said, wrong, _, confirmed in good:
        if confirmed:
            print(f"  {said}  ->  {wrong}")


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phone", type=float, metavar="DB", help="send everything through a phone with this much noise")
    parser.add_argument("--only", nargs="+", default=IN_THE_CALL, help="some of flux, flux+terms, flux-de+terms, nova-de, nova-multi, parakeet")
    args = parser.parse_args()
    one, few = asyncio.Semaphore(1), asyncio.Semaphore(40)

    async def streamed(samples: np.ndarray, languages: tuple[str, ...], keyterms: tuple[str, ...]) -> Heard:
        async with few:
            return await flux(http, samples, languages, keyterms)

    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=50)) as http:
        cases = [("wrong", s, k, v) for s, k in WRONG for v in VOICES]
        cases += [("right", s, s, v) for s in RIGHT for v in VOICES]
        cases += [("short", s, s, v) for s in SHORT for v in VOICES]
        cases += [("english", s, s, v) for s in ENGLISH for v in (*VOICES, ENGLISH_VOICE)]
        cases += [("paused", s, s.replace(" ...", ""), VOICES[0]) for s in PAUSED]
        voices = await asyncio.gather(*(spoken(http, KEY, v, s) for _, s, _, v in cases))
        if args.phone is not None:
            voices = [through_a_phone(voice, RATE, args.phone) for voice in voices]
        audio = [at_16k(voice) for voice in voices]
        ears = {
            "flux": lambda a: streamed(a, BOTH, ()),
            "flux+terms": lambda a: streamed(a, BOTH, KEYTERMS),
            "flux-de+terms": lambda a: streamed(a, GERMAN_ONLY, KEYTERMS),  # as in the call
            "nova-de": lambda a: nova(http, a, "de", few),
            "nova-multi": lambda a: nova(http, a, "multi", few),
            "parakeet": lambda a: parakeet(http, a, one),
        }
        names = args.only
        heard_by = await asyncio.gather(*(asyncio.gather(*(ears[name](a) for a in audio)) for name in names))
    results = {
        name: [heard.text if isinstance(heard, Heard) else heard for heard in all_heard]
        for name, all_heard in zip(names, heard_by, strict=True)
    }
    for name, texts in results.items():
        kept = defaultdict(list)
        for (kind, _, part, _), text in zip(cases, texts, strict=True):
            kept[kind].append(holds(text, part))
        print(f"{name:11}", "  ".join(f"{kind} {sum(v)}/{len(v)}" for kind, v in kept.items()))
    if set(IN_THE_CALL) <= results.keys():
        together(cases, *(results[name] for name in IN_THE_CALL))
    print("\nmistakes that got lost (voice 1):")
    for index, (kind, sentence, part, voice) in enumerate(cases):
        if kind != "paused" and voice == VOICES[0]:
            lost = {n: t[index] for n, t in results.items() if not holds(t[index], part)}
            if lost:
                print(f"  {sentence}  {json.dumps(lost, ensure_ascii=False)}")
    for name, curves in zip(names, heard_by, strict=True):
        if isinstance(curves[0], Heard):
            how_soon(name, cases, audio, curves)


def how_soon(name: str, cases: list[tuple[str, str, str, str]], audio: list[np.ndarray], curves: list[Heard]) -> None:
    print(f"\n{name}: seconds from the last sound until it is sure that the turn is over (median, worst; cut = fired in a pause)")
    for threshold in (0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9):
        waits, cuts = [], 0
        for (kind, *_), samples, heard in zip(cases, audio, curves, strict=True):
            if kind in ("short", "english"):
                continue
            end = len(samples) / 16000
            first = next((t for t, sure in heard.curve if sure >= threshold and (kind != "paused" or t > 0.3)), None)
            if kind == "paused":
                cuts += first is not None and first < end - 0.2
            else:
                waits.append((first if first is not None else end + 3) - end)
        print(f"  {threshold}: {median(waits):5.2f}  {max(waits):5.2f}   cut {cuts}/{len(PAUSED)}")


if __name__ == "__main__":
    asyncio.run(main())
