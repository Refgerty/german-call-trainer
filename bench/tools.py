"""Does the other side use a tool that nobody asked for? One wrong one ends the call or slows it down for good.

    python bench/tools.py --mind deepseek --runs 1      # every moment of every written call, half a minute
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from livekit.agents import llm

from anruf_trainer import agents, engines
from anruf_trainer.heard import Turn
from anruf_trainer.interview import ANY_JOB
from anruf_trainer.minds import MINDS
from anruf_trainer.scenarios import SCENARIOS
from anruf_trainer.state import Call
from bench.calls import CALLS
from bench.interviews import INTERVIEWS, NEW_INTERVIEWS


# somebody who stops to think right after the first sentence
SHORT = ("Ich bin Pavel, Softwareentwickler.", "Ich bin Pavel. Es geht um die Stelle im Team Server.", "Ich heiße Elena, ich bin Köchin.")


def moments() -> list[tuple[str, tuple[Turn, ...]]]:
    """Every written call up to every sentence of the caller, but the last: there they say goodbye."""
    phone = [(call.scenario, tuple(Turn(*turn) for turn in call.turns)) for call in CALLS]
    talks = [*phone, *(("interview", written.turns) for written in (*INTERVIEWS, *NEW_INTERVIEWS))]
    opening = Turn("other", ANY_JOB.opening)
    found = [("interview", (opening, Turn("caller", words))) for words in SHORT for _ in range(8)]
    for name, turns in talks:
        ends = [number for number, turn in enumerate(turns, 1) if turn.speaker == "caller"]
        found += [(name, turns[:end]) for end in ends[:-1]]
    return found


async def tools_used(mind: llm.LLM, name: str, turns: tuple[Turn, ...]) -> tuple[str, tuple[str, ...]]:
    held = ANY_JOB if name == "interview" else SCENARIOS[name]
    part = (agents.Interviewer if name == "interview" else agents.OtherSide)(Call(), None, held)
    context = llm.ChatContext.empty()
    context.add_message(role="system", content=part.instructions)
    for turn in turns:
        context.add_message(role="user" if turn.speaker == "caller" else "assistant", content=turn.text)
    tools = part.offered(context, part.tools) if name == "interview" else part.tools
    text, used = "", []
    async with mind.chat(chat_ctx=context, tools=list(tools)) as stream:
        async for chunk in stream:
            if chunk.delta:
                text += chunk.delta.content or ""
                used += [call.name for call in chunk.delta.tool_calls]
    return text, tuple(used)


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mind", choices=MINDS, default="claude")
    parser.add_argument("--runs", type=int, default=1)
    args = parser.parse_args()
    mind, gate = engines.LiveMind(MINDS[args.mind]), asyncio.Semaphore(12)

    async def one(name: str, turns: tuple[Turn, ...]):
        async with gate:
            return name, turns, *await tools_used(mind, name, turns)

    results = await asyncio.gather(*(one(*moment) for moment in moments() for _ in range(args.runs)))
    asked, used = Counter(), Counter()
    for name, turns, text, tools in results:
        kind = ("interview" if name == "interview" else "phone call", "first answer" if len(turns) == 2 else "later")
        asked[kind] += 1
        for tool in tools:
            used[(*kind, tool)] += 1
            print(f"{name}, turn {len(turns)}: [{tool}] {turns[-1].text!r} -> {text!r}")
    for kind, count in sorted(asked.items()):
        wrong = {tool: number for (*where, tool), number in used.items() if tuple(where) == kind}
        print(f"{', '.join(kind)}: {sum(wrong.values())} tools nobody asked for in {count} moments {wrong or ''}")


if __name__ == "__main__":
    asyncio.run(main())
