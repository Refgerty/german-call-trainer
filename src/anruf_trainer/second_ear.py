"""A second recogniser on the same line.

One recogniser mishears, two seldom mishear in the same way. This one has no part in the conversation: what it writes
down only decides which words the review may build on. If it fails, the call goes on without it.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterable, AsyncIterator, Callable

from livekit import rtc
from livekit.agents import stt

log = logging.getLogger(__name__)


async def overheard(
    audio: AsyncIterable[rtc.AudioFrame], ear: stt.STT, write_down: Callable[[str], None]
) -> AsyncIterator[rtc.AudioFrame]:
    """Passes the audio on as it is, while the second recogniser listens to it."""
    write_down("")
    stream = ear.stream()
    writing = asyncio.create_task(_written(stream, write_down))
    try:
        async for frame in audio:
            with contextlib.suppress(RuntimeError):  # the stream is closed after an error
                stream.push_frame(frame)
            yield frame
    finally:
        writing.cancel()
        await stream.aclose()


async def _written(stream: stt.RecognizeStream, write_down: Callable[[str], None]) -> None:
    try:
        async for event in stream:
            if event.type is stt.SpeechEventType.FINAL_TRANSCRIPT and event.alternatives:
                write_down(event.alternatives[0].text)
    except Exception as error:  # whatever happens to it, the caller must not notice
        log.warning("the second recogniser stopped: %s", type(error).__name__)
