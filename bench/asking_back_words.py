"""How does the real model ask back? One answer for each kind of doubt, in text, for a tenth of a cent in all.

    python bench/asking_back_words.py       # needs the key of the model in MIND

bench/ask_back.py measures when the other side asks back, with a stand-in for the model. This shows what it says then.
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src")]

import anthropic

from anruf_trainer import minds, prompts
from anruf_trainer.scenarios import DOCTOR

TALKS = {
    "name": ("Praxis Doktor Weber, guten Tag.", "Guten Tag, ich brauche einen Termin.", "Gern. Wie ist Ihr Name?", "Hier ist Frau Jensen."),
    "date of birth": ("Praxis Doktor Weber, guten Tag.", "Hier ist Anna Krause, ich brauche einen Termin.", "Gern. Und Ihr Geburtsdatum?", "Am dritten Mai neunzehnhundertneunzehn."),
    "phone number": ("Praxis Doktor Weber, guten Tag.", "Können Sie mich zurückrufen?", "Ja, unter welcher Nummer?", "Null eins sieben eins drei neun zwei null null sechs vier."),
    "appointment": ("Praxis Doktor Weber, guten Tag.", "Hier ist Anna Krause, ich brauche einen Termin.", "Dienstag um acht Uhr zwanzig oder Donnerstag um halb elf, was passt Ihnen?", "Am Donnerstag bitte."),
}


async def answer(client: anthropic.AsyncAnthropic, mind: minds.Mind, kind: str, talk: tuple[str, ...]) -> str:
    """As on the line: LiveKit sends an instruction from the middle of a call as the caller's, in tags, before their words."""
    turns = [{"role": "user", "content": "(The phone rings.)"}]
    turns += [{"role": "assistant" if n % 2 == 0 else "user", "content": text} for n, text in enumerate(talk)]
    instruction = f"<instructions>\n{prompts.ASK_TO_SPELL if kind == 'name' else prompts.ASK_BACK}\n</instructions>"
    turns[-1] = {"role": "user", "content": [{"type": "text", "text": text} for text in (instruction, talk[-1])]}
    reply = await client.messages.create(model=mind.live, max_tokens=200, system=prompts.role(DOCTOR), messages=turns, **mind.quick)
    return " ".join(block.text for block in reply.content if block.type == "text")


async def main() -> None:
    mind = minds.chosen()
    client = anthropic.AsyncAnthropic(api_key=os.environ[mind.key], base_url=mind.url)
    replies = await asyncio.gather(*(answer(client, mind, *talk) for talk in TALKS.items()))
    for (kind, talk), reply in zip(TALKS.items(), replies, strict=True):
        print(f"{kind}: {talk[-1]}\n    -> {reply}")


if __name__ == "__main__":
    asyncio.run(main())
