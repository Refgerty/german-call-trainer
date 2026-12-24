"""How often does the gate decide wrongly? Asked with versions whose truth is known. About half a minute.

    python bench/gate_itself.py

Sixty sentences with four voices each, on one line or on three. Some sentences are hard for every version. By chance
three recordings in a hundred come out differently, and the new version loses a given number more on top of that.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]  # needs numpy and nothing else, the trainer need not be installed

import numpy as np

from bench.gate import HOLD, LOST_MARGIN, RELEASE, SURE, UNCLEAR, interval

TIMES, BY_CHANCE = 400, 0.03
VOICES, SENTENCES = 4, 60


def decision(rng: np.random.Generator, lines: int, worse: float) -> str:
    names = np.repeat(np.arange(SENTENCES), VOICES * lines)
    hard = rng.beta(0.4, 1.2, SENTENCES)[names]
    lost, chance = rng.random(len(names)) < hard, rng.random(len(names))
    old = lost ^ (chance < BY_CHANCE / 2)
    new = lost ^ ((chance >= BY_CHANCE / 2) & (chance < BY_CHANCE))
    more = rng.random(len(names)) < worse / (1 - hard.mean())  # can only hit what the old version understood
    low, high = interval((new | more).astype(float) - old, names, SURE)
    return RELEASE if high <= LOST_MARGIN else HOLD if low > 0 else UNCLEAR


def main() -> None:
    rng = np.random.default_rng(2026)
    print(f"{'recordings':>10}  {'loses more, of 100':>18}  {'released':>8}  {'held':>6}  {'not enough evidence':>19}")
    for lines in (1, 3):
        for worse in (0.0, 0.02, 0.05):
            answers = [decision(rng, lines, worse) for _ in range(TIMES)]
            shares = [f"{100 * answers.count(answer) / TIMES:.0f} %" for answer in (RELEASE, HOLD, UNCLEAR)]
            print(f"{SENTENCES * VOICES * lines:>10}  {100 * worse:>18.0f}  {shares[0]:>8}  {shares[1]:>6}  {shares[2]:>19}", flush=True)


if __name__ == "__main__":
    main()
