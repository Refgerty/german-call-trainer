"""The three parts of a call without sound: which tool leads where, and what is said on the way."""

import asyncio
import json
from types import SimpleNamespace

import pytest

pytest.importorskip("livekit.agents")

import numpy as np
from livekit import rtc
from livekit.agents import DEFAULT_API_CONNECT_OPTIONS, AgentSession, APIStatusError, llm

from anruf_trainer import agents, prompts
from anruf_trainer.review import Fix, Review
from anruf_trainer.scenarios import DOCTOR, OFFICE
from anruf_trainer.state import Call


class Script(llm.LLM):
    """Answers in a fixed order. A dict is a tool call, a string is a sentence, a tuple is both in one turn."""

    def __init__(self, *answers, still_talking=None):
        super().__init__()
        self.answers = list(answers)
        self.asked = []
        self.still_talking = still_talking  # an event that keeps the last turn from ending

    def chat(self, *, chat_ctx, tools=None, conn_options=DEFAULT_API_CONNECT_OPTIONS, **_options):
        return Stream(self, chat_ctx=chat_ctx, tools=tools or [], conn_options=conn_options)


class Stream(llm.LLMStream):
    async def _run(self):
        self._llm.asked.append(self._chat_ctx)
        answer = self._llm.answers.pop(0) if self._llm.answers else "Ja."
        if isinstance(answer, Exception):
            raise answer
        for part in answer if isinstance(answer, tuple) else (answer,):
            self._event_ch.send_nowait(llm.ChatChunk(id="1", delta=_delta(part)))
        if self._llm.still_talking and not self._llm.answers:
            await self._llm.still_talking.wait()


def _delta(part):
    if isinstance(part, str):
        return llm.ChoiceDelta(role="assistant", content=part)
    ((name, arguments),) = part.items()
    call = llm.FunctionToolCall(name=name, arguments=json.dumps(arguments), call_id=f"call_{name}")
    return llm.ChoiceDelta(role="assistant", tool_calls=[call])


class Judge:
    def __init__(self, review=None, seconds=0.0):
        self.answer = review
        self.seconds = seconds
        self.asked = []

    async def review(self, scenario, turns):
        self.asked.append((scenario.id, turns))
        await asyncio.sleep(self.seconds)
        return self.answer


class Quiet:
    """A voice that is never asked to speak in these tests."""

    def prewarm(self):
        pass


heard_in = []  # the languages each part listens for


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    parts = []
    heard_in.clear()

    async def set_attributes(attributes):
        parts.append(attributes["trainer.part"])

    room = SimpleNamespace(local_participant=SimpleNamespace(set_attributes=set_attributes))
    monkeypatch.setattr(agents, "get_job_context", lambda: SimpleNamespace(room=room))
    monkeypatch.setattr(agents.engines, "ears", lambda _patience, languages: heard_in.append(languages))
    monkeypatch.setattr(agents.engines, "voice", lambda _name: Quiet())

    async def nothing(_part):
        pass

    monkeypatch.setattr(agents, "_fill_cache", nothing)
    return parts


def line_open():
    ready = asyncio.Event()
    ready.set()
    return ready


async def talk(model, judge, *sentences, call=None):
    """Says the sentences one after the other and returns the session and everything that was said."""
    call = call or Call()
    said = []
    session = AgentSession(llm=model)

    @session.on("conversation_item_added")
    def _remember(event):
        if isinstance(event.item, llm.ChatMessage) and event.item.text_content:
            said.append((event.item.role, event.item.text_content))
            (call.caller_said if event.item.role == "user" else call.other_said)(event.item.text_content)

    closed = asyncio.Event()
    session.on("close", lambda _event: closed.set())
    await session.start(agents.Coach(call, judge, line_open()))
    await asyncio.sleep(0.1)
    for sentence in sentences:
        await session.run(user_input=sentence)
        await asyncio.sleep(0.05)
    part = None if closed.is_set() else session.current_agent
    await session.aclose()
    return SimpleNamespace(part=part, said=[text for _, text in said], closed=closed.is_set(), call=call)


def after(*sentences, model, judge=None, call=None):
    return asyncio.run(talk(model, judge or Judge(), *sentences, call=call))


