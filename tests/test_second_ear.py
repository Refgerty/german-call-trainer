import asyncio
from types import SimpleNamespace

import pytest

pytest.importorskip("livekit.agents")

from livekit.agents import stt

from anruf_trainer.second_ear import overheard

FINAL, OTHER = stt.SpeechEventType.FINAL_TRANSCRIPT, stt.SpeechEventType.START_OF_SPEECH


class Ear:
    """Writes down one line for every piece of audio, or breaks."""

    def __init__(self, breaks_at=None):
        self.pushed, self.closed, self.breaks_at = [], False, breaks_at
        self._events = asyncio.Queue()

    def stream(self):
        return self

    def push_frame(self, frame):
        if self.breaks_at is not None and len(self.pushed) >= self.breaks_at:
            raise RuntimeError("is closed")
        self.pushed.append(frame)
        self._events.put_nowait(frame)

    def __aiter__(self):
        return self

    async def __anext__(self):
        frame = await self._events.get()
        if self.breaks_at is not None and len(self.pushed) >= self.breaks_at:
            raise ConnectionError("gone")
        return stt.SpeechEvent(type=FINAL if frame % 2 else OTHER, alternatives=[SimpleNamespace(text=f"wort{frame}")])

    async def aclose(self):
        self.closed = True


async def _through(ear, count=6):
    async def audio():
        for number in range(count):
            await asyncio.sleep(0)
            yield number

    written, passed = [], []
    async for frame in overheard(audio(), ear, written.append):
        passed.append(frame)
        await asyncio.sleep(0)
    return passed, written


def test_the_audio_goes_on_and_the_second_one_writes_it_down():
    async def run():
        ear = Ear()
        return ear, *(await _through(ear))

    ear, passed, written = asyncio.run(run())
    assert passed == ear.pushed == [0, 1, 2, 3, 4, 5]
    assert written[0] == ""  # from the start the review knows that somebody listens a second time
    assert written[1:3] == ["wort1", "wort3"]
    assert ear.closed


def test_a_broken_second_ear_does_not_touch_the_call(caplog):
    async def run():
        ear = Ear(breaks_at=2)
        return ear, *(await _through(ear))

    ear, passed, _ = asyncio.run(run())
    assert passed == [0, 1, 2, 3, 4, 5]
    assert "ConnectionError" in caplog.text
    assert ear.closed
