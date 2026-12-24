"""May this version answer the phone?

    python bench/gate.py bench/runs/today.json bench/runs/english_too.json     # all lines that both have heard
    python bench/gate.py OLD NEW --line phone                                  # one of microphone, phone, street

Both versions have heard the same recordings (bench/words.py), so they are compared recording by recording. The rules
stand below and were written down before the first comparison. There are three answers, and one of them is "I can't tell
yet". Exit code: 0 release, 1 hold, 2 not enough evidence.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]  # needs numpy and nothing else, the trainer need not be installed

import numpy as np

from bench.patients import ARRIVED, SENTENCES, outcome

RELEASE, HOLD, UNCLEAR = "RELEASE", "HOLD", "NOT ENOUGH EVIDENCE"
LOST_MARGIN = 0.02  # at most two more lost names, dates or numbers in a hundred
EARLY_MARGIN = 0.02  # at most two more turns in a hundred that are taken as over while the caller still speaks
WAIT_MARGIN = 0.15  # seconds, the average wait after the last word
SURE, SURE_ABOUT_ONE_KIND = 0.95, 0.99  # there are seven kinds, so one of them has to stand out more clearly
_DRAWS = 10_000
_BY_NAME = {said.name: said for said in SENTENCES}


@dataclass(frozen=True)
class Heard:
    """What one version made of one recording. `early`: the turn was taken as over while the caller still spoke.

    `wait` is None if this recogniser does not decide when a turn is over.
    """

    text: str
    wait: float | None = None
    early: bool = False


@dataclass(frozen=True)
class Change:
    what: str
    before: float
    after: float
    low: float
    high: float
    margin: float | None  # None: only counted against the new version if it is surely worse
    recordings: int

    @property
    def difference(self) -> float:
        return self.after - self.before

    @property
    def verdict(self) -> str:
        if self.margin is None:
            return HOLD if self.low > 0 else RELEASE
        if self.high <= self.margin:
            return RELEASE
        return HOLD if self.low > 0 else UNCLEAR

    @property
    def needed(self) -> int | None:
        """About how many recordings would settle it, or None if it rather looks worse."""
        room = (self.margin or 0) - self.difference
        return None if room <= 0 else int(np.ceil(self.recordings * ((self.high - self.difference) / room) ** 2))


def loaded(path: Path) -> dict[tuple[str, str, str], Heard]:
    """(line, sentence, voice) -> what was heard."""
    cases = json.loads(path.read_text(encoding="utf-8"))["heard"]
    return {(line, name, voice): Heard(*heard) for line, by_name in cases.items()
            for name, by_voice in by_name.items() for voice, heard in by_voice.items()}  # fmt: skip


def interval(differences: np.ndarray, sentence_of: np.ndarray, sure: float) -> tuple[float, float]:
    """Draws whole sentences, not recordings: four voices with the same sentence are not four independent tests."""
    _, which = np.unique(sentence_of, return_inverse=True)
    sums, counts = np.bincount(which, differences), np.bincount(which)
    drawn = np.random.default_rng(1).integers(0, len(sums), (_DRAWS, len(sums)))
    means = sums[drawn].sum(axis=1) / counts[drawn].sum(axis=1)
    low, high = np.quantile(means, [(1 - sure) / 2, (1 + sure) / 2])
    return float(low), float(high)


def change(what: str, names: list[str], before: list[float], after: list[float], margin: float | None, sure: float) -> Change:
    old, new = np.array(before, float), np.array(after, float)
    return Change(what, float(old.mean()), float(new.mean()), *interval(new - old, np.array(names), sure), margin, len(names))


def lost(case: tuple[str, str, str], heard: Heard) -> bool:
    return outcome(_BY_NAME[case[1]], heard.text) != ARRIVED


def compared(old: dict, new: dict) -> list[Change]:
    cases = sorted(old.keys() & new.keys())
    if not cases:
        raise SystemExit("The two versions have no recording in common.")
    names = [name for _, name, _ in cases]
    gone = [(float(lost(case, old[case])), float(lost(case, new[case]))) for case in cases]
    changes = [change("what had to arrive was lost", names, *map(list, zip(*gone, strict=True)), LOST_MARGIN, SURE)]
    by_kind = defaultdict(list)
    for name, pair in zip(names, gone, strict=True):
        by_kind[_BY_NAME[name].kind].append((name, *pair))
    changes += [change(f"  {kind}", *map(list, zip(*rows, strict=True)), None, SURE_ABOUT_ONE_KIND) for kind, rows in by_kind.items()]
    timed = [case for case in cases if old[case].wait is not None and new[case].wait is not None]
    if timed:
        names = [name for _, name, _ in timed]
        changes.append(change("the turn ended too early", names, [old[c].early for c in timed], [new[c].early for c in timed], EARLY_MARGIN, SURE))
        both = [case for case in timed if not old[case].early and not new[case].early]
        changes.append(change("seconds until the turn is over", [n for _, n, _ in both], [old[c].wait for c in both], [new[c].wait for c in both], WAIT_MARGIN, SURE))
    return changes


def decided(changes: list[Change]) -> str:
    verdicts = {change.verdict for change in changes}
    return HOLD if HOLD in verdicts else UNCLEAR if UNCLEAR in verdicts else RELEASE


def newly_lost(old: dict, new: dict) -> list[tuple[tuple[str, str, str], str]]:
    """The recordings to listen to first: understood before, not any more."""
    return [(case, new[case].text) for case in sorted(old.keys() & new.keys()) if lost(case, new[case]) and not lost(case, old[case])]


def report(old: dict, new: dict, show: int = 12) -> str:
    changes, lines = compared(old, new), []
    for c in changes:
        unit, scale = (" s", 1) if c.what.startswith("seconds") else (" %", 100)
        digits = 2 if scale == 1 else 1
        numbers = f"{c.before * scale:6.{digits}f} -> {c.after * scale:6.{digits}f}{unit}   {c.difference * scale:+6.{digits}f}  ({c.low * scale:+.{digits}f} to {c.high * scale:+.{digits}f})"
        lines.append(f"{c.what:32} {numbers}  {'' if c.verdict == RELEASE else c.verdict.lower()}".rstrip())
    verdict = decided(changes)
    lines.append(f"\n{verdict}")
    if verdict == UNCLEAR:
        for c in changes:
            if c.verdict == UNCLEAR:
                more = f"about {c.needed} recordings would settle it, there are {c.recordings}" if c.needed else "it looks worse, but it could still be chance"
                lines.append(f"  {c.what.strip()}: {more}")
    cases = newly_lost(old, new)
    lines.append(f"\nunderstood before and not any more: {len(cases)}, the other way round: {len(newly_lost(new, old))}")
    lines += [f'  {line}, {name}, {voice}: "{_BY_NAME[name].text}" -> "{text}"' for (line, name, voice), text in cases[:show]]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("old", type=Path)
    parser.add_argument("new", type=Path)
    parser.add_argument("--line", choices=("microphone", "phone", "street"), help="only this one")
    parser.add_argument("--show", type=int, default=12, help="so many recordings that got lost")
    args = parser.parse_args()
    old, new = ({case: heard for case, heard in loaded(path).items() if args.line in (None, case[0])} for path in (args.old, args.new))
    print(report(old, new, args.show))
    return {RELEASE: 0, HOLD: 1, UNCLEAR: 2}[decided(compared(old, new))]


if __name__ == "__main__":
    sys.exit(main())
