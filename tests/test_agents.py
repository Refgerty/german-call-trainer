"""The three parts of a call without sound: which tool leads where, and what is said on the way."""

import asyncio
import json
import time
from types import SimpleNamespace

import pytest

pytest.importorskip("livekit.agents")

import numpy as np
from livekit import rtc
from livekit.agents import DEFAULT_API_CONNECT_OPTIONS, AgentSession, APIStatusError, llm, stt
from livekit.agents.voice.io import TimedString

from anruf_trainer import agents, prompts
from anruf_trainer.interview import ANY_JOB, ANY_JOB_IN_ENGLISH
from anruf_trainer.interview_review import (
    ADVICE,
    NOT_CHECKED,
    NOT_WEIGHED,
    WHAT_NEXT,
    WHAT_NEXT_WITHOUT_GAP,
    Gap,
    German,
    Told,
)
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
    def __init__(self, review=None, seconds=0.0, german=None):
        self.answer = review
        self.german = german
        self.seconds = seconds
        self.asked = []
        self.corrected = 0

    async def review(self, scenario, turns):
        self.asked.append((scenario.id, turns))
        await asyncio.sleep(self.seconds)
        return self.answer

    weigh = review

    async def correct(self, _interview, _turns):
        self.corrected += 1
        await asyncio.sleep(self.seconds)
        return self.german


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
    monkeypatch.setattr(agents.engines, "ears", lambda _patience, languages, _terms: heard_in.append(languages))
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


@pytest.mark.parametrize("why", ["visitor", "day", "broken"])
def test_who_may_not_practise_today_hears_why_and_the_line_ends(why):
    async def ring():
        session, said, closed = AgentSession(llm=Script()), [], asyncio.Event()
        session.on("conversation_item_added", lambda event: said.append(event.item.text_content))
        session.on("close", lambda _event: closed.set())
        await session.start(agents.Coach(Call(), Judge(), line_open(), why))
        await asyncio.wait_for(closed.wait(), 2)
        return said

    assert asyncio.run(ring()) == [prompts.NO_CALL[why]]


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


@pytest.mark.parametrize(
    "part", [lambda call: agents.Coach(call, Judge(), line_open()), lambda call: agents.OtherSide(call, Judge(), DOCTOR)]
)
def test_a_call_has_an_end_whoever_is_speaking(part):
    async def call_with_an_end():
        session, said, closed = AgentSession(llm=Script()), [], asyncio.Event()
        session.on("conversation_item_added", lambda event: said.append(event.item.text_content))
        session.on("close", lambda _event: closed.set())
        await session.start(part(Call()))
        await agents.end_after(session, 0.05)
        await asyncio.wait_for(closed.wait(), 2)
        return said

    assert asyncio.run(call_with_an_end())[-1] == prompts.TIME_IS_UP


def test_without_a_review_the_line_says_so_and_goes_on():
    model = Script({"start_practice": {"call": "flat"}}, {"end_practice": {}})
    result = after("A flat.", "Tschüss.", model=model, judge=Judge(None))
    assert result.said[-1] == prompts.NO_REVIEW


def test_a_slow_review_is_announced_and_then_read(monkeypatch):
    monkeypatch.setattr(agents, "_REVIEW_IS_LATE_SECONDS", (0.01, 5.0))
    judge = Judge(Review(reached=True, good=None, fixes=[]), seconds=0.03)
    model = Script({"start_practice": {"call": "flat"}}, {"end_practice": {}})
    result = after("A flat.", "Tschüss.", "Hm.", model=model, judge=judge)
    assert prompts.STILL_READING[1] not in result.said
    late = result.said.index(prompts.STILL_READING[0])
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


WENT_WRONG = "Erzählen Sie mir von einem Fehler bei der Arbeit. Was ist passiert?"
WEAK = Told(strong=None, gap=Gap(turn=4, said="immer gut testen", lack="no_case"))
A_MISTAKE = German(fixes=[Fix(turn=2, said="als Köchin", better="als ein Köchin", why="Only for this test")])
AN_INTERVIEW = ({"start_practice": {"call": "interview"}}, WENT_WRONG, {"end_practice": {}})
ANSWERS = ("A job interview.", "Ich bin Anna, es geht um die Stelle als Köchin.", "Man muss immer gut testen. Tschüss.")


