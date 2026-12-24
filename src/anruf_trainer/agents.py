"""The three parts of a call: the coach who picks up, the person on the other end, and the review."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import time
from collections import deque
from collections.abc import AsyncIterable, AsyncIterator, Mapping, Sequence
from dataclasses import replace
from typing import Any, Literal

import numpy as np
from livekit import rtc
from livekit.agents import (
    NOT_GIVEN,
    Agent,
    AgentSession,
    ModelSettings,
    RunContext,
    function_tool,
    get_job_context,
    llm,
    stt,
)
from livekit.agents.voice import (
    AgentStateChangedEvent,
    ConversationItemAddedEvent,
    ErrorEvent,
    SpeechHandle,
    UserStateChangedEvent,
)

from . import dictated, doubt, engines, interview, prompts, sounds
from .heard import Word
from .interview import Interview
from .interview_review import NOT_WEIGHED, German, Told, aloud_german, aloud_told, check_german, check_told, what_next
from .judge import Judge
from .listening import Listening
from .names import PART
from .phone import NoCall
from .review import Review, aloud, check
from .scenarios import SCENARIOS, Scenario
from .second_ear import heard_whole, overheard
from .speech import Lang
from .state import Call
from .tempo import Slower
from .voices import Voice, read_aloud

log = logging.getLogger(__name__)

CallName = Literal["doctor", "office", "flat", "interview", "english_interview"]
SILENT_AFTER_SECONDS = 9.0
_PRACTICE_SECONDS = 360
_INTERVIEW_SECONDS = 780
_FRAME_SECONDS = 0.02
_LINE_READY_SECONDS = 3.0
_SECOND_EAR_IS_LATE_SECONDS = 0.6  # it was up to 0.4 s behind the first one (bench/ask_back.py)
_LISTENS_AGAIN_SECONDS = 1.5  # at most, for a whole answer in one piece
_KEPT_FRAMES = 3000  # of the last answer, half a minute or more
_REVIEW_IS_LATE_SECONDS = (7.0, 12.0)  # after each of these the coach says that it is still reading
# What a caller says who wants the tool. An interviewer gets a tool only then: after a short first answer the model
# used one that nobody had asked for in 1 of 8 interviews, and "end_practice" ends the call (bench/tools.py).
_ASKS_FOR = {
    "speak_slower": re.compile(r"langsam|schnell|slow|fast\b", re.IGNORECASE),
    "end_practice": re.compile(
        r"tschüss|cheese|wiederhör|wiederseh|stopp?\b|aufhör|aufleg|beend|schluss|reicht|nein|keine"
        r"|bye|enough|finish|hang up|have to go|\bno\b|that's all",
        re.IGNORECASE,
    ),
}
_A_REQUEST_IS_SHORT = 20  # words
_FAREWELL: dict[Lang, re.Pattern[str]] = {
    "de": re.compile(r"\b(wiederhören|wiederschauen|wiedersehen|tschüss?)\b", re.IGNORECASE),
    "en": re.compile(r"\b(good)?bye\b[^?]*$", re.IGNORECASE),
}


class Part(Agent):
    """What all three have in common: two voices, and an ear for how sure each word was."""

    name = "coach"
    base: Lang = "en"
    patience = engines.QUICK
    hears = engines.BOTH
    terms: tuple[str, ...] = engines.KEYTERMS
    turns: Any = NOT_GIVEN  # how turns are taken, where it differs from the rest of the line

    def __init__(self, call: Call, judge: Judge, instructions: str, voices: Mapping[Lang, Voice]) -> None:
        ears = engines.ears(self.patience, self.hears, self.terms)
        super().__init__(instructions=instructions, stt=ears, turn_handling=self.turns)
        self._call, self._judge, self._voices = call, judge, dict(voices)
        self._silences = 0
        self._last_words = 0.0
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
        listening, last_word = Listening(), None
        async for event in Agent.default.stt_node(self, listening.through(audio), model_settings):
            if event.alternatives and event.alternatives[0].text:
                self._last_words = time.monotonic()
            if event.type is stt.SpeechEventType.FINAL_TRANSCRIPT and event.alternatives:
                words = event.alternatives[0].words or ()
                last_word = listening.end_of(words)
                self._call.hear(map(_heard, words))
            elif event.type is stt.SpeechEventType.END_OF_SPEECH:
                event = replace(event, speech_end_time=last_word)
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
            if time.monotonic() - self._last_words < SILENT_AFTER_SECONDS - 1:
                self.session.reset_away_timer()  # after a pause in a long answer LiveKit missed that it goes on
                return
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

    def __init__(self, call: Call, judge: Judge, line_ready: asyncio.Event, no_call: NoCall | None = None) -> None:
        calls = [*SCENARIOS.values(), interview.chosen(), interview.chosen_in_english()]
        super().__init__(call, judge, prompts.coach(calls), _coach_voices())
        self._line_ready, self._no_call = line_ready, no_call

    async def on_enter(self) -> None:
        await super().on_enter()
        with contextlib.suppress(TimeoutError):  # nobody listens to the first words before that
            await asyncio.wait_for(self._line_ready.wait(), _LINE_READY_SECONDS)
        if self._no_call:
            await self._goodbye(prompts.NO_CALL[self._no_call])
            return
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
        return practice(self._call, self._judge, call)

    @function_tool
    async def hang_up(self) -> None:
        """Ends the line. Only when the caller says goodbye or does not want to practise."""
        await self._goodbye()


class OtherSide(Part):
    """The person who picks up at the doctor's, the city office or the property manager's."""

    base: Lang = "de"
    patience = engines.PATIENT
    hears = engines.GERMAN_ONLY
    most_seconds = _PRACTICE_SECONDS

    def __init__(self, call: Call, judge: Judge, scenario: Scenario | Interview) -> None:
        voices = {**_coach_voices(), self.base: engines.voice(scenario.voice)}
        super().__init__(call, judge, self._role(call, scenario), voices)
        self._scenario, self.name = scenario, scenario.id
        self._over = False
        self._asked: str | None = None
        self._answer = ""
        self._about: str | None = None  # what the caller is telling now, if it is something to write down
        self._second_ear = ""
        self._more_from_it = asyncio.Event()
        self._last_answer: deque[rtc.AudioFrame] = deque(maxlen=_KEPT_FRAMES)
        self._asked_back = False

    def _role(self, _call: Call, scenario: Any) -> str:
        return prompts.role(scenario)

    def _opening(self) -> str:
        return self._scenario.opening

    async def on_enter(self) -> None:
        await super().on_enter()
        self.session.on("conversation_item_added", self._on_words)
        self.session.on("agent_state_changed", self._on_own_state)
        first = self._call.begin(self._scenario.id)
        briefing = f"{self._scenario.briefing} {prompts.STUCK}" if first else prompts.ONCE_MORE
        say = self.session.say
        by_the_coach = self._by_the_coach(briefing)
        say(f"<en>{briefing}</en>", audio=by_the_coach, allow_interruptions=False, add_to_chat_ctx=False)
        say("", audio=_frames(sounds.ringing(engines.SAMPLE_RATE)), allow_interruptions=False, add_to_chat_ctx=False)
        say(self._opening(), allow_interruptions=False)
        self._start(self._time_limit())

    def _by_the_coach(self, words: str) -> Any:
        """The way into the call is told by the coach, also where the other side speaks English too."""
        if self.base == "de":
            return NOT_GIVEN  # English has the coach's voice here anyway, and it is warm already
        return read_aloud(_at_once(words), "en", _coach_voices(), _without_quiet_start)

    async def on_exit(self) -> None:
        self.session.off("conversation_item_added", self._on_words)
        self.session.off("agent_state_changed", self._on_own_state)
        if self.turns is NOT_GIVEN:
            self._wait(0.0)
        await super().on_exit()

    async def stt_node(
        self, audio: AsyncIterable[rtc.AudioFrame], model_settings: ModelSettings
    ) -> AsyncIterator[stt.SpeechEvent]:
        """Two recognisers listen here: the conversation goes by the first, the review needs both."""
        twice = overheard(self._kept(audio), engines.second_ear(self.base), self._hear_again)
        async for event in super().stt_node(twice, model_settings):
            if event.type is stt.SpeechEventType.FINAL_TRANSCRIPT and event.alternatives:
                self._answer += f" {event.alternatives[0].text}"
            elif event.type is stt.SpeechEventType.END_OF_SPEECH and self.turns is NOT_GIVEN:
                self._wait(dictated.FOR_THE_NEXT_GROUP if dictated.unfinished(self._asked, self._answer) else 0.0)
            yield event

    async def _kept(self, audio: AsyncIterable[rtc.AudioFrame]) -> AsyncIterator[rtc.AudioFrame]:
        async for frame in audio:
            self._last_answer.append(frame)
            yield frame

    def _hear_again(self, text: str) -> None:
        self._second_ear += f" {text}"
        self._more_from_it.set()
        self._call.hear_again(text)

    def _on_own_state(self, event: AgentStateChangedEvent) -> None:
        if event.new_state == "speaking":
            self._second_ear = ""  # whatever comes from now on belongs to the next answer
            self._last_answer.clear()

    async def on_user_turn_completed(self, turn_ctx: llm.ChatContext, new_message: llm.ChatMessage) -> None:
        """Where the two recognisers disagree about a name or a number, the other side asks back. Once, not in circles."""
        heard, second_time = new_message.text_content or "", self._asked_back
        self._asked_back = not second_time and await self._doubtful(heard)
        if self._asked_back:
            log.info("asked back about the %s", self._about)
            how = prompts.ASK_TO_SPELL if self._about == doubt.NAME else prompts.ASK_BACK
            turn_ctx.add_message(role="system", content=how)
        elif second_time and (clearer := await self._said_again(heard)):
            turn_ctx.add_message(role="user", content=clearer)  # they are still the caller's words

    async def _doubtful(self, heard: str) -> bool:
        """The second recogniser is a moment later. It gets that moment, but only until the two agree."""
        until = time.monotonic() + _SECOND_EAR_IS_LATE_SECONDS
        while self._about and (not self._second_ear.strip() or doubt.doubtful(self._about, heard, self._second_ear)):
            self._more_from_it = asyncio.Event()
            try:
                await asyncio.wait_for(self._more_from_it.wait(), until - time.monotonic())
            except TimeoutError:
                return doubt.doubtful(self._about, heard, self._second_ear)
        return False

    async def _said_again(self, heard: str) -> str:
        whole = ""
        if self._about == doubt.NAME and self._last_answer:
            whole = await heard_whole(self._last_answer, engines.second_ear(self.base), _LISTENS_AGAIN_SECONDS)
        return doubt.second_time(self._about, heard, whole or self._second_ear)

    def _wait(self, seconds: float) -> None:
        """So long after the last word the other side may answer."""
        self.session.update_options(endpointing_opts={"min_delay": seconds, "max_delay": max(seconds, 1.0)})

    def _on_words(self, event: ConversationItemAddedEvent) -> None:
        """Who says goodbye hangs up. The model sometimes says it and forgets the tool."""
        words = event.item
        if not isinstance(words, llm.ChatMessage):
            return
        if words.role == "user":
            self._answer = ""
        elif words.role == "assistant":
            said = words.text_content or ""
            self._asked = dictated.asked_for(said)
            self._about = doubt.asked_about(said) if self.turns is NOT_GIVEN else None
            if not self._broken and _FAREWELL[self.base].search(said):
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
        self.session.update_agent(self._debrief())

    def _debrief(self) -> Debrief:
        review = asyncio.create_task(self._judge.review(self._scenario, self._call.evidence))
        return Debrief(self._call, self._judge, self._scenario, review)

    async def _time_limit(self) -> None:
        await asyncio.sleep(self.most_seconds)
        log.info("practice stopped after %d seconds", self.most_seconds)
        await self.session.interrupt()
        self._hang_up()


class Interviewer(OtherSide):
    """Holds a job interview. People think while they answer here, so this part waits longer than the others."""

    patience = engines.PATIENT
    turns = engines.LET_THEM_THINK
    most_seconds = _INTERVIEW_SECONDS

    def __init__(self, call: Call, judge: Judge, held: Interview) -> None:
        self.base, self.hears = held.language, (held.language,)
        self.terms = held.keyterms or (engines.KEYTERMS if held.language == "de" else ())
        self._once_more = call.weak_questions.get(held.id)
        super().__init__(call, judge, held)

    def _role(self, call: Call, held: Interview) -> str:
        topics = interview.draw(held, call.topics)
        call.topics |= frozenset(topics)
        return interview.role(held, topics, again=self._once_more)

    def _opening(self) -> str:
        return f"{self._scenario.again} {self._once_more}" if self._once_more else self._scenario.opening

    def llm_node(self, chat_ctx: llm.ChatContext, tools: list[llm.Tool], model_settings: ModelSettings) -> Any:
        return Agent.default.llm_node(self, chat_ctx, self.offered(chat_ctx, tools), model_settings)

    @staticmethod
    def offered(chat_ctx: llm.ChatContext, tools: Sequence[llm.Tool]) -> list[llm.Tool]:
        """The tools that the caller's last words can mean."""
        if any(isinstance(item, llm.FunctionCall) for item in chat_ctx.items):
            return list(tools)  # a talk with a tool in it is not accepted without its tools
        said = next((item.text_content or "" for item in reversed(chat_ctx.messages()) if item.role == "user"), "")
        if len(said.split()) > _A_REQUEST_IS_SHORT:
            return []
        return [tool for tool in tools if tool.id not in _ASKS_FOR or _ASKS_FOR[tool.id].search(said)]

    async def on_silence(self, times: int) -> None:
        if times == 1:
            await self.session.say(self._scenario.take_your_time)
            self.session.reset_away_timer()
        else:
            await super().on_silence(times)

    def _debrief(self) -> Debrief:
        told = asyncio.create_task(self._judge.weigh(self._scenario, self._call.evidence))
        german = None
        if self.base == "de":
            german = asyncio.create_task(self._judge.correct(self._scenario, self._call.evidence))
        return InterviewDebrief(self._call, self._judge, self._scenario, told, german)


