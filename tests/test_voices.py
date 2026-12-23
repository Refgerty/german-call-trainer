import asyncio

import pytest

from anruf_trainer.voices import read_aloud


class FakeStream:
    def __init__(self, name, log):
        self._name, self._log = name, log
        self._text, self._done = "", asyncio.Event()
        self.closed = False

    def push_text(self, token):
        self._text += token

    def end_input(self):
        self._done.set()

    async def __aiter__(self):
        await self._done.wait()
        yield (self._name, self._text)

    async def aclose(self):
        self.closed = True


class FakeVoice:
    def __init__(self, name):
        self.name, self.streams = name, []

    def stream(self):
        self.streams.append(FakeStream(self.name, None))
        return self.streams[-1]


async def written(*pieces):
    for piece in pieces:
        await asyncio.sleep(0)
        yield piece


def listen(pieces, base="en"):
    voices = {"en": FakeVoice("english"), "de": FakeVoice("german")}

    async def collect():
        return [audio async for audio in read_aloud(pieces, base, voices)]

    return asyncio.run(asyncio.wait_for(collect(), 2)), voices


def test_every_part_is_read_by_the_voice_of_its_language_in_order():
    audio, _ = listen(written("Say <d", "e>Guten Tag.</de> Now you."))
    assert audio == [("english", "Say "), ("german", "Guten Tag."), ("english", " Now you.")]


def test_a_blank_between_two_german_words_does_not_change_the_voice():
    audio, _ = listen(written("With <de>gehen</de> <de>sein</de>"))
    assert audio == [("english", "With "), ("german", "gehen sein")]


def test_a_long_review_is_read_to_the_end():
    text = "".join(f"One {i} <de>Eins {i}</de> " for i in range(12))
    audio, _ = listen(written(text))
    assert len(audio) == 24


def test_nothing_to_say_is_silence():
    assert listen(written(" "))[0] == []


def test_all_streams_are_closed_when_the_caller_interrupts():
    voices = {"en": FakeVoice("english"), "de": FakeVoice("german")}

    async def interrupted():
        reading = read_aloud(written("Say <de>Guten Tag.</de> Now you."), "en", voices)
        await anext(reading)
        await reading.aclose()

    asyncio.run(asyncio.wait_for(interrupted(), 2))
    assert all(stream.closed for voice in voices.values() for stream in voice.streams)


def test_a_model_that_breaks_off_is_reported_and_not_swallowed():
    async def broken():
        yield "Guten "
        raise ConnectionError("model gone")

    with pytest.raises(ConnectionError):
        listen(broken())