def test_the_first_words_say_that_it_is_an_ai():
    result = after(model=Script())
    assert isinstance(result.part, agents.Coach)
    assert "I'm an AI" in result.said[0] and "not recorded" in result.said[0]


def test_the_choice_of_a_call_leads_to_the_other_side():
    result = after("The city office, please.", model=Script({"start_practice": {"call": "office"}}))
    assert isinstance(result.part, agents.OtherSide)
    assert result.said[-1] == OFFICE.opening


def test_the_page_learns_who_is_talking(no_network):
    after("The doctor.", model=Script({"start_practice": {"call": "doctor"}}))
    assert no_network == ["coach", "doctor"]


def test_the_review_reads_only_what_was_really_said():
    review = Review(
        reached=True,
        good=None,
        fixes=[
            Fix(turn=2, said="ein Termin", better="einen Termin", why="Brauchen takes the accusative"),
            Fix(turn=2, said="der Arzt", better="den Arzt", why="Never said on this call"),
        ],
    )
    judge = Judge(review)
    model = Script({"start_practice": {"call": "doctor"}}, "Worum geht es denn?", {"end_practice": {}})
    result = after("The doctor.", "Ich brauche ein Termin.", "Auf Wiederhören.", model=model, judge=judge)
    assert isinstance(result.part, agents.Debrief)
    assert "<de>Einen Termin.</de>" in result.said[-1]
    assert "Arzt" not in result.said[-1]
    scenario, turns = judge.asked[0]
    assert scenario == "doctor"
    assert [turn.text for turn in turns][:2] == [DOCTOR.opening, "Ich brauche ein Termin."]


@pytest.mark.parametrize("goodbye", ["Auf Wiederhören, alles Gute.", "Gut, bis Donnerstag. Tschüss!"])
def test_who_says_goodbye_hangs_up_even_if_the_model_forgets_the_tool(goodbye):
    judge = Judge(None)
    result = after("The doctor.", "Auf Wiederhören.", model=Script({"start_practice": {"call": "doctor"}}, goodbye), judge=judge)
    assert isinstance(result.part, agents.Debrief)
    assert len(judge.asked) == 1


def test_a_goodbye_with_the_tool_leads_to_one_review():
    judge = Judge(None)
    model = Script({"start_practice": {"call": "doctor"}}, ("Auf Wiederhören.", {"end_practice": {}}))
    result = after("The doctor.", "Auf Wiederhören.", model=model, judge=judge)
    assert isinstance(result.part, agents.Debrief)
    assert len(judge.asked) == 1
    assert result.said.count(prompts.NO_REVIEW) == 1


async def _goes_on_talking(part_of, answer):
    """The caller says something more while the tool is already at work: 'I have to go. | Goodbye.'"""
    model = Script(answer, still_talking=asyncio.Event())
    session = AgentSession(llm=model)
    closed = asyncio.Event()
    session.on("close", lambda _event: closed.set())
    await session.start(part_of(Call()))
    await asyncio.sleep(0.1)
    session.generate_reply(user_input="Ich muss jetzt auflegen.")
    await asyncio.sleep(0.2)
    await session.interrupt(force=True)
    await asyncio.sleep(0.3)
    part = None if closed.is_set() else session.current_agent
    await session.aclose()
    return part, closed.is_set()


def test_the_way_into_the_review_survives_a_caller_who_goes_on_talking():
    part, _ = asyncio.run(
        _goes_on_talking(
            lambda call: agents.OtherSide(call, Judge(), DOCTOR), ("Auf Wieder", {"end_practice": {}})
        )
    )
    assert isinstance(part, agents.Debrief)


def test_the_way_out_survives_a_caller_who_goes_on_talking():
    _, closed = asyncio.run(
        _goes_on_talking(lambda call: agents.Coach(call, Judge(), line_open()), ("Bye.", {"hang_up": {}}))
    )
    assert closed


def test_a_service_that_fails_ends_the_line_with_an_excuse():
    model = Script({"start_practice": {"call": "doctor"}}, APIStatusError("Insufficient Balance", status_code=402))
    result = after("The doctor.", "Guten Tag.", model=model)
    assert result.closed
    assert result.said[-1] == prompts.OUT_OF_ORDER


