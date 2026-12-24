import asyncio
from types import SimpleNamespace

import pytest

pytest.importorskip("livekit.agents")

from livekit.agents import stt

from anruf_trainer.second_ear import heard_whole, overheard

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


class Once:
    """Listens to finished audio."""

    def __init__(self, text="j wie julius", error=None, seconds=0.0):
        self.text, self.error, self.seconds, self.heard = text, error, seconds, None

    async def recognize(self, frames):
        self.heard = frames
        await asyncio.sleep(self.seconds)
        if self.error:
            raise self.error
        return stt.SpeechEvent(type=FINAL, alternatives=[SimpleNamespace(text=self.text)] if self.text else [])


def test_listens_to_the_whole_answer_once_more():
    ear = Once()
    assert asyncio.run(heard_whole((1, 2, 3), ear, within=1.0)) == "j wie julius"
    assert ear.heard == [1, 2, 3]


@pytest.mark.parametrize("ear", [Once(error=ConnectionError("gone")), Once(seconds=1.0), Once(text="")])
def test_the_call_goes_on_if_that_fails_or_takes_too_long(ear):
    assert asyncio.run(heard_whole((1,), ear, within=0.05)) == ""


def test_does_not_listen_to_nothing():
    ear = Once()
    assert asyncio.run(heard_whole((), ear, within=1.0)) == ""
    assert ear.heard is None
