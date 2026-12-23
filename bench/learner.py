"""A learner made of a model: answers what the other side asks, in the German of somebody who is still learning."""

from __future__ import annotations

import os
from collections.abc import Sequence
from dataclasses import dataclass

import anthropic

from anruf_trainer.interview import Interview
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
_AN_APPLICANT = """You play a job applicant on the phone. The job: {job}. {level}
Who you are: {person}
How you answer: {how}
Write only the words you say next, in {language}, {length}. Answer what they have just asked. Numbers as words. No notes, \
no names of speakers. If they ask whether you have questions, ask one short question; the next time say you have none. \
If they say goodbye, only say "{goodbye}"."""
_LEVELS = {
    "de": {
        "language": "German",
        "level": "You are learning German, level B2, and you sound like it: about every third answer has one typical "
        "mistake, such as a wrong article or case, or the verb in the wrong place.",
        "goodbye": "Danke, tschüss.",
        "advice": "Man sollte immer",
    },
    "en": {
        "language": "English",
        "level": "English is not your first language. You speak simply and make a small mistake now and then.",
        "goodbye": "Thank you, goodbye.",
        "advice": "You should always",
    },
}
_ENGINEER = (
    "Pavel, software engineer. Last job: two years in a small firm with an online shop, alone responsible for the server. "
    "Once a full disk stopped all orders for forty minutes on a Friday; he deleted old logs, then wrote a small script "
    "that warns at eighty percent, and it never happened again. He left because the firm was sold."
)
HOW_THEY_ANSWER = {  # and how long
    "holds": (
        "Every answer is one real case: where, what broke, what you did yourself, one number, how it ended.",
        "three to five sentences",
    ),
    "advice": (
        "On the second topic they ask about you only give general advice ('{advice} ...'), never a real case, "
        "also when they ask again. On all other topics you tell a real case with a number and its ending.",
        "two to four sentences",
    ),
    "we": (
        "You always say 'wir' and 'das Team' and never what you did yourself, also when they ask for it. You do give "
        "numbers and endings.",
        "two to four sentences",
    ),
}


def applicant(held: Interview, kind: str, length: str | None = None) -> str:
    """Somebody in a job interview, with one known weakness."""
    how, usual = HOW_THEY_ANSWER[kind]
    job, level = held.job or "software engineer", _LEVELS[held.language]
    how = how.format(advice=level["advice"])
    return _AN_APPLICANT.format(job=job, person=_ENGINEER, how=how, length=length or usual, **level)


@dataclass(frozen=True)
class Learner:
    client: anthropic.AsyncAnthropic
    model: str

    async def next(self, scenario: Scenario | Interview, talk: Sequence[tuple[str, str]]) -> str:
        """The next words of the caller. `talk` holds (speaker, text), the last one by the other side."""
        if isinstance(scenario, Interview):
            return await self.say(applicant(scenario, "holds"), talk)
        system = _WHAT_TO_DO.format(person=PEOPLE[scenario.id], place=scenario.place, goal=scenario.goal)
        return await self.say(system, talk)

    async def say(self, system: str, talk: Sequence[tuple[str, str]]) -> str:
        answer = await self.client.messages.create(
            model=self.model,
            max_tokens=300,
            system=system,
            messages=[
                {"role": "assistant" if speaker == "caller" else "user", "content": without_tags(text)}
                for speaker, text in talk
            ],
            thinking={"type": "disabled"},
        )
        return " ".join(block.text for block in answer.content if block.type == "text").strip()


def learner_of(mind: Mind) -> Learner:
    return Learner(anthropic.AsyncAnthropic(api_key=os.environ[mind.key], base_url=mind.url), mind.live)
