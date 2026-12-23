import pytest

pytest.importorskip("livekit.plugins.anthropic")

from livekit.agents import llm

from anruf_trainer import engines
from anruf_trainer.minds import CLAUDE, DEEPSEEK


@pytest.fixture
def asked(monkeypatch):
    """What reaches the service, without a service."""
    requests = []
    monkeypatch.setattr(engines.anthropic.LLM, "chat", lambda _self, **request: requests.append(request))
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    return requests


def conversation(*turns):
    context = llm.ChatContext.empty()
    context.add_message(role="system", content="You play Frau Keller.")
    for role, text in turns:
        context.add_message(role=role, content=text)
    return context


def test_the_model_answers_without_thinking_first(asked):
    engines.LiveMind(DEEPSEEK).chat(chat_ctx=conversation(("user", "Hallo")))
    engines.LiveMind(CLAUDE).chat(chat_ctx=conversation(("user", "Hallo")), extra_kwargs={"max_tokens": 5})
    assert asked[0]["extra_kwargs"]["thinking"] == {"type": "disabled"}
    assert asked[1]["extra_kwargs"] == {**CLAUDE.quick, "max_tokens": 5}


def test_a_silent_caller_gets_a_turn_of_their_own(asked):
    """Otherwise the model finishes its own last sentence, or speaks for the caller."""
    before = conversation(("user", "Guten Tag."), ("assistant", "Worum geht es denn?"))
    engines.LiveMind(DEEPSEEK).chat(chat_ctx=before)
    last = asked[0]["chat_ctx"].items[-1]
    assert (last.role, last.text_content) == ("user", engines.SAYS_NOTHING)
    assert before.items[-1].role == "assistant"


def test_a_caller_who_spoke_is_passed_on_as_they_are(asked):
    context = conversation(("assistant", "Guten Tag."), ("user", "Hallo"))
    engines.LiveMind(DEEPSEEK).chat(chat_ctx=context)
    assert asked[0]["chat_ctx"] is context


def test_the_request_goes_to_the_service_that_was_chosen(asked):
    mind = engines.LiveMind(DEEPSEEK)
    assert mind.model == "deepseek-flash"
    assert mind.provider == "api.deepseek.com"


def test_the_ears_get_the_languages_they_should_listen_for(monkeypatch):
    built = []
    monkeypatch.setenv("DEEPGRAM_API_KEY", "test-key")
    monkeypatch.setattr(engines.deepgram, "STTv2", lambda **options: built.append(options["language_hint"]))
    engines.ears(engines.QUICK)
    engines.ears(engines.PATIENT, engines.GERMAN_ONLY)
    assert built == [["de", "en"], ["de"]]
