"""When was the last word over? The silence after an answer counts from there.

The recogniser gives every word a time, counted from the first audio it got. LiveKit 1.8 adds these times to a wrong start
for everybody who picks up after the coach. The moments it gets lie in the future, so it takes the present: every silence
began only when the recogniser was sure that the answer is over, up to three seconds late.
"""

from __future__ import annotations

import time
from collections.abc import AsyncIterable, AsyncIterator, Sequence
from typing import Any

from livekit import rtc


class Listening:
    def __init__(self) -> None:
        self._began = 0.0
        self._offset: float | None = None

    async def through(self, audio: AsyncIterable[rtc.AudioFrame]) -> AsyncIterator[rtc.AudioFrame]:
        """Passes the audio on as it is and notes when it began."""
        async for frame in audio:
            self._began = self._began or time.time() - frame.duration
            yield frame

    def end_of(self, words: Sequence[Any]) -> float | None:
        """The moment the last of these words was over, None if the recogniser did not say."""
        end, offset = (getattr(words[-1], name, None) if words else None for name in ("end_time", "start_time_offset"))
        if not self._began or not isinstance(end, (int, float)) or not isinstance(offset, (int, float)):
            return None
        if self._offset is None:  # it grows when the recogniser is connected again, and the times grow with it
            self._offset = offset
        return self._began + end - self._offset
