"""The sound of a German phone ringing at the other end."""

from __future__ import annotations

import numpy as np

_TONE_HZ = 425
_LOUDNESS = 0.08
_FADE_SECONDS = 0.01


def ringing(sample_rate: int, tone: float = 1.0, pause: float = 0.6) -> np.ndarray:
    """One ring and the silence after it, as 16-bit samples."""
    time = np.arange(int(sample_rate * tone)) / sample_rate
    edge = np.minimum(1.0, np.minimum(time, tone - time) / _FADE_SECONDS)
    wave = np.sin(2 * np.pi * _TONE_HZ * time) * edge * _LOUDNESS * np.iinfo(np.int16).max
    return np.concatenate([wave, np.zeros(int(sample_rate * pause))]).astype(np.int16)


_QUIET = 120.0
_BLOCKS_PER_SECOND = 100
_KEEP_BLOCKS = 4  # a soft "h" or "f" is quieter than the limit and must not be cut off


def speech_start(samples: np.ndarray, sample_rate: int) -> int | None:
    """The sample at which somebody starts to speak, or None if all of it is quiet.

    A single loud block does not count: the voices begin with a click and are silent again after it.
    """
    size = sample_rate // _BLOCKS_PER_SECOND
    blocks = samples[: len(samples) // size * size].reshape(-1, size).astype(np.float32)
    if len(blocks) < 2:
        return None
    loud = np.sqrt(np.mean(blocks**2, axis=1)) > _QUIET
    lasting = np.flatnonzero(loud[:-1] & loud[1:])
    return max(0, int(lasting[0]) - _KEEP_BLOCKS) * size if len(lasting) else None
