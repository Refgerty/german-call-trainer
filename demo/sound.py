"""The sound of a recording, as one track and loud enough for a phone speaker."""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

_GAIN = 3.0


def heard(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path)) as file:
        samples = np.frombuffer(file.readframes(file.getnframes()), np.int16)
        return samples.reshape(-1, file.getnchannels()).astype(np.int32).mean(axis=1).astype(np.int16), file.getframerate()


def louder(samples: np.ndarray) -> np.ndarray:
    """Three times as loud where it is quiet. Loud parts are bent, not cut off."""
    return (np.tanh(_GAIN * samples.astype(np.float32) / 32768) * 32767).astype(np.int16)


def save(path: Path, samples: np.ndarray, rate: int) -> None:
    with wave.open(str(path), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(rate)
        file.writeframes(samples.tobytes())