class Debrief(Part):
    """Reads the checked review and asks what is next."""

    name = "review"

    def __init__(self, call: Call, judge: Judge, scenario: Scenario | Interview, review: asyncio.Task[Any]) -> None:
        super().__init__(call, judge, prompts.after(scenario), _coach_voices())
        self._scenario, self._review = scenario, review
        self._told = ""
        self._finished = False

    async def on_enter(self) -> None:
        await super().on_enter()
        self.session.say(prompts.ONE_MOMENT, add_to_chat_ctx=False)
        self._start(self._read_out())

    async def _read_out(self) -> None:
        try:
            await self._tell_all()
        finally:
            self._finished = True

    async def _tell_all(self) -> None:
        review = await self._patiently(self._review)
        await self._tell(self._spoken(review) if review else prompts.NO_REVIEW)

    async def _patiently(self, review: asyncio.Task[Any]) -> Any:
        """Waits for a review, and says now and then that it is still coming."""
        for seconds, words in zip(_REVIEW_IS_LATE_SECONDS, prompts.STILL_READING, strict=True):
            done, _ = await asyncio.wait({review}, timeout=seconds)
            if done:
                break
            self.session.say(words)
        return await review

    async def _tell(self, text: str) -> SpeechHandle:
        """Reads it to the caller, and remembers it for their questions."""
        await self._remember(text)
        return self.session.say(text)

    async def _remember(self, text: str) -> None:
        self._told = f"{self._told} {text}".strip()
        await self.update_instructions(prompts.after(self._scenario, self._told))

    def _spoken(self, review: Review) -> str:
        checked = check(review, self._call.evidence)
        log.info(
            "review: reached=%s good=%s fixes=%d dropped=%s",
            checked.reached, bool(checked.good), len(checked.fixes), [reason.name for _, reason in checked.dropped],
        )
        return aloud(checked, self._scenario)

    async def on_silence(self, times: int) -> None:
        if not self._finished:  # it is the caller who waits
            self._silences = 0
            self.session.reset_away_timer()
        elif times > 1:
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
        return practice(self._call, self._judge, call)

    @function_tool
    async def hang_up(self) -> None:
        """Ends the line. Only when the caller wants to stop or says goodbye."""
        await self._goodbye()


