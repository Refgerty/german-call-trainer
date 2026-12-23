"""A caller made of code: speaks prepared audio into the line and notes when the other side answers."""

from __future__ import annotations

import asyncio
import hashlib
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import aiohttp
import numpy as np
from livekit import rtc

from anruf_trainer.names import CALLER
from bench import tape as tapes

RATE = tapes.RATE
_FRAME = RATE // 50
_LOUD = 350.0
_KEPT = Path("/out/voices")  # test sentences are bought once
_FASTEST = 0.03  # seconds for one letter; anything shorter is not the whole sentence
_ATTEMPTS = 3
_FEW_AT_ONCE = asyncio.Semaphore(4)  # the same account serves a real phone line


def loudness(samples: np.ndarray) -> float:
    return float(np.sqrt(np.mean(samples.astype(np.float32) ** 2))) if len(samples) else 0.0


def trimmed(samples: np.ndarray) -> np.ndarray:
    """Without the silence around the speech: its end is really the end, and a soft first sound stays."""
    loud = [i for i in range(0, len(samples), _FRAME) if loudness(samples[i : i + _FRAME]) > _LOUD]
    return samples[max(0, loud[0] - 8 * _FRAME) : loud[-1] + _FRAME] if loud else samples


@dataclass
class Line:
    """One thing the other side said."""

    text: str
    started: float
    done: bool = False


@dataclass
class Phone:
    room: rtc.Room = field(default_factory=rtc.Room)
    lines: list[Line] = field(default_factory=list)
    heard_as: list[str] = field(default_factory=list)
    loud_at: list[float] = field(default_factory=list)
    state: str = "initializing"
    state_since: float = 0.0
    closed: asyncio.Event = field(default_factory=asyncio.Event)
    tape: tapes.Tape | None = None  # records the call if there is one

    async def dial(self, web: str, livekit: str) -> None:
        async with aiohttp.ClientSession() as http, http.post(f"{web}/call") as response:
            response.raise_for_status()
            ticket = (await response.json())["ticket"]
        await self.enter(livekit, ticket)

    async def enter(self, livekit: str, ticket: str) -> None:
        self.room.on("track_subscribed", lambda track, *_: self._spawn(self._listen(track)))
        self.room.on("participant_attributes_changed", self._on_attributes)
        self.room.on("disconnected", lambda *_: self.closed.set())
        self.room.register_text_stream_handler("lk.transcription", lambda reader, who: self._spawn(self._read(reader, who)))
        await self.room.connect(livekit, ticket)
        self._source = rtc.AudioSource(RATE, 1, queue_size_ms=60)
        track = rtc.LocalAudioTrack.create_audio_track("microphone", self._source)
        await self.room.local_participant.publish_track(
            track, rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE)
        )
        self._outbox: asyncio.Queue[tuple[np.ndarray, asyncio.Future]] = asyncio.Queue()
        self._speaking = self._spawn(self._speak())

    async def say(self, samples: np.ndarray) -> float:
        """Plays the samples in real time and returns the moment the last one was heard on the line."""
        finished = asyncio.get_running_loop().create_future()
        await self._outbox.put((samples, finished))
        return await finished

    async def answered(self, after: float, within: float) -> float | None:
        """When the other side started to make a sound after the given moment."""
        while time.monotonic() < after + within and not self.closed.is_set():
            later = [moment for moment in self.loud_at if moment > after]
            if later:
                return later[0]
            await asyncio.sleep(0.01)
        return None

    async def my_turn(self, quiet: float, within: float, after: str = "") -> bool:
        """Waits until the other side has finished, has said `after`, and has been quiet for a moment."""
        limit = time.monotonic() + within
        while time.monotonic() < limit and not self.closed.is_set():
            now = time.monotonic()
            last = self.loud_at[-1] if self.loud_at else now
            heard = self.lines and after in self.lines[-1].text
            if heard and self.state == "listening" and now - self.state_since > quiet and now - last > quiet:
                return True
            await asyncio.sleep(0.02)
        return False

    async def hang_up(self) -> None:
        self._speaking.cancel()
        await self.room.disconnect()

    def _spawn(self, work) -> asyncio.Task:
        task = asyncio.ensure_future(work)
        self.__dict__.setdefault("_tasks", set()).add(task)
        task.add_done_callback(self.__dict__["_tasks"].discard)
        return task

    async def _speak(self) -> None:
        silence = np.zeros(_FRAME, dtype=np.int16)
        while True:
            if self._outbox.empty():
                await self._frame(silence)
                continue
            samples, finished = self._outbox.get_nowait()
            for start in range(0, len(samples), _FRAME):
                await self._frame(np.pad(samples[start : start + _FRAME], (0, max(0, start + _FRAME - len(samples)))))
            finished.set_result(time.monotonic() + self._source.queued_duration)

    async def _frame(self, samples: np.ndarray) -> None:
        self._record(tapes.CALLER, time.monotonic() + self._source.queued_duration, samples.astype(np.int16))
        await self._source.capture_frame(rtc.AudioFrame(samples.astype(np.int16).tobytes(), RATE, 1, _FRAME))

    async def _listen(self, track: rtc.Track) -> None:
        if track.kind != rtc.TrackKind.KIND_AUDIO:
            return
        async for event in rtc.AudioStream(track, sample_rate=RATE, num_channels=1):
            samples, now = np.frombuffer(event.frame.data, dtype=np.int16), time.monotonic()
            self._record(tapes.AGENT, now, samples)
            if loudness(samples) > _LOUD:
                self.loud_at.append(now)

    def _record(self, side: str, moment: float, samples: np.ndarray) -> None:
        if self.tape:
            self.tape.add(side, moment, samples)

    async def _read(self, reader: rtc.TextStreamReader, who: str) -> None:
        if who == CALLER:
            text = await reader.read_all()
            if (reader.info.attributes or {}).get("lk.transcription_final") == "true":
                self.heard_as.append(text)
            return
        line = Line("", time.monotonic())
        self.lines.append(line)
        async for piece in reader:
            line.text += piece
        line.done = True

    def _on_attributes(self, changed: dict[str, str], _participant: rtc.Participant) -> None:
        if "lk.agent.state" in changed:
            self.state, self.state_since = changed["lk.agent.state"], time.monotonic()