def test_without_a_review_the_line_says_so_and_goes_on():
    model = Script({"start_practice": {"call": "flat"}}, {"end_practice": {}})
    result = after("A flat.", "Tschüss.", model=model, judge=Judge(None))
    assert result.said[-1] == prompts.NO_REVIEW


def test_a_slow_review_is_announced_and_then_read(monkeypatch):
    monkeypatch.setattr(agents, "_REVIEW_IS_LATE_SECONDS", 0.01)
    judge = Judge(Review(reached=True, good=None, fixes=[]), seconds=0.03)
    model = Script({"start_practice": {"call": "flat"}}, {"end_practice": {}})
    result = after("A flat.", "Tschüss.", "Hm.", model=model, judge=judge)
    late = result.said.index(prompts.STILL_READING)
    assert result.said[late + 1].startswith("Well done")


def test_the_same_call_again_starts_without_the_long_briefing():
    call = Call()
    assert call.begin("doctor") is True
    again = {"start_practice": {"call": "doctor"}}
    model = Script(again, {"end_practice": {}}, again)
    result = after("The doctor.", "Tschüss.", "Again, please.", model=model, call=call)
    assert isinstance(result.part, agents.OtherSide)
    assert result.said.count(DOCTOR.opening) == 2


def test_who_asks_for_it_is_spoken_to_more_slowly():
    model = Script({"start_practice": {"call": "doctor"}}, {"speak_slower": {}}, "Worum geht es?")
    result = after("The doctor.", "Können Sie bitte langsamer sprechen?", model=model)
    assert result.part._tempo == agents.engines.SLOWER
    assert result.said[-1] == "Worum geht es?"


def test_stop_ends_the_line_after_the_goodbye():
    result = after("No, thank you, bye.", model=Script({"hang_up": {}}))
    assert result.closed
    assert result.said[-1] == prompts.GOODBYE


async def _silences(part_of, times):
    call, model = Call(), Script("<en>You could say:</en> Guten Tag. <en>Now you.</en>")
    session = AgentSession(llm=model)
    closed = asyncio.Event()
    session.on("close", lambda _event: closed.set())
    await session.start(part_of(call))
    part = session.current_agent
    await part.on_silence(times)
    await asyncio.sleep(0.05)
    now = None if closed.is_set() else type(session.current_agent)
    await session.aclose()
    return now, model


@pytest.mark.parametrize(
    ("times", "expected"), [(1, agents.OtherSide), (3, agents.OtherSide), (4, agents.Debrief)]
)
def test_silence_brings_a_hint_and_later_the_review(times, expected):
    now, model = asyncio.run(_silences(lambda call: agents.OtherSide(call, Judge(), DOCTOR), times))
    assert now is expected
    assert len(model.asked) == (0 if times > 3 else 1)


@pytest.mark.parametrize(("times", "still_there"), [(1, True), (2, True), (3, False)])
def test_a_silent_caller_is_asked_twice_and_then_let_go(times, still_there):
    now, _ = asyncio.run(_silences(lambda call: agents.Coach(call, Judge(), line_open()), times))
    assert (now is agents.Coach) is still_there


def frames(*pieces):
    async def play():
        for piece in pieces:
            yield SimpleNamespace(frame=rtc.AudioFrame(piece.tobytes(), 24000, 1, len(piece)))

    return play()


def heard(stream):
    async def collect():
        return [np.frombuffer(frame.data, dtype=np.int16) async for frame in stream]

    return np.concatenate(asyncio.run(collect()) or [np.zeros(0, np.int16)])


def test_the_quiet_start_of_a_voice_is_cut_across_pieces():
    tone = (np.sin(np.arange(4800) / 10) * 5000).astype(np.int16)
    silence = np.zeros(960, np.int16)
    left = heard(agents._without_quiet_start(frames(*[silence] * 10, tone, tone)))
    assert len(tone) * 2 <= len(left) <= len(tone) * 2 + 24000 * 0.05


def test_a_voice_that_stays_silent_gives_nothing():
    assert len(heard(agents._without_quiet_start(frames(np.zeros(960, np.int16))))) == 0


def test_in_the_call_only_german_is_expected_and_the_coach_expects_both():
    agents.Coach(Call(), None, line_open())
    agents.OtherSide(Call(), None, agents.SCENARIOS["doctor"])
    assert heard_in == [("de", "en"), ("de",)]
