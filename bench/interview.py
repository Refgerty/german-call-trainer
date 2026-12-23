"""Whole practice interviews as text: a model plays the caller, the real agents ask and review.

    python bench/interview.py --mind deepseek --runs 1 --show     # one interview per kind of caller, about a minute

The callers are told what is wrong with their answers, so it is known what the review should find.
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

from anruf_trainer import agents, engines, interview
from anruf_trainer.heard import Turn
from anruf_trainer.interview_review import (
    CheckedTold,
    German,
    Told,
    aloud_german,
    aloud_told,
    check_german,
    check_told,
    what_next,
)
from anruf_trainer.judge import Judge, judge_of
from anruf_trainer.minds import MINDS
from anruf_trainer.speech import without_tags
from anruf_trainer.state import Call
from bench.learner import Learner, applicant, learner_of
from bench.whole import _without_a_room

MOST_TURNS = 22
# what the review may name as the gap of each kind of applicant (bench/learner.py)
PLANTED = {
    "holds": frozenset({"none"}),
    "advice": frozenset({"no_case", "not_answered"}),
    "we": frozenset({"no_own_part"}),
}
PRAISE = re.compile(
    r"\b(super|toll|spannend|interessant|beeindruckend|großartig|klasse|sehr gut|sehr schön|prima|perfekt"
    r"|great|awesome|very good|interesting|impressive|excellent|perfect|amazing|love that)\b",
    re.I,
)


@dataclass
class Held:
    held: interview.Interview
    kind: str
    turns: tuple[Turn, ...]
    by_itself: bool
    told: Told | None
    german: German | None
    topics: frozenset[str] = field(default_factory=frozenset)

    @property
    def checked(self) -> CheckedTold | None:
        return check_told(self.told, self.turns) if self.told else None

    @property
    def aloud(self) -> str:
        if not self.checked:
            return "no review"
        if self.held.language == "en":
            return f"{aloud_told(self.checked, 'en')} {what_next(self.checked.asked)}"
        german = check_german(self.german, self.turns) if self.german else None
        return f"{aloud_told(self.checked)} {aloud_german(german, self.checked.asked)}"

    @property
    def broken(self) -> list[str]:
        """Rules of the interviewer that code can check."""
        found = []
        for turn in self.turns[1:-1]:  # the last one says how it goes on and goodbye
            if turn.speaker == "caller":
                continue
            text = without_tags(turn.text)
            if text.count("?") > 1:
                found.append(f"two questions: {text}")
            if PRAISE.search(text):
                found.append(f"praise: {text}")
            if len(re.findall(r"[.!?]+(?:\s|$)", text)) > 3:
                found.append(f"too long: {text}")
            if re.search(self._foreign, text):
                found.append(f"address or language: {text}")
        return found

    @property
    def _foreign(self) -> str:
        if self.held.language == "en":
            return r"\b(Sie|du|und|ich|nicht)\b"
        return r"\bSie\b|\bIhnen\b" if self.held.address == "du" else r"\b(du|dir|dich)\b"


async def one(mind: llm.LLM, judge: Judge, caller: Learner, held: interview.Interview, kind: str) -> Held:
    system = applicant(held, kind)
    call, said, done, seen = Call(), [], asyncio.Event(), {}
    session = AgentSession(llm=mind)

    @session.on("conversation_item_added")
    def _remember(event) -> None:
        if isinstance(event.item, llm.ChatMessage) and event.item.text_content:
            speaker = "caller" if event.item.role == "user" else "other"
            said.append((speaker, event.item.text_content))
            (call.caller_said if speaker == "caller" else call.other_said)(event.item.text_content)

    async def weigh(scenario: interview.Interview, turns: Sequence[Turn]) -> Told | None:
        seen["turns"] = tuple(turns)
        german = judge.correct(scenario, turns) if held.language == "de" else asyncio.sleep(0)
        seen["told"], seen["german"] = await asyncio.gather(judge.weigh(scenario, turns), german)
        done.set()
        return seen["told"]

    async def correct(_scenario: interview.Interview, _turns: Sequence[Turn]) -> German | None:
        await done.wait()
        return seen["german"]

    await session.start(agents.Interviewer(call, SimpleNamespace(weigh=weigh, correct=correct), held))
    await asyncio.sleep(0.2)
    by_itself = False
    for _ in range(MOST_TURNS):
        words = await caller.say(system, said)
        await session.run(user_input=words)
        await asyncio.sleep(0.1)
        if by_itself := isinstance(session.current_agent, agents.Debrief):
            await asyncio.wait_for(done.wait(), 40)
            break
    turns = seen.get("turns") or call.turns
    await session.aclose()
    return Held(held, kind, turns, by_itself, seen.get("told"), seen.get("german"), call.topics)


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mind", choices=MINDS, default="claude")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--only", choices=PLANTED, nargs="+", default=list(PLANTED))
    parser.add_argument("--english", action="store_true")
    parser.add_argument("--file", type=Path, help="an interview of your own")
    parser.add_argument("--show", action="store_true", help="print the interviews")
    args = parser.parse_args()
    _without_a_room()
    mind = MINDS[args.mind]
    any_job = interview.ANY_JOB_IN_ENGLISH if args.english else interview.ANY_JOB
    held = interview.from_file(args.file, any_job) if args.file else any_job
    live, judge, caller = engines.LiveMind(mind), judge_of(mind), learner_of(mind)
    results = await asyncio.gather(*(one(live, judge, caller, held, kind) for kind in args.only for _ in range(args.runs)))
    for result in results:
        if args.show:
            print(f"\n===== {result.kind}, {'ended by itself' if result.by_itself else 'NEVER ENDED'}")
            print("\n".join(f"{'  >' if t.speaker == 'caller' else '   '} {i}. {t.text}" for i, t in enumerate(result.turns, 1)))
            print(f"--- {result.aloud}")
        lack = result.checked.gap.lack if result.checked and result.checked.gap else "none"
        proposed = result.told.gap.lack if result.told and result.told.gap else "none"
        verdict = "as planted" if lack in PLANTED[result.kind] else "DIFFERENT"
        dropped = [reason.name for _, reason in result.checked.dropped] if result.checked else []
        print(f"{result.kind}: gap {lack} (proposed {proposed}), {verdict}; dropped {dropped}")
        for problem in result.broken:
            print(f"BROKEN {problem}")
    questions = [sum(turn.speaker == "other" for turn in result.turns) for result in results]
    print(
        f"{live.model}: {sum(result.by_itself for result in results)} of {len(results)} interviews ended with a goodbye "
        f"and a review, {median(questions):.0f} turns of the interviewer (at most {max(questions)}), "
        f"{sum(len(result.broken) for result in results)} broken rules in {sum(questions)} turns"
    )


if __name__ == "__main__":
    asyncio.run(main())
