"""Slower speech at the same pitch. The German voices have no speed setting, so it is done here."""

from __future__ import annotations

from collections.abc import Iterator

import av
import numpy as np


class Slower:
    """Stretches speech piece by piece while it comes in."""

    def __init__(self, sample_rate: int, tempo: float) -> None:
        self._rate = sample_rate
        self._graph = av.filter.Graph()
        source = self._graph.add_abuffer(sample_rate=sample_rate, format="s16", layout="mono", time_base=None)
        self._graph.link_nodes(source, self._graph.add("atempo", str(tempo)), self._graph.add("abuffersink")).configure()

    def feed(self, samples: np.ndarray) -> np.ndarray:
        frame = av.AudioFrame.from_ndarray(samples.reshape(1, -1), format="s16", layout="mono")
        frame.sample_rate = self._rate
        self._graph.push(frame)
        return self._ready()

    def close(self) -> np.ndarray:
        """The rest that was still held back."""
        self._graph.push(None)
        return self._ready()

    def _ready(self) -> np.ndarray:
        pieces = [frame.to_ndarray().reshape(-1) for frame in self._pull()]
        return np.concatenate(pieces).astype(np.int16) if pieces else np.zeros(0, np.int16)

    def _pull(self) -> Iterator[av.AudioFrame]:
        while True:
            try:
                yield self._graph.pull()
            except (av.BlockingIOError, av.EOFError):
                return
