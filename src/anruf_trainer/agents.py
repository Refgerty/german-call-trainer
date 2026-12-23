"""The three parts of a call: the coach who picks up, the person on the other end, and the review."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
from collections.abc import AsyncIterable, AsyncIterator, Mapping
from typing import Any, Literal

import numpy as np
from livekit import rtc
from livekit.agents import Agent, AgentSession, ModelSettings, RunContext, function_tool, get_job_context, llm, stt
from livekit.agents.voice import ConversationItemAddedEvent, ErrorEvent, SpeechHandle, UserStateChangedEvent

from . import engines, prompts, sounds
from .heard import Word
from .judge import Judge
from .names import PART
from .review import Review, aloud, check
from .scenarios import SCENARIOS, Scenario
from .second_ear import overheard
from .speech import Lang
from .state import Call
from .tempo import Slower
from .voices import Voice, read_aloud

log = logging.getLogger(__name__)

CallName = Literal["doctor", "office", "flat"]
_PRACTICE_SECONDS = 360
_FRAME_SECONDS = 0.02
_LINE_READY_SECONDS = 3.0
_REVIEW_IS_LATE_SECONDS = 7.0
_FAREWELL = re.compile(r"\b(wiederhören|wiederschauen|wiedersehen|tschüss?)\b", re.IGNORECASE)


class Part(Agent):
    """What all three have in common: two voices, and an ear for how sure each word was."""

    name = "coach"
    base: Lang = "en"
    patience = engines.QUICK
    hears = engines.BOTH

    def __init__(self, call: Call, judge: Judge, instructions: str, voices: Mapping[Lang, Voice]) -> None:
        super().__init__(instructions=instructions, stt=engines.ears(self.patience, self.hears))
        self._call, self._judge, self._voices = call, judge, dict(voices)
        self._silences = 0
        self._broken = False
        self._tempo = 1.0
        self._tasks: set[asyncio.Task[None]] = set()

    async def on_enter(self) -> None:
        self.session.on("user_state_changed", self._on_user_state)
        self.session.on("error", self._on_error)
        for voice in self._voices.values():
            voice.prewarm()
        self._start(_fill_cache(self))
        self._start(get_job_context().room.local_participant.set_attributes({PART: self.name}))

    async def on_exit(self) -> None:
        self.session.off("user_state_changed", self._on_user_state)
        self.session.off("error", self._on_error)
        for task in self._tasks:
            task.cancel()

    async def stt_node(
        self, audio: AsyncIterable[rtc.AudioFrame], model_settings: ModelSettings
    ) -> AsyncIterator[stt.SpeechEvent]:
        async for event in Agent.default.stt_node(self, audio, model_settings):
            if event.type is stt.SpeechEventType.FINAL_TRANSCRIPT and event.alternatives:
                self._call.hear(Word(str(word), _sure(word)) for word in event.alternatives[0].words or ())
            yield event

    async def tts_node(
        self, text: AsyncIterable[str], model_settings: ModelSettings
    ) -> AsyncIterator[rtc.AudioFrame]:
        async for frame in read_aloud(text, self.base, self._voices, self._polished):
            yield frame

    def _polished(self, part: AsyncIterable[Any]) -> AsyncIterator[rtc.AudioFrame]:
        spoken = _without_quiet_start(part)
        return spoken if self._tempo == 1.0 else _slower(spoken, self._tempo)

    async def on_silence(self, times: int) -> None:
        """The caller has said nothing for a while, for the given time in a row."""

    def _on_user_state(self, event: UserStateChangedEvent) -> None:
        if event.new_state == "speaking":
            self._silences = 0
        elif event.new_state == "away":
            self._silences += 1
            self._start(self.on_silence(self._silences))

    def _on_error(self, event: ErrorEvent) -> None:
        """The model does not answer, even after retries. Without this the caller would hear nothing at all."""
        if isinstance(event.error, llm.LLMError) and not event.error.recoverable and not self._broken:
            self._broken = True
            log.error("the model does not answer: %s", type(event.error.error).__name__)
            self._start(self._goodbye(prompts.OUT_OF_ORDER))

    def _start(self, work: Any) -> None:
        task = asyncio.create_task(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _goodbye(self, words: str = prompts.GOODBYE) -> None:
        """Ends the line once the last words have been heard."""
        await self.session.say(words, allow_interruptions=False)
        self.session.shutdown()


class Coach(Part):
    """Picks up and finds out which call the caller wants to practise."""

    def __init__(self, call: Call, judge: Judge, line_ready: asyncio.Event) -> None:
        super().__init__(call, judge, prompts.coach(SCENARIOS.values()), _coach_voices())
        self._line_ready = line_ready

    async def on_enter(self) -> None:
        await super().on_enter()
        with contextlib.suppress(TimeoutError):  # nobody listens to the first words before that
            await asyncio.wait_for(self._line_ready.wait(), _LINE_READY_SECONDS)
        self.session.say(prompts.WHO_IS_THIS, allow_interruptions=False)
        self.session.say(prompts.WHICH_CALL)

    async def on_silence(self, times: int) -> None:
        if times > 2:
            await self._goodbye()
        else:
            await self.session.say(prompts.STILL_THERE)
            self.session.reset_away_timer()

    @function_tool
    async def start_practice(self, call: CallName) -> Agent:
        """Starts the practice call.

        Args:
            call: which call the caller wants to practise
        """
        return OtherSide(self._call, self._judge, SCENARIOS[call])

    @function_tool
    async def hang_up(self) -> None:
        """Ends the line. Only when the caller says goodbye or does not want to practise."""
        await self._goodbye()


class OtherSide(Part):
    """The person who picks up at the doctor's, the city office or the property manager's."""

    base: Lang = "de"
    patience = engines.PATIENT
    hears = engines.GERMAN_ONLY

    def __init__(self, call: Call, judge: Judge, scenario: Scenario) -> None:
        voices = {"de": engines.voice(scenario.voice), "en": engines.voice(engines.COACH_ENGLISH)}
        super().__init__(call, judge, prompts.role(scenario), voices)
        self._scenario, self.name = scenario, scenario.id
        self._over = False

    async def on_enter(self) -> None:
        await super().on_enter()
        self.session.on("conversation_item_added", self._on_words)
        first = self._call.begin(self._scenario.id)
        briefing = f"{self._scenario.briefing} {prompts.STUCK}" if first else prompts.ONCE_MORE
        say = self.session.say
        say(f"<en>{briefing}</en>", allow_interruptions=False, add_to_chat_ctx=False)
        say("", audio=_frames(sounds.ringing(engines.SAMPLE_RATE)), allow_interruptions=False, add_to_chat_ctx=False)
        say(self._scenario.opening, allow_interruptions=False)
        self._start(self._time_limit())

    async def on_exit(self) -> None:
        self.session.off("conversation_item_added", self._on_words)
        await super().on_exit()

    async def stt_node(
        self, audio: AsyncIterable[rtc.AudioFrame], model_settings: ModelSettings
    ) -> AsyncIterator[stt.SpeechEvent]:
        """Two recognisers listen here: the conversation goes by the first, the review needs both."""
        twice = overheard(audio, engines.second_ear(), self._call.hear_again)
        async for event in super().stt_node(twice, model_settings):
            yield event

    def _on_words(self, event: ConversationItemAddedEvent) -> None:
        """Who says goodbye hangs up. The model sometimes says it and forgets the tool."""
        words = event.item
        if self._broken or not isinstance(words, llm.ChatMessage) or words.role != "assistant":
            return
        if _FAREWELL.search(words.text_content or ""):
            self._hang_up()

    async def on_silence(self, times: int) -> None:
        if times > 3:
            self._hang_up()
        else:
            await self.session.generate_reply(instructions=prompts.SILENT)
            self.session.reset_away_timer()

    @function_tool
    async def speak_slower(self) -> str:
        """Makes you speak more slowly from now on. Use it when the caller asks for it."""
        self._tempo = engines.SLOWER
        return "Done. Now say your last sentence again, in simpler words."

    @function_tool
    async def end_practice(self, context: RunContext) -> None:
        """Ends the practice call. Only after the goodbye, or when the caller wants to stop."""
        self._start(self._hang_up_after(context.speech_handle))

    async def _hang_up_after(self, words: SpeechHandle) -> None:
        """The tool does not hand over by itself: a caller who goes on talking would cancel that."""
        await words.wait_for_playout()
        self._hang_up()

    def _hang_up(self) -> None:
        """On to the review, once: a goodbye and the tool often come together."""
        if self._over:
            return
        self._over = True
        review = asyncio.create_task(self._judge.review(self._scenario, self._call.evidence))
        self.session.update_agent(Debrief(self._call, self._judge, self._scenario, review))

    async def _time_limit(self) -> None:
        await asyncio.sleep(_PRACTICE_SECONDS)
        log.info("practice stopped after %d seconds", _PRACTICE_SECONDS)
        await self.session.interrupt()
        self._hang_up()


class Debrief(Part):
    """Reads the checked review and asks what is next."""

    name = "review"

    def __init__(self, call: Call, judge: Judge, scenario: Scenario, review: asyncio.Task[Review | None]) -> None:
        super().__init__(call, judge, prompts.after(scenario), _coach_voices())
        self._scenario, self._review = scenario, review

    async def on_enter(self) -> None:
        await super().on_enter()
        self.session.say(prompts.ONE_MOMENT, add_to_chat_ctx=False)
        done, _ = await asyncio.wait({self._review}, timeout=_REVIEW_IS_LATE_SECONDS)
        if not done:
            self.session.say(prompts.STILL_READING)
        review = await self._review
        if review is None:
            self.session.say(prompts.NO_REVIEW)
            return
        checked = check(review, self._call.evidence)
        log.info(
            "review: reached=%s good=%s fixes=%d dropped=%s",
            checked.reached, bool(checked.good), len(checked.fixes), [reason.name for _, reason in checked.dropped],
        )
        text = aloud(checked, self._scenario)
        await self.update_instructions(prompts.after(self._scenario, text))
        self.session.say(text)

    async def on_silence(self, times: int) -> None:
        if times > 1:
            await self._goodbye()
        else:
            await self.session.say(prompts.WHAT_NEXT)
            self.session.reset_away_timer()

    @function_tool
    async def start_practice(self, call: CallName) -> Agent:
        """Starts a practice call: the same one again or another one.

        Args:
            call: which call the caller wants to practise
        """
        return OtherSide(self._call, self._judge, SCENARIOS[call])

    @function_tool
    async def hang_up(self) -> None:
        """Ends the line. Only when the caller wants to stop or says goodbye."""
        await self._goodbye()


def _coach_voices() -> dict[Lang, Voice]:
    return {"en": engines.voice(engines.COACH_ENGLISH), "de": engines.voice(engines.COACH_GERMAN)}


def _sure(word: Any) -> float:
    confidence = getattr(word, "confidence", None)
    return float(confidence) if isinstance(confidence, (int, float)) else 1.0


async def _without_quiet_start(part: AsyncIterable[Any]) -> AsyncIterator[rtc.AudioFrame]:
    """The voices are silent for up to 0.8 seconds before they speak. On the phone that is a slow answer."""
    held: np.ndarray | None = np.zeros(0, np.int16)
    async for audio in part:
        frame: rtc.AudioFrame = audio.frame
        if held is None:
            yield frame
            continue
        held = np.concatenate([held, np.frombuffer(frame.data, dtype=np.int16)])
        start = sounds.speech_start(held, frame.sample_rate)
        if start is not None:
            speech, held = held[start:], None
            yield _frame(speech, frame.sample_rate)


async def _slower(spoken: AsyncIterable[rtc.AudioFrame], tempo: float) -> AsyncIterator[rtc.AudioFrame]:
    stretch: Slower | None = None
    rate = engines.SAMPLE_RATE
    async for frame in spoken:
        rate = frame.sample_rate
        stretch = stretch or Slower(rate, tempo)
        if len(ready := stretch.feed(np.frombuffer(frame.data, dtype=np.int16))):
            yield _frame(ready, rate)
    if stretch and len(ready := stretch.close()):
        yield _frame(ready, rate)


def _frame(samples: np.ndarray, rate: int) -> rtc.AudioFrame:
    return rtc.AudioFrame(samples.tobytes(), rate, 1, len(samples))


async def _frames(samples: np.ndarray) -> AsyncIterator[rtc.AudioFrame]:
    size = int(engines.SAMPLE_RATE * _FRAME_SECONDS)
    for start in range(0, len(samples) - size + 1, size):
        yield _frame(samples[start : start + size], engines.SAMPLE_RATE)


async def _fill_cache(part: Part) -> None:
    """Sends the instructions ahead while the first words are played, so the first answer is not a slow one."""
    session: AgentSession = part.session
    context = llm.ChatContext.empty()
    context.add_message(role="system", content=part.instructions)
    context.add_message(role="user", content="Hallo")
    try:
        async with session.llm.chat(chat_ctx=context, tools=list(part.tools)) as answer:
            async for _ in answer:
                break
    except Exception as error:  # a cold cache costs a second, a crash here would cost the call
        log.warning("cache not filled: %s", type(error).__name__)
