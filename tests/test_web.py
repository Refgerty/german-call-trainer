import asyncio

import pytest

pytest.importorskip("livekit.api")
aiohttp_test = pytest.importorskip("aiohttp.test_utils")

from livekit import api

from anruf_trainer import web
from anruf_trainer.names import AGENT_NAME, CALLER

KEY, SECRET = "test-key", "a-test-secret-that-is-long-enough-to-sign"


@pytest.fixture(autouse=True)
def line(monkeypatch):
    monkeypatch.setenv("LIVEKIT_API_KEY", KEY)
    monkeypatch.setenv("LIVEKIT_API_SECRET", SECRET)
    monkeypatch.setenv("PUBLIC_LIVEKIT_URL", "wss://line.example")
    for name in ("TEST_MODE", "CALLS_PER_VISITOR", "CALLS_PER_DAY"):
        monkeypatch.delenv(name, raising=False)


def asked(method, path):
    async def ask():
        async with aiohttp_test.TestClient(aiohttp_test.TestServer(web.app())) as client:
            response = await client.request(method, path)
            body = await (response.json() if response.content_type == "application/json" else response.text())
            return response, body

    return asyncio.run(ask())


def test_a_ticket_opens_one_room_for_one_caller_and_calls_the_trainer():
    _, first = asked("POST", "/call")
    _, second = asked("POST", "/call")
    claims, other = (api.TokenVerifier(KEY, SECRET).verify(answer["ticket"]) for answer in (first, second))
    assert claims.identity == CALLER
    assert claims.video.room_join and claims.video.room != other.video.room
    assert not claims.video.room_admin and not claims.video.can_publish_data
    assert [agent.agent_name for agent in claims.room_config.agents] == [AGENT_NAME]
    assert claims.room_config.max_participants == 2


def test_the_ticket_is_not_kept_anywhere():
    response, answer = asked("POST", "/call")
    assert response.headers["Cache-Control"] == "no-store"
    assert answer["url"] == "wss://line.example"
    assert answer["test"] is False


def test_the_page_says_when_it_runs_in_test_mode(monkeypatch):
    monkeypatch.setenv("TEST_MODE", "http://127.0.0.1:8123")
    assert asked("POST", "/call")[1]["test"] is True


def test_the_page_may_only_talk_to_itself_and_the_line():
    response, page = asked("GET", "/")
    policy = response.headers["Content-Security-Policy"]
    assert "German call trainer" in page
    assert "connect-src 'self' wss://line.example https://line.example" in policy
    assert "frame-ancestors 'none'" in policy


@pytest.mark.parametrize(("mind", "shown"), [("deepseek", "DeepSeek (China)"), ("claude", "Claude (USA)")])
def test_the_page_says_who_gets_to_read_the_words(monkeypatch, mind, shown):
    monkeypatch.setenv("MIND", mind)
    page = asked("GET", "/")[1]
    assert shown in page
    assert "{mind}" not in page


def test_a_ticket_cannot_be_fetched_by_a_link():
    assert asked("GET", "/call")[0].status == 405


def calls_from(*addresses):
    """One call after the other, each from the address that our own proxy has seen."""

    async def ask():
        async with aiohttp_test.TestClient(aiohttp_test.TestServer(web.app())) as client:
            answers = [await client.post("/call", headers={"X-Forwarded-For": address}) for address in addresses]
            return [(answer.status, (await answer.json()).get("limit")) for answer in answers]

    return asyncio.run(ask())


def test_an_open_line_has_limits(monkeypatch):
    monkeypatch.setenv("CALLS_PER_VISITOR", "1")
    monkeypatch.setenv("CALLS_PER_DAY", "2")
    one, two, three = "203.0.113.7", "198.51.100.20", "192.0.2.55"
    made_up = f"10.0.0.1, {one}"
    assert calls_from(one, made_up, two, three) == [(200, None), (429, "visitor"), (200, None), (429, "day")]


def test_your_own_line_has_none():
    assert calls_from(*["127.0.0.1"] * 12) == [(200, None)] * 12


def test_a_mistake_in_a_limit_keeps_the_page_closed(monkeypatch):
    monkeypatch.setenv("CALLS_PER_VISITOR", "3")
    with pytest.raises(ValueError, match="only work together"):
        web.app()


def test_nothing_outside_the_page_folder_is_served():
    assert asked("GET", "/static/../src/anruf_trainer/web.py")[0].status == 404
    assert asked("GET", "/static/%2e%2e/deploy/compose.yml")[0].status in (403, 404)


def test_health():
    assert asked("GET", "/health")[1] == "ok"