class InterviewDebrief(Debrief):
    """After an interview the answers come first, and the German follows: checking it takes longer than reading out
    the first half. After one in English there is no second half. The weakest answer is remembered: the next round
    starts with that question."""

    def __init__(
        self,
        call: Call,
        judge: Judge,
        held: Interview,
        told: asyncio.Task[Told | None],
        german: asyncio.Task[German | None] | None,
    ) -> None:
        super().__init__(call, judge, held, told)
        self._german = german

    async def _tell_all(self) -> None:
        self._call.remember_weak(self._scenario.id, "")
        told = await self._patiently(self._review)
        if told is None and (self._german is None or await self._german is None):
            await self._tell(prompts.NO_REVIEW)
            return
        first = await self._tell(self._spoken(told) if told else NOT_WEIGHED)
        if self._german is None:
            await self._tell(what_next(self._weak_question))
            return
        await first.wait_for_playout()
        text = self._corrections(await self._patiently(self._german))
        if first.interrupted:  # the caller has asked something: the rest comes when they want to hear it
            await self._remember(text)
        else:
            await self._tell(text)

    def _spoken(self, review: Told) -> str:
        checked = check_told(review, self._call.evidence)
        self._call.remember_weak(self._scenario.id, checked.asked)
        log.info(
            "interview: %d questions, longest answer %.0f s, strong=%s lack=%s dropped=%s",
            checked.questions, checked.longest, bool(checked.strong), checked.gap and checked.gap.lack,
            [reason.name for _, reason in checked.dropped],
        )
        return aloud_told(checked, self._scenario.language)

    def _corrections(self, review: German | None) -> str:
        checked = check_german(review, self._call.evidence) if review else None
        if checked:
            log.info("german: fixes=%d dropped=%s", len(checked.fixes), [reason.name for _, reason in checked.dropped])
        return aloud_german(checked, self._weak_question)

    @property
    def _weak_question(self) -> str | None:
        return self._call.weak_questions.get(self._scenario.id)


