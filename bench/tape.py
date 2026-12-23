"""Records both sides of a call on one time line, the way somebody in the room would have heard it."""

from __future__ import annotations

import wave
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

RATE = 24000
CALLER, AGENT = "caller", "other"
_SLACK = 0.12  # seconds; a smaller gap is only a late frame, a longer one is a real pause


@dataclass
class Tape:
    started: float | None = None
    _pieces: list[tuple[int, np.ndarray]] = field(default_factory=list)
    _ends: dict[str, int] = field(default_factory=dict)

    def add(self, side: str, moment: float, samples: np.ndarray) -> None:
        """`moment` is when the first of these samples was heard."""
        if self.started is None:
            self.started = moment
        place = max(0, round(self.at(moment) * RATE))
        end = self._ends.get(side)
        if end is not None and place - end < _SLACK * RATE:
            place = end
        self._pieces.append((place, samples.copy()))
        self._ends[side] = place + len(samples)

    def at(self, moment: float) -> float:
        """Seconds since the first sound."""
        return moment - (self.started if self.started is not None else moment)

    def sound(self) -> np.ndarray:
        mixed = np.zeros(max(self._ends.values(), default=0), np.int32)
        for place, samples in self._pieces:
            mixed[place : place + len(samples)] += samples
        limits = np.iinfo(np.int16)
        return np.clip(mixed, limits.min, limits.max).astype(np.int16)

    def save(self, path: Path) -> None:
        with wave.open(str(path), "wb") as file:
            file.setnchannels(1)
            file.setsampwidth(2)
            file.setframerate(RATE)
            file.writeframes(self.sound().tobytes())