def test_an_interview_names_the_weak_answer_and_the_next_round_starts_there():
    judge, model = Judge(WEAK), Script(*AN_INTERVIEW, {"start_practice": {"call": "interview"}}, "Und wie ging es aus?")
    result = after(*ANSWERS, "Another round.", "Einmal war das Salz weg.", model=model, judge=judge)
    review = next(text for text in result.said if text.startswith("That was"))
    assert ADVICE["no_case"] in review and WENT_WRONG in review
    assert isinstance(result.part, agents.Interviewer)
    assert f"{ANY_JOB.again} {WENT_WRONG}" in result.said
    assert WENT_WRONG in result.part.instructions
    assert result.said.count(ANY_JOB.opening) == 1


@pytest.mark.parametrize(("told", "german", "last"), [
    (WEAK, A_MISTAKE, ["That was 2 questions.", f"One thing to fix. I heard <de>Als Köchin.</de>|{WHAT_NEXT}"]),
    (WEAK, None, ["That was 2 questions.", f"{NOT_CHECKED} {WHAT_NEXT}|"]),
    (None, A_MISTAKE, [NOT_WEIGHED, "One thing to fix."]),
    (None, None, [prompts.NO_REVIEW]),
])
def test_first_what_was_told_and_then_the_german(told, german, last):
    result = after(*ANSWERS, model=Script(*AN_INTERVIEW), judge=Judge(told, german=german))
    assert isinstance(result.part, agents.InterviewDebrief)
    for text, expected in zip(result.said[-len(last):], last, strict=True):
        start, _, end = expected.partition("|")
        assert text.startswith(start) and text.endswith(end)
    assert sum("fix" in text or NOT_CHECKED in text for text in result.said) == len(last) - 1
    if told:
        assert ADVICE["no_case"] in result.part.instructions and last[1].partition(".")[0] in result.part.instructions


A_CASE = "Tell me about something that broke at work. What did you do first?"
IN_ENGLISH = ("An interview in English.", "I am Anna, it is about the job as a cook.", "You should always test well.")


def in_english(told, *answers, more=()):
    judge = Judge(told)
    script = Script({"start_practice": {"call": "english_interview"}}, A_CASE, "Thanks, you will hear from us. Goodbye.", *answers)
    return after(*IN_ENGLISH, *more, model=script, judge=judge), judge


def test_an_english_interview_is_english_from_the_first_word_to_the_review():
    weak = Told(strong=None, gap=Gap(turn=4, said="always test well", lack="no_case"))
    result, judge = in_english(weak)
    assert heard_in[1] == ("en",) and ANY_JOB_IN_ENGLISH.opening in result.said
    assert isinstance(result.part, agents.InterviewDebrief) and judge.corrected == 0
    review, last = result.said[-2:]
    assert f"The question was: {A_CASE} You said: Always test well. {ADVICE['no_case']}" in review
    assert last == WHAT_NEXT and "<de>" not in review


@pytest.mark.parametrize(("told", "last"), [(Told(strong=None, gap=None), WHAT_NEXT_WITHOUT_GAP), (None, prompts.NO_REVIEW)])
def test_an_english_interview_without_a_gap_or_without_a_review(told, last):
    result, _ = in_english(told)
    assert result.said[-1] == last


def test_a_weak_german_answer_does_not_open_the_english_interview():
    english = ({"start_practice": {"call": "english_interview"}},)
    result = after(*ANSWERS, "Now one in English.", model=Script(*AN_INTERVIEW, *english), judge=Judge(WEAK))
    assert result.part.name == "english_interview"
    assert result.said[-1] == ANY_JOB_IN_ENGLISH.opening
    assert result.call.weak_questions == {"interview": WENT_WRONG}


