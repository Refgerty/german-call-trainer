"""How many planted mistakes does the review find, and how often does it correct good German?

    python bench/run_review.py --mind claude --effort low --runs 2
    python bench/run_review.py --mind deepseek --model deepseek-v4-pro
    python bench/run_review.py --mind deepseek --new        # calls the instructions were never adjusted to
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quoteguard import tokenize

from anruf_trainer.heard import Turn, Word, heard_twice
from anruf_trainer.judge import Judge, judge_of
from anruf_trainer.minds import MINDS
from anruf_trainer.review import check
from anruf_trainer.scenarios import SCENARIOS
from bench.calls import CALLS, Call, Planted
from bench.new_calls import NEW_CALLS


def as_turns(call: Call) -> Sequence[Turn]:
    turns = []
    for number, (speaker, text) in enumerate(call.turns, start=1):
        unsure = call.unsure.get(number, ())
        words = tuple(Word(w, 0.4 if w.strip(".,?!") in unsure else 0.97) for w in text.split())
        turns.append(Turn(speaker, text, words if speaker == "caller" else ()))
    return turns if call.again is None else heard_twice(turns, call.again)


def holds(text: str, part: str) -> bool:
    words, wanted = tokenize(text), tokenize(part)
    return any(words[i : i + len(wanted)] == wanted for i in range(len(words) - len(wanted) + 1))


def finds(fix, planted: Planted) -> bool:
    return fix.turn == planted.turn and any(holds(fix.better, right) for right in planted.right)


async def one(judge: Judge, call: Call) -> dict:
    turns = as_turns(call)
    started = time.perf_counter()
    review = await judge.review(SCENARIOS[call.scenario], turns)
    seconds = time.perf_counter() - started
    if review is None:
        return {"call": call.id, "failed": True, "seconds": seconds}
    checked = check(review, turns)
    found = [p for p in call.planted if any(finds(fix, p) for fix in checked.fixes)]
    wrong = [fix for fix in checked.fixes if not any(finds(fix, p) for p in call.planted)]
    return {
        "call": call.id,
        "failed": False,
        "seconds": seconds,
        "planted": len(call.planted),
        "found": len(found),
        "missed": [p.wrong for p in call.planted if p not in found],
        "false": [f"{fix.said} -> {fix.better}" for fix in wrong],
        "dropped": [f"{said} ({reason.value})" for said, reason in checked.dropped],
        "goal": checked.reached == call.reached,
        "good": checked.good.said if checked.good else None,
    }


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mind", choices=MINDS, default="claude")
    parser.add_argument("--model")
    parser.add_argument("--effort", default="low", help="how long it may think: low, medium, high; none for DeepSeek")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--only", nargs="*", default=[""], help="calls whose name contains one of these")
    parser.add_argument("--new", action="store_true", help="the calls in bench/new_calls.py")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    judge = judge_of(MINDS[args.mind], args.model, args.effort)
    gate = asyncio.Semaphore(6)

    async def guarded(call: Call) -> dict:
        async with gate:
            return await one(judge, call)

    calls = [call for call in (NEW_CALLS if args.new else CALLS) if any(part in call.id for part in args.only)]
    results = await asyncio.gather(*(guarded(call) for call in calls for _ in range(args.runs)))
    done = [r for r in results if not r["failed"]]
    clean = [r for r in done if not r["planted"]]
    seconds = sorted(r["seconds"] for r in done)
    print(
        f"{judge.model} {args.effort}: found {sum(r['found'] for r in done)}/{sum(r['planted'] for r in done)}, "
        f"false corrections {sum(len(r['false']) for r in done)} in {len(done)} calls "
        f"({sum(bool(r['false']) for r in clean)} of {len(clean)} clean calls hit), "
        f"goal judged right {sum(r['goal'] for r in done)}/{len(done)}, "
        f"dropped {sum(len(r['dropped']) for r in done)}, failed {len(results) - len(done)}, "
        f"seconds median {median(seconds):.1f} max {seconds[-1]:.1f}"
    )
    for result in results:
        notes = {k: result[k] for k in ("missed", "false", "dropped") if result.get(k)}
        if not result.get("goal", True):
            notes["goal"] = "judged wrong"
        if args.json or notes or result["failed"]:
            print("  ", result["call"], json.dumps(result if args.json else notes, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