async def spoken(http: aiohttp.ClientSession, key: str, voice: str, text: str, pause: float = 1.2) -> np.ndarray:
    """The text as audio. ' ... ' in the text is a real pause, the way a learner looks for a word."""
    kept = _KEPT / f"{hashlib.sha256(f'{voice}|{pause}|{text}'.encode()).hexdigest()[:20]}.npy"
    if kept.exists() and _whole(samples := np.load(kept), text):
        return samples
    for _ in range(_ATTEMPTS):
        async with _FEW_AT_ONCE:
            samples = await _synthesised(http, key, voice, text, pause)
        if _whole(samples, text):
            if _KEPT.parent.exists():
                _KEPT.mkdir(exist_ok=True)
                np.save(kept, samples)
            return samples
    raise RuntimeError(f"the speech service did not say {text!r}")


def _whole(samples: np.ndarray, text: str) -> bool:
    """Once in a few hundred sentences the service sends a fraction of a second and nothing else."""
    return len(samples) / RATE >= _FASTEST * len(text)


async def _synthesised(http: aiohttp.ClientSession, key: str, voice: str, text: str, pause: float) -> np.ndarray:
    parts = []
    for part in re.split(r"\s*\.\.\.\s*", text):
        if not part:
            continue
        async with http.post(
            "https://api.eu.deepgram.com/v1/speak",
            params={"model": voice, "encoding": "linear16", "sample_rate": RATE, "container": "none", "mip_opt_out": "true"},
            headers={"Authorization": f"Token {key}"},
            json={"text": part},
        ) as response:
            response.raise_for_status()
            parts += [trimmed(np.frombuffer(await response.read(), dtype=np.int16)), np.zeros(int(RATE * pause), np.int16)]
    return np.concatenate(parts[:-1])