def test_two_rounds_ask_about_different_things():
    call = Call()
    for _ in range(2):
        agents.Interviewer(call, Judge(), ANY_JOB)
    assert len(call.topics) == 2 * ANY_JOB.topics_in_a_round


@pytest.mark.parametrize(("times", "asks_the_model"), [(1, 0), (2, 1)])
def test_an_interviewer_first_gives_time_and_then_a_hint(times, asks_the_model):
    now, model = asyncio.run(_silences(lambda call: agents.Interviewer(call, Judge(), ANY_JOB), times))
    assert now is agents.Interviewer
    assert len(model.asked) == asks_the_model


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


def test_who_waits_for_the_review_is_not_asked_what_comes_next():
    async def silent_while_it_is_read():
        never = asyncio.get_running_loop().create_future()
        session = AgentSession(llm=Script())
        said = []
        session.on("conversation_item_added", lambda event: said.append(event.item.text_content))
        await session.start(agents.Debrief(Call(), Judge(), DOCTOR, never))
        for times in (1, 2, 3):
            await session.current_agent.on_silence(times)
        await asyncio.sleep(0.05)
        await session.aclose()
        return said

    said = asyncio.run(silent_while_it_is_read())
    assert prompts.WHAT_NEXT not in said and prompts.GOODBYE not in said


@pytest.mark.parametrize(("seconds_ago", "is_silent"), [(2.0, False), (30.0, True)])
def test_who_is_still_talking_is_not_told_to_take_their_time(seconds_ago, is_silent):
    async def away():
        session = AgentSession(llm=Script())
        said = []
        session.on("conversation_item_added", lambda event: said.append(event.item.text_content))
        await session.start(agents.Interviewer(Call(), Judge(), ANY_JOB))
        part = session.current_agent
        part._last_words = agents.time.monotonic() - seconds_ago
        part._on_user_state(SimpleNamespace(new_state="away"))
        await asyncio.sleep(0.05)
        await session.aclose()
        return said

    assert (ANY_JOB.take_your_time in asyncio.run(away())) is is_silent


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


def test_the_silence_after_an_answer_counts_from_the_last_word(monkeypatch):
    """The recogniser reports the end of a turn late, and until where it has listened. The coach has talked for 40 s."""
    words = [
        TimedString("Ich", start_time=43.0, end_time=43.2, confidence=0.9, start_time_offset=40.0),
        TimedString("komme.", start_time=43.2, end_time=43.8, start_time_offset=40.0),
    ]
    final = stt.SpeechData(language="de", text="Ich komme.", start_time=42.5, end_time=45.0, words=words)

    async def recogniser(_agent, audio, _settings):
        async for _ in audio:
            break
        yield stt.SpeechEvent(type=stt.SpeechEventType.FINAL_TRANSCRIPT, alternatives=[final])
        yield stt.SpeechEvent(type=stt.SpeechEventType.END_OF_SPEECH)

    async def line():
        yield rtc.AudioFrame(bytes(960), 24000, 1, 480)

    async def listen(call):
        return [event async for event in agents.Part.stt_node(agents.Coach(call, None, line_open()), line(), None)]

    monkeypatch.setattr(agents.Agent.default, "stt_node", recogniser)
    call = Call()
    _, end = asyncio.run(listen(call))
    call.caller_said("Ich komme.")
    assert end.speech_end_time == pytest.approx(time.time() + 3.8, abs=0.5)
    assert round(call.turns[-1].seconds, 1) == 0.8
    assert [word.sure for word in call.turns[-1].words] == [0.9, 1.0]


