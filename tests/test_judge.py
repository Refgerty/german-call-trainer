import asyncio
from types import SimpleNamespace

import pytest

anthropic = pytest.importorskip("anthropic")

from anruf_trainer.heard import Turn
from anruf_trainer.interview import ANY_JOB
from anruf_trainer.interview_review import Gap, German, Told
from anruf_trainer.judge import NO_THINKING, Judge, by_tool
from anruf_trainer.review import Review
from anruf_trainer.scenarios import DOCTOR

TURNS = (Turn("other", "Praxis Doktor Weber, guten Tag."), Turn("caller", "Ich brauche ein Termin."))
GOOD_ANSWER = Review(reached=True, good=None, fixes=[]).model_dump_json()


class FakeClaude:
    """Stands in for the client: gives a prepared answer, or fails the way the network does."""

    def __init__(self, text=GOOD_ANSWER, stop_reason="end_turn", error=None):
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))
        self._text, self._stop_reason, self._error = text, stop_reason, error
        self.asked = {}

    def with_options(self, **_options):
        return self

    async def _create(self, **request):
        self.asked = request
        if self._error:
            raise self._error
        return SimpleNamespace(
            stop_reason=self._stop_reason,
            usage=SimpleNamespace(input_tokens=1, output_tokens=1),
            content=[SimpleNamespace(type="thinking"), self._block()],
        )

    def _block(self):
        if isinstance(self._text, dict):
            return SimpleNamespace(type="tool_use", input=self._text)
        return SimpleNamespace(type="text", text=self._text)


def reviewed(client):
    return asyncio.run(Judge(client).review(DOCTOR, TURNS))


def test_a_usable_answer_becomes_a_review():
    assert reviewed(FakeClaude()) == Review(reached=True, good=None, fixes=[])


def test_the_model_sees_the_call_as_numbered_turns():
    client = FakeClaude()
    reviewed(client)
    assert client.asked["messages"][0]["content"].splitlines()[1] == "2. Caller: Ich brauche ein Termin."


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens", "schema_enforcement_failed"])
def test_an_answer_that_did_not_end_normally_is_not_used(stop_reason):
    assert reviewed(FakeClaude(stop_reason=stop_reason)) is None


@pytest.mark.parametrize("text", ["", "not json", '{"reached": true}'])
def test_an_answer_that_does_not_fit_is_not_used(text):
    assert reviewed(FakeClaude(text=text)) is None


def test_nobody_waits_forever_for_a_review():
    class Slow(FakeClaude):
        async def _create(self, **request):
            await asyncio.sleep(5)

    assert asyncio.run(Judge(Slow(), timeout=0.01).review(DOCTOR, TURNS)) is None


def test_a_failed_request_costs_the_review_and_not_the_call():
    error = anthropic.APIConnectionError(request=None)
    assert reviewed(FakeClaude(error=error)) is None


def test_an_interview_is_read_twice_and_without_its_goodbye():
    talk = (*TURNS, Turn("other", "Und sonst?"), Turn("caller", "Ich muss auflegen, tschüss."))
    for ask, answer in (("weigh", Told(strong=None, gap=None)), ("correct", German(fixes=[]))):
        client = FakeClaude(text=answer.model_dump_json())
        assert asyncio.run(getattr(Judge(client), ask)(ANY_JOB, talk)) == answer
        assert client.asked["messages"][0]["content"].splitlines()[-1] == "2. Caller: Ich brauche ein Termin."


def test_a_review_that_found_nothing_at_all_is_asked_for_once_more():
    found = Told(strong=None, gap=Gap(turn=2, said="ein Termin", lack="no_case"))

    class NothingAtFirst(FakeClaude):
        async def _create(self, **request):
            self._text = (found if self.asked else Told(strong=None, gap=None)).model_dump_json()
            return await super()._create(**request)

    assert asyncio.run(Judge(NothingAtFirst()).weigh(ANY_JOB, TURNS)) == found


def test_nobody_is_asked_about_an_interview_without_an_answer():
    client = FakeClaude()
    assert asyncio.run(Judge(client).weigh(ANY_JOB, TURNS[:1])) is None
    assert client.asked == {}


FIX = {"turn": 2, "said": "ein Termin", "better": "einen Termin", "why": "Brauchen takes the accusative."}


def handed_in(answer, stop_reason="tool_use", **how):
    client = FakeClaude(text=answer, stop_reason=stop_reason)
    judge = Judge(client, model="deepseek-flash", shape=by_tool(**how))
    return asyncio.run(judge.review(DOCTOR, TURNS)), client.asked


def test_a_service_without_enforced_answers_hands_the_review_in_through_a_tool():
    review, asked = handed_in({"reached": False, "good": None, "fixes": [FIX]}, effort=NO_THINKING)
    assert [fix.better for fix in review.fixes] == ["einen Termin"]
    assert asked["model"] == "deepseek-flash"
    assert asked["tool_choice"] == {"type": "tool", "name": asked["tools"][0]["name"]}
    assert asked["thinking"] == {"type": "disabled"}


def test_a_service_that_thinks_cannot_be_forced_to_use_the_tool():
    _, asked = handed_in({"reached": True})
    assert "tool_choice" not in asked
    assert asked["output_config"] == {"effort": "low"}


def test_what_the_tool_leaves_out_is_empty():
    review, _ = handed_in({"reached": True})
    assert review == Review(reached=True, good=None, fixes=[])


@pytest.mark.parametrize("answer", [{}, {"reached": "perhaps"}, {"reached": True, "fixes": [{"turn": 2}]}])
def test_a_tool_filled_in_wrongly_is_not_used(answer):
    assert handed_in(answer)[0] is None


def test_a_review_that_was_cut_off_is_not_used():
    assert handed_in({"reached": True}, stop_reason="max_tokens")[0] is None
