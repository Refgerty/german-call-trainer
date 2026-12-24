"""What is still wrong without anybody noticing, if a second recogniser listens and the other side asks back?

    python bench/doubt.py                  # over a phone line
    python bench/doubt.py --line street    # or microphone

It reads two finished runs from bench/runs and needs neither a key nor a network. The first recogniser leads the
conversation. Where the second one wrote down another name, another day or another number, the other side asks back.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import astuple, dataclass
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src"), str(Path(__file__).resolve().parents[1])]

from anruf_trainer.doubt import doubtful
from bench.patients import ARRIVED, SENTENCES, outcome

RUNS = Path(__file__).with_name("runs")
FIRST, SECOND = "today", "nova"


@dataclass(frozen=True)
class Tally:
    answers: int = 0
    wrong: int = 0  # the first recogniser alone, nobody notices
    unnoticed: int = 0  # wrong, and the second one agrees
    asked: int = 0
    for_nothing: int = 0  # asked back although the first one was right

    def __add__(self, other: Tally) -> Tally:
        return Tally(*(mine + theirs for mine, theirs in zip(astuple(self), astuple(other), strict=True)))


def tallied(first: dict, second: dict) -> dict[str, Tally]:
    """For every kind of answer: `first` and `second` hold what each recogniser wrote, by sentence and voice."""
    kinds: dict[str, Tally] = {}
    for said in SENTENCES:
        for voice, (heard, *_) in first[said.name].items():
            again = second[said.name][voice][0]
            wrong, doubt = outcome(said, heard) != ARRIVED, doubtful(said.asked, heard, again)
            one = Tally(1, wrong, wrong and not doubt, doubt, doubt and not wrong)
            kinds[said.kind] = kinds.get(said.kind, Tally()) + one
    return kinds


def written(name: str, line: str) -> dict:
    return json.loads((RUNS / f"{name}.json").read_text(encoding="utf-8"))["heard"][line]


def shown(title: str, kinds: dict[str, Tally]) -> str:
    rows = [f"{title:16}{'answers':>8}{'wrong':>8}{'unnoticed':>11}{'asked back':>12}{'for nothing':>13}"]
    for kind, tally in [*kinds.items(), ("all", sum(kinds.values(), Tally()))]:
        rows.append(f"{kind:16}{tally.answers:8}{tally.wrong:8}{tally.unnoticed:11}{tally.asked:12}{tally.for_nothing:13}")
    return "\n".join(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--line", choices=("phone", "microphone", "street"), default="phone")
    line = parser.parse_args().line
    print(shown(line, tallied(written(FIRST, line), written(SECOND, line))))


if __name__ == "__main__":
    main()