def waits(monkeypatch, part, question, *groups):
    """How long the other side lets the caller go on after each group of a number."""
    seconds = []
    monkeypatch.setattr(agents.OtherSide, "session", SimpleNamespace(
        off=lambda *_: None, update_options=lambda endpointing_opts: seconds.append(endpointing_opts["min_delay"])))

    async def recogniser(_part, _audio, _settings):
        for words in groups:
            yield stt.SpeechEvent(stt.SpeechEventType.FINAL_TRANSCRIPT, alternatives=[stt.SpeechData("de", words)])
            yield stt.SpeechEvent(stt.SpeechEventType.END_OF_SPEECH)

    async def listen():
        return [event async for event in part.stt_node(None, None)]

    monkeypatch.setattr(agents.Part, "stt_node", recogniser)
    monkeypatch.setattr(agents, "overheard", lambda audio, *_: audio)
    monkeypatch.setattr(agents.engines, "second_ear", lambda _language: None)
    for role, words in (("user", "Mein Rücken tut weh, seit drei Tagen."), ("assistant", question)):
        part._on_words(SimpleNamespace(item=llm.ChatMessage(role=role, content=[words])))
    assert len(asyncio.run(listen())) == 2 * len(groups)
    return seconds


@pytest.mark.parametrize(("question", "groups", "expected"), [
    ("Wie ist Ihre Telefonnummer?", ["Null eins sieben eins.", "Drei neun zwei.", "Null null sechs vier."], [2.0, 2.0, 0.0]),
    ("Ihr Geburtsdatum, bitte.", ["Dritter Mai.", "Neunzehnhundertneunzig."], [2.0, 0.0]),
    ("Worum geht es denn?", ["Seit drei Tagen.", "Tut mein Rücken weh."], [0.0, 0.0]),
])
def test_the_other_side_waits_until_a_number_is_complete(monkeypatch, question, groups, expected):
    part = agents.OtherSide(Call(), None, agents.SCENARIOS["doctor"])
    assert waits(monkeypatch, part, question, *groups) == expected


def test_the_next_number_begins_at_nothing(monkeypatch):
    part = agents.OtherSide(Call(), None, agents.SCENARIOS["doctor"])
    whole = "Null drei null, zwei drei eins zwei fünf, vier acht sieben."
    assert waits(monkeypatch, part, "Wie ist Ihre Telefonnummer?", whole) == [0.0]
    assert waits(monkeypatch, part, "Und wann sind Sie geboren?", "Dritter Mai.") == [2.0]


def test_the_review_does_not_inherit_the_patience(monkeypatch):
    part = agents.OtherSide(Call(), None, agents.SCENARIOS["doctor"])
    seconds = waits(monkeypatch, part, "Wie ist Ihre Telefonnummer?", "Null eins sieben eins.")
    asyncio.run(part.on_exit())
    assert seconds == [2.0, 0.0]


def told(part, question, first, second):
    """The other side asks, and both recognisers write down the answer. What does the model get told for its next words?"""
    part._on_own_state(SimpleNamespace(new_state="speaking"))
    part._on_words(SimpleNamespace(item=llm.ChatMessage(role="assistant", content=[question])))
    part._hear_again(second)
    talk = llm.ChatContext.empty()
    asyncio.run(part.on_user_turn_completed(talk, llm.ChatMessage(role="user", content=[first])))
    return [message.text_content for message in talk.messages()]


@pytest.mark.parametrize(("question", "first", "second", "asks"), [
    ("Wie ist Ihr Name?", "Hier ist Frau Jansen.", "hier ist frau jensen", prompts.ASK_TO_SPELL),
    ("Wie ist Ihr Name?", "Hier ist Frau Jansen.", "ja hier ist frau jansen", None),
    ("Wie ist Ihre Telefonnummer?", "0302312548.", "null drei null zwei drei eins zwei fünf vier acht sieben", prompts.ASK_BACK),
    ("Und Ihr Geburtsdatum?", "Dritter Mai 1990.", "dritter mai 1990", None),
    ("Worum geht es denn?", "Ich habe Rückenschmerzen.", "ich habe kopfschmerzen", None),
    ("Wie ist Ihr Name?", "Hier ist Frau Jansen.", "", None),
])
def test_the_other_side_asks_back_where_the_recognisers_disagree(question, first, second, asks):
    part = agents.OtherSide(Call(), None, agents.SCENARIOS["doctor"])
    assert told(part, question, first, second) == ([asks] if asks else [])


