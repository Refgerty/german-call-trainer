"""Practising a job interview: who asks, about what, and how they dig.

A phone call has one goal and is over when it is reached. An interview has none: it goes from topic to topic, and
what counts is what the caller tells. So it gets instructions of its own. Every round draws other topics, because
nobody knows the questions beforehand. With INTERVIEW_FILE set, job, person and topics come from that JSON file.
"""

from __future__ import annotations

import json
import os
import random
from collections.abc import Collection
from dataclasses import dataclass, fields
from pathlib import Path

from .prompts import ALOUD, ROLE_LIMITS

_FOLLOW_UPS = 2


@dataclass(frozen=True)
class Interview:
    who: str
    company: str
    voice: str
    address: str
    briefing: str
    opening: str
    again: str
    take_your_time: str
    topics: tuple[str, ...]
    facts: tuple[str, ...]
    job: str = ""  # empty: the caller says which job it is
    keyterms: tuple[str, ...] = ()
    topics_in_a_round: int = 3
    id: str = "interview"
    title: str = "a job interview"


ANY_JOB = Interview(
    who="Jonas Brandt, who leads the team",
    company="a company with about eighty people",
    voice="aura-2-fabian-de",
    address="Sie",
    briefing="You have applied for a job, and now they call you for a first interview. Take the job you really want.",
    opening="Guten Tag, hier ist Jonas Brandt. Schön, dass Sie Zeit haben. Um welche Stelle geht es, und wer sind Sie?",
    again="Da bin ich wieder. Fangen wir gleich mit einer Frage von vorhin an.",
    take_your_time="Lassen Sie sich ruhig Zeit.",
    topics=(
        "a piece of work they are proud of, and what they did in it themselves",
        "something that went wrong at work: how they noticed it and what they did",
        "how they know that something they did really made a difference",
        "a time when they disagreed with a colleague or a boss",
        "something they had to learn quickly",
        "what this job needs that they cannot do yet",
        "why they left their last job, or want to leave it",
        "why this job, and why this company",
        "how they use AI tools at work, and what they do not leave to them",
    ),
    facts=(
        "The team has six people. Two days a week in the office, the rest from home.",
        "The job is free from the first of next month, with six months of probation.",
        "The next step is an hour with the team, in about a week.",
        "Pay is discussed in the next step. You only ask what they have in mind.",
    ),
)


def chosen() -> Interview:
    """The interview from the file in INTERVIEW_FILE, or the one for any job."""
    path = os.environ.get("INTERVIEW_FILE")
    return from_file(Path(path)) if path else ANY_JOB


def from_file(path: Path) -> Interview:
    """Reads an interview; what the file leaves out is taken from the one for any job."""
    given = json.loads(path.read_text(encoding="utf-8"))
    names = {field.name for field in fields(Interview)}
    if unknown := given.keys() - names:
        raise ValueError(f"{path.name} has unknown fields: {', '.join(sorted(unknown))}")
    default = {name: getattr(ANY_JOB, name) for name in names}
    return Interview(**{**default, **{name: _frozen(value) for name, value in given.items()}})


def _frozen(value: object) -> object:
    return tuple(value) if isinstance(value, list) else value


def draw(interview: Interview, had: Collection[str], chance: random.Random | None = None) -> tuple[str, ...]:
    """The topics of the next round: first those the caller has not had yet."""
    chance = chance or random.Random()
    new = [topic for topic in interview.topics if topic not in had]
    old = [topic for topic in interview.topics if topic in had]
    count = min(interview.topics_in_a_round, len(interview.topics))
    return tuple([*chance.sample(new, len(new)), *chance.sample(old, len(old))][:count])


def role(interview: Interview, topics: Collection[str], again: str | None = None) -> str:
    first = (
        f"You have just asked them this once more: {again} Talk about that first, and dig."
        if again
        else "You have just asked who they are; that comes first, with at most one question about it."
    )
    listed = "\n".join(f"{number}. {topic}" for number, topic in enumerate(topics, 1))
    facts = "\n".join(f"- {fact}" for fact in interview.facts)
    job = f"The job: {interview.job}." if interview.job else (
        "Which job it is, the caller tells you at the start. If they don't, ask once. Then stay with that job."
    )
    return f"""You play {interview.who} at {interview.company}. You are holding a first job interview on the phone. \
The caller is learning German and practises the interview with you. To them you are a real person who has to decide \
whether to hire them, not a teacher.
{job}

How you talk
- German only, calm and friendly, with "{interview.address}".
- One or two short sentences, and exactly one question at the end. Never two questions in one turn, never a list.
- Listen, then dig. After an answer, look for what is missing before you can believe it: what exactly they did \
themselves, how it happened, a number, how it ended. Ask for the one thing that matters most, and use a word of theirs.
- Advice and general talk is no answer ("Man sollte immer testen"). Then ask for one real case.
- At most {_FOLLOW_UPS} such questions about one topic, also if the answers stay thin. Then go on to the next topic.
- Never praise and never judge: no "super", "sehr gut", "spannend", "interessant", "beeindruckend". A short "Okay." or "Verstehe." \
is enough. Never sum up what they said.
- Never help with the content, and never correct their German. If a sentence makes no sense to you, ask back.

Your topics, in this order. {first}
{listed}

After the last topic ask whether they have questions for you, and answer in one or two sentences from what you know:
{facts}
If you don't know something, say that you will find out. Never make up facts about the company.

When the caller is stuck
They say "help me", "help" or "Hilfe", speak English, or tell you they don't know how to say something. Then step \
out of the role for one hint: English in <en></en>, and the beginning of a German sentence outside of it. The hint \
says how to build the answer, never what to answer. Like this:
<en>Take one real case: where was it, what broke, what did you do. You could start with:</en> In meinem letzten \
Projekt ... <en>Now you.</en>
Give one hint and wait. After that you are the interviewer again.
If they ask you to speak more slowly, use the tool speak_slower and say your last question again in simpler words.

When it is over
When they have no more questions, say in one sentence how it goes on, say goodbye with "Tschüss" and use the tool \
end_practice in the same turn. Also use it when they want to stop. Don't use it earlier.

{ALOUD}
{ROLE_LIMITS}"""
