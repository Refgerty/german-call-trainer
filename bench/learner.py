"""A learner made of a model: answers what the other side asks, in the German of somebody who is still learning."""

from __future__ import annotations

import os
from collections.abc import Sequence
from dataclasses import dataclass

import anthropic

from anruf_trainer.minds import Mind
from anruf_trainer.scenarios import Scenario
from anruf_trainer.speech import without_tags

PEOPLE = {
    "doctor": "Anna Novak, born on the third of May nineteen ninety, insured with the AOK, never been to this practice",
    "office": "Marek Novak, moved in on the first of December, registers only himself, does not know the long German words",
    "flat": "Lucia Marin, a nurse, would live there alone, no pets",
}
_WHAT_TO_DO = """You play {person}. You are learning German, level A2 to B1, and you are on the phone with {place}. \
You want {goal}.

Write only the words you say next, in German, one or two short sentences. Answer everything they have just asked. \
You sound like a learner: simple words, and in about every second answer one typical mistake, such as a wrong article \
or case, the verb in the wrong place, or the wrong helping verb. Write numbers and dates as words. No notes, no \
translation, no names of speakers.
When you have what you want, say thank you and goodbye. If they say goodbye, only say "Auf Wiederhören."."""


@dataclass(frozen=True)
class Learner:
    client: anthropic.AsyncAnthropic
    model: str

    async def next(self, scenario: Scenario, talk: Sequence[tuple[str, str]]) -> str:
        """The next words of the caller. `talk` holds (speaker, text), the last one by the other side."""
        answer = await self.client.messages.create(
            model=self.model,
            max_tokens=200,
            system=_WHAT_TO_DO.format(person=PEOPLE[scenario.id], place=scenario.place, goal=scenario.goal),
            messages=[
                {"role": "assistant" if speaker == "caller" else "user", "content": without_tags(text)}
                for speaker, text in talk
            ],
            thinking={"type": "disabled"},
        )
        return " ".join(block.text for block in answer.content if block.type == "text").strip()


def learner_of(mind: Mind) -> Learner:
    return Learner(anthropic.AsyncAnthropic(api_key=os.environ[mind.key], base_url=mind.url), mind.live)