def test_it_asks_back_once_and_not_in_circles():
    part = agents.OtherSide(Call(), None, agents.SCENARIOS["doctor"])
    asked = [bool(told(part, "Wie ist Ihr Name, bitte?", "Frau Jansen.", "frau jensen")) for _ in range(3)]
    assert asked == [True, False, True]


SPELL_IT = "Frau Jensen, richtig? Können Sie mir den Namen bitte buchstabieren?"


@pytest.mark.parametrize(("again", "first", "second", "clearer"), [
    (SPELL_IT, "JTL News, a wie Anton, n wie Nordpol.", "j wie julius a wie anton n wie nordpol", "Jan: J, A, N."),
    (SPELL_IT, "Nein, Jansen.", "nein jansen", None),
    ("Ist 030 23 richtig? Wie ist die Telefonnummer?", "neun null drei null zwei drei", "nein null drei null", "Nein. 03023."),
])
def test_the_model_gets_the_second_answer_the_way_it_is_clearest(again, first, second, clearer):
    part = agents.OtherSide(Call(), None, agents.SCENARIOS["doctor"])
    assert told(part, "Wie ist Ihr Name?", "Frau Jansen.", "frau jensen") == [prompts.ASK_TO_SPELL]
    assert told(part, again, first, second) == ([clearer] if clearer else [])


def test_what_the_caller_spelled_stays_in_the_words_of_the_caller():
    part = agents.OtherSide(Call(), None, agents.SCENARIOS["doctor"])
    told(part, "Wie ist Ihr Name?", "Frau Jansen.", "frau jensen")
    part._on_words(SimpleNamespace(item=llm.ChatMessage(role="assistant", content=[SPELL_IT])))
    talk, answer = llm.ChatContext.empty(), "J wie Julius, a wie Anton, n wie Nordpol."
    asyncio.run(part.on_user_turn_completed(talk, llm.ChatMessage(role="user", content=[answer])))
    assert [message.role for message in talk.messages()] == ["user"]


def test_a_spelled_name_is_heard_once_more_in_one_piece(monkeypatch):
    """While it streams, "w wie wilhelm e wie emil" arrives in pieces, and the first letter is gone."""
    part, listened = agents.OtherSide(Call(), None, agents.SCENARIOS["doctor"]), []

    async def whole(frames, _ear, _within):
        listened.extend(frames)
        return "j wie julius a wie anton n wie nordpol"

    async def line():
        for frame in ("silence", "the answer"):
            yield frame

    async def passed_on():
        return [frame async for frame in part._kept(line())]

    monkeypatch.setattr(agents, "heard_whole", whole)
    monkeypatch.setattr(agents.engines, "second_ear", lambda _language: None)
    told(part, "Wie ist Ihr Name?", "Frau Jan.", "frau jahn")
    part._last_answer.append("what the other side said")
    part._on_own_state(SimpleNamespace(new_state="speaking"))
    part._on_words(SimpleNamespace(item=llm.ChatMessage(role="assistant", content=[SPELL_IT])))
    assert asyncio.run(passed_on()) == ["silence", "the answer"]
    part._hear_again("a wie anton n wie nordpol")
    talk = llm.ChatContext.empty()
    asyncio.run(part.on_user_turn_completed(talk, llm.ChatMessage(role="user", content=["Wie Julius, a wie Anton."])))
    assert listened == ["silence", "the answer"]
    assert [message.text_content for message in talk.messages()] == ["Jan: J, A, N."]


def test_the_other_side_waits_for_the_next_letter(monkeypatch):
    part = agents.OtherSide(Call(), None, agents.SCENARIOS["doctor"])
    assert waits(monkeypatch, part, SPELL_IT, "J wie Julius.", "A wie Anton.") == [2.0, 2.0]