async def end_after(session: AgentSession, seconds: float) -> None:
    """Every part has its own limit, but a caller could go from one to the next all day."""
    await asyncio.sleep(seconds)
    log.info("call ended after %d seconds", seconds)
    try:
        await session.interrupt(force=True)
        await session.say(prompts.TIME_IS_UP, allow_interruptions=False)
    finally:
        session.shutdown()


def practice(call: Call, judge: Judge, name: CallName) -> OtherSide:
    """The person who picks up."""
    if name == "interview":
        return Interviewer(call, judge, interview.chosen())
    if name == "english_interview":
        return Interviewer(call, judge, interview.chosen_in_english())
    return OtherSide(call, judge, SCENARIOS[name])


def _coach_voices() -> dict[Lang, Voice]:
    return {"en": engines.voice(engines.COACH_ENGLISH), "de": engines.voice(engines.COACH_GERMAN)}


async def _at_once(text: str) -> AsyncIterator[str]:
    yield text


def _heard(word: Any) -> Word:
    """A word as the recognition gives it: certain and without a time unless it says so."""
    sure, start, end = (getattr(word, name, None) for name in ("confidence", "start_time", "end_time"))
    return Word(
        str(word),
        float(sure) if isinstance(sure, (int, float)) else 1.0,
        float(start) if isinstance(start, (int, float)) else 0.0,
        float(end) if isinstance(end, (int, float)) else 0.0,
    )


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
