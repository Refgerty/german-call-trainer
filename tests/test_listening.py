import asyncio

import pytest

pytest.importorskip("livekit.agents")

from livekit import rtc
from livekit.agents.voice.io import TimedString

from anruf_trainer import listening

NOW = 1_000_000.0
FRAME = 0.02


@pytest.fixture
def ears(monkeypatch):
    """A recogniser that has been getting audio since NOW."""
    clock = [NOW + FRAME]
    monkeypatch.setattr(listening.time, "time", lambda: clock[0])
    ears = listening.Listening()

    async def listen():
        async def line():
            for _ in range(3):
                yield rtc.AudioFrame(bytes(960), 24000, 1, 480)
                clock[0] += FRAME

        return [frame async for frame in ears.through(line())]

    assert len(asyncio.run(listen())) == 3
    return ears


def word(text, end, offset):
    return TimedString(text, end_time=end, start_time_offset=offset)


def test_a_time_becomes_a_moment(ears):
    """The coach has talked for 40 seconds before this recogniser was started."""
    assert ears.end_of([word("Ich", 43.2, 40.0), word("komme.", 43.8, 40.0)]) == pytest.approx(NOW + 3.8)


def test_a_new_connection_in_between_changes_nothing(ears):
    ears.end_of([word("Hallo.", 41.0, 40.0)])
    assert ears.end_of([word("Hallo?", 55.0, 52.5)]) == pytest.approx(NOW + 15.0)


@pytest.mark.parametrize("words", [[], ["Hallo."], [TimedString("Hallo.", end_time=3.0)]])
def test_without_times_there_is_no_moment(ears, words):
    assert ears.end_of(words) is None


def test_before_the_first_audio_there_is_no_moment():
    assert listening.Listening().end_of([word("Hallo.", 3.0, 0.0)]) is None