@pytest.mark.parametrize(("pieces", "asks"), [
    (("null drei null", "zwei drei eins zwei fünf vier acht sieben"), False),
    (("null drei null", "zwei drei eins zwei fünf acht vier sieben"), True),
])
def test_waits_a_moment_for_the_rest_of_what_the_second_one_heard(pieces, asks):
    part = agents.OtherSide(Call(), None, agents.SCENARIOS["doctor"])
    part._on_words(SimpleNamespace(item=llm.ChatMessage(role="assistant", content=["Wie ist Ihre Telefonnummer?"])))
    part._hear_again(pieces[0])
    talk, answer = llm.ChatContext.empty(), llm.ChatMessage(role="user", content=["030 23125487."])

    async def late():
        asyncio.get_running_loop().call_later(0.1, part._hear_again, pieces[1])
        begun = time.monotonic()
        await part.on_user_turn_completed(talk, answer)
        return time.monotonic() - begun

    seconds = asyncio.run(late())
    assert bool(talk.messages()) == asks
    assert seconds < (0.8 if asks else 0.3)  # who agrees does not wait any longer


def test_an_answer_about_anything_else_does_not_wait():
    part = agents.OtherSide(Call(), None, agents.SCENARIOS["doctor"])
    begun = time.monotonic()
    assert told(part, "Worum geht es denn?", "Mein Rücken tut weh.", "") == []
    assert time.monotonic() - begun < 0.1


def test_words_from_before_the_question_raise_no_doubt():
    part = agents.OtherSide(Call(), None, agents.SCENARIOS["doctor"])
    part._hear_again("guten tag ich habe seit drei tagen rückenschmerzen")
    assert told(part, "Wie ist Ihr Name?", "Frau Jansen.", "frau jansen") == []


def test_the_review_still_gets_what_the_second_recogniser_wrote():
    call = Call()
    part = agents.OtherSide(call, None, agents.SCENARIOS["doctor"])
    call.caller_said("Hier ist Frau Jansen.")
    told(part, "Wie ist Ihr Name?", "Hier ist Frau Jansen.", "hier ist frau jensen")
    assert [word.text for word in call.evidence[0].words if word.sure == 0.0] == ["Jansen."]


def test_an_interviewer_does_not_ask_back():
    part = agents.Interviewer(Call(), None, ANY_JOB)
    assert told(part, "Wie ist Ihr Name?", "Hier ist Frau Jansen.", "hier ist frau jensen") == []


def test_an_interviewer_waits_after_every_answer_anyway(monkeypatch):
    part = agents.Interviewer(Call(), None, ANY_JOB)
    assert waits(monkeypatch, part, "Wie ist Ihre Telefonnummer?", "Null eins sieben eins.") == []


@pytest.mark.parametrize(("said", "tools"), [
    ("Ich bin Pavel, Softwareentwickler.", []),
    ("Können Sie bitte langsamer sprechen?", ["speak_slower"]),
    ("Can you speak slower, please?", ["speak_slower"]),
    ("Ich möchte jetzt aufhören.", ["end_practice"]),
    ("Nein, ich habe keine Fragen mehr.", ["end_practice"]),
    ("Danke, tschüss.", ["end_practice"]),
    ("No, I have no questions.", ["end_practice"]),
    ("I am Pavel, a software engineer.", []),
    ("Ich musste sehr schnell lernen, wie man einen vollen Server wieder zum Laufen bringt, und das hat am Ende auch "
     "wirklich gut geklappt, ohne Schaden.", []),
])
def test_an_interviewer_gets_a_tool_only_if_the_caller_can_mean_it(said, tools):
    part = agents.Interviewer(Call(), None, ANY_JOB)
    talk = llm.ChatContext.empty()
    talk.add_message(role="assistant", content=ANY_JOB.opening)
    talk.add_message(role="user", content=said)
    assert [tool.id for tool in part.offered(talk, part.tools)] == tools


def test_a_talk_with_a_tool_in_it_keeps_all_tools():
    part = agents.Interviewer(Call(), None, ANY_JOB)
    talk = llm.ChatContext([llm.FunctionCall(call_id="1", name="speak_slower", arguments="{}")])
    talk.add_message(role="user", content="Ich bin Pavel.")
    assert len(part.offered(talk, part.tools)) == len(part.tools) == 2
