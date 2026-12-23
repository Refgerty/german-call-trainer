"""Reads a line aloud while it is still being written, every part in a voice of its own language."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterable, AsyncIterator, Callable, Mapping
from typing import Any, Protocol

from .speech import Lang, Run, Splitter

# One part is playing, two more are being prepared: no gap, and no dozen connections for a long review.
_PARTS_AT_ONCE = 3


class Stream(Protocol):
    def push_text(self, token: str) -> None: ...

    def end_input(self) -> None: ...

    def __aiter__(self) -> AsyncIterator[Any]: ...

    async def aclose(self) -> None: ...


class Voice(Protocol):
    def stream(self) -> Stream: ...


async def _as_it_is(part: AsyncIterable[Any]) -> AsyncIterator[Any]:
    async for audio in part:
        yield audio


async def read_aloud(
    pieces: AsyncIterable[str],
    base: Lang,
    voices: Mapping[Lang, Voice],
    polish: Callable[[AsyncIterable[Any]], AsyncIterator[Any]] = _as_it_is,
) -> AsyncIterator[Any]:
    """Yields the audio of all parts in the order in which they were written, each one run through `polish`."""
    parts: asyncio.Queue[Stream | None] = asyncio.Queue()
    free = asyncio.Semaphore(_PARTS_AT_ONCE)
    opened: list[Stream] = []

    async def feed() -> None:
        current: Stream | None = None
        lang: Lang | None = None
        try:
            async for run in _runs(pieces, base):
                if run.lang != lang and run.text.strip():
                    if current:
                        current.end_input()
                    await free.acquire()
                    current, lang = voices[run.lang].stream(), run.lang
                    opened.append(current)
                    parts.put_nowait(current)
                if current:
                    current.push_text(run.text)
        finally:
            if current:
                current.end_input()
            parts.put_nowait(None)

    feeding = asyncio.create_task(feed())
    try:
        while (part := await parts.get()) is not None:
            async for audio in polish(part):
                yield audio
            free.release()
        await feeding
    finally:
        feeding.cancel()
        await asyncio.gather(feeding, return_exceptions=True)
        await asyncio.gather(*(part.aclose() for part in opened), return_exceptions=True)


async def _runs(pieces: AsyncIterable[str], base: Lang) -> AsyncIterator[Run]:
    splitter = Splitter(base)
    async for piece in pieces:
        for run in splitter.feed(piece):
            yield run
    for run in splitter.close():
        yield run
