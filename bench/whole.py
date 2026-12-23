"""Whole practice calls between a learner made of a model and the real agents, as text: no sound and no line.

    python bench/whole.py --mind deepseek --runs 3          # nine calls at once, about half a minute
    python bench/whole.py --mind deepseek --runs 1 --show   # to read them
"""

from __future__ import annotations

import argparse
import asyncio
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from statistics import median
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from livekit.agents import AgentSession, llm

from anruf_trainer import agents, engines
from anruf_trainer.heard import Turn
from anruf_trainer.judge import Judge, judge_of
from anruf_trainer.minds import MINDS
from anruf_trainer.review import Review, aloud, check
from anruf_trainer.scenarios import SCENARIOS, Scenario
from anruf_trainer.state import Call
from bench.learner import Learner, learner_of
from bench.talk import JOB, PEOPLE, PETS, ROLE, Answer

MOST_TURNS = 14
# What the caller has told, and the question nobody has to ask after that.
TOLD = {
    r"\b(Anna|Marek|Lucia) \w+": r"wie heißen Sie|(wie ist|brauche|sagen Sie)[^.?!]* Ihren? \w*name",
    r"\bich (bin|arbeite als) \w*(schwester|pflegerin)": JOB,
    r"\b(allein|alleine|nur ich)\b": PEOPLE,
    r"\b(keine|ohne) (haus)?tiere": PETS,
    r"\bam ersten Dezember\b": r"wann sind Sie[^.?!]*gezogen",
    r"\bMai neunzehnhundertneunzig\b": r"Geburtsdatum|wann sind Sie geboren",
    r"\b(gesetzlich|AOK)\b": r"gesetzlich oder privat",
}


@dataclass
class Listening:
    """Keeps what the judge was given and what it said."""

    judge: Judge
    turns: tuple[Turn, ...] = ()
    review: Review | None = None
    done: asyncio.Event = field(default_factory=asyncio.Event)

    async def review_of(self, scenario: Scenario, turns: Sequence[Turn]) -> Review | None:
        self.turns = tuple(turns)
        self.review = await self.judge.review(scenario, turns)
        self.done.set()
        return self.review


@dataclass(frozen=True)
class Ended:
    scenario: Scenario
    turns: tuple[Turn, ...]
    by_itself: bool
    review: str

    @property
    def lines(self) -> list[str]:
        """What the role said after its first words."""
        return [turn.text for turn in self.turns[1:] if turn.speaker == "other"]

    @property
    def broken(self) -> list[str]:
        answers = [Answer("de", line, (), 0.0) for line in self.lines]
        return [f"{name}: {a.text}" for a in answers for name, holds in ROLE if not holds(a)]

    @property
    def asked_again(self) -> list[str]:
        """Questions about something the caller had already told. Asking to spell a name is fine."""
        known: set[str] = set()
        found = []
        for turn in self.turns:
            if turn.speaker == "caller":
                known |= {question for told, question in TOLD.items() if re.search(told, turn.text, re.I)}
            elif "buchstab" not in turn.text and any(re.search(question, turn.text, re.I) for question in known):
                found.append(turn.text)
        return found


async def one(mind: llm.LLM, judge: Judge, learner: Learner, scenario: Scenario) -> Ended:
    call, said, listening = Call(), [], Listening(judge)
    session = AgentSession(llm=mind)

    @session.on("conversation_item_added")
    def _remember(event) -> None:
        if isinstance(event.item, llm.ChatMessage) and event.item.text_content:
            caller = event.item.role == "user"
            said.append(("caller" if caller else "other", event.item.text_content))
            (call.caller_said if caller else call.other_said)(event.item.text_content)

    await session.start(agents.OtherSide(call, SimpleNamespace(review=listening.review_of), scenario))
    await asyncio.sleep(0.2)
    for _ in range(MOST_TURNS):
        await session.run(user_input=await learner.next(scenario, said))
        await asyncio.sleep(0.1)
        if by_itself := isinstance(session.current_agent, agents.Debrief):
            await asyncio.wait_for(listening.done.wait(), 30)
            break
    turns = listening.turns or call.turns
    await session.aclose()
    review = listening.review
    return Ended(scenario, turns, by_itself, aloud(check(review, turns), scenario) if review else "no review")


def _without_a_room() -> None:
    async def nothing(*_args) -> None:
        pass

    room = SimpleNamespace(local_participant=SimpleNamespace(set_attributes=nothing))
    agents.get_job_context = lambda: SimpleNamespace(room=room)
    agents._fill_cache = nothing
    engines.ears = lambda _patience: None
    engines.voice = lambda _name: SimpleNamespace(prewarm=lambda: None)


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mind", choices=MINDS, default="claude")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--show", action="store_true", help="print the calls")
    args = parser.parse_args()
    _without_a_room()
    mind = MINDS[args.mind]
    live, judge, learner = engines.LiveMind(mind), judge_of(mind), learner_of(mind)
    ended = await asyncio.gather(
        *(one(live, judge, learner, scenario) for scenario in SCENARIOS.values() for _ in range(args.runs))
    )
    for call in ended:
        if args.show:
            print(f"\n===== {call.scenario.id}, {'ended by itself' if call.by_itself else 'NEVER ENDED'}")
            print("\n".join(f"{'  >' if turn.speaker == 'caller' else '   '} {turn.text}" for turn in call.turns))
            print(f"--- {call.review}")
        for problem in (*call.broken, *(f"asked again: {line}" for line in call.asked_again)):
            print(f"BROKEN {call.scenario.id}: {problem}")
    turns = [sum(turn.speaker == "caller" for turn in call.turns) for call in ended]
    print(
        f"{live.model}: {sum(call.by_itself for call in ended)} of {len(ended)} calls ended with a goodbye and a review, "
        f"{median(turns):.0f} answers by the caller (at most {max(turns)}), "
        f"{sum(len(call.broken) for call in ended)} broken rules and {sum(len(call.asked_again) for call in ended)} "
        f"questions about something already said in {sum(len(call.lines) for call in ended)} lines"
    )


if __name__ == "__main__":
    asyncio.run(main())
