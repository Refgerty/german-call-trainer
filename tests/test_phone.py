"""Calls from a phone come in without the page, but they are counted at the same door."""

import asyncio
from types import SimpleNamespace

import pytest

pytest.importorskip("livekit.api")
aiohttp_test = pytest.importorskip("aiohttp.test_utils")

from livekit import rtc

from anruf_trainer import phone, web
from anruf_trainer.names import AGENT_NAME

ANNA, BEN = "sip_1f2e3d4c5b6a7988", "sip_99aabbccddeeff00"
BY_PHONE = rtc.ParticipantKind.PARTICIPANT_KIND_SIP
BY_PAGE = rtc.ParticipantKind.PARTICIPANT_KIND_STANDARD


@pytest.fixture(autouse=True)
def line(monkeypatch):
    monkeypatch.setenv("LIVEKIT_API_KEY", "test-key")
    monkeypatch.setenv("LIVEKIT_API_SECRET", "a-test-secret-that-is-long-enough-to-sign")
    monkeypatch.setenv("CALLS_PER_VISITOR", "1")
    monkeypatch.setenv("CALLS_PER_DAY", "3")


def caller(identity, kind=BY_PHONE):
    return SimpleNamespace(identity=identity, kind=kind)


def with_the_page(monkeypatch, work):
    """Runs the page on a free port, where the agent finds it."""

    async def run():
        async with aiohttp_test.TestClient(aiohttp_test.TestServer(web.app())) as client:
            monkeypatch.setenv("WEB_PORT", str(client.port))
            return await work(client)

    return asyncio.run(run())


def test_the_phone_and_the_page_have_one_door(monkeypatch):
    async def calls(client):
        by_phone = [await phone.refused(caller(who)) for who in (ANNA, ANNA, BEN)]
        by_page = [(await client.post("/call", headers={"X-Forwarded-For": f"203.0.113.{n}"})).status for n in (1, 2)]
        return by_phone, by_page, await phone.refused(caller("sip_0000000000000000"))

    assert with_the_page(monkeypatch, calls) == ([None, "visitor", None], [200, 429], "day")


def test_who_comes_from_the_page_has_been_counted_there(monkeypatch):
    async def call(_client):
        return [await phone.refused(caller("caller", BY_PAGE)) for _ in range(5)]

    assert with_the_page(monkeypatch, call) == [None] * 5


def test_your_own_line_does_not_ask(monkeypatch):
    monkeypatch.delenv("CALLS_PER_VISITOR")
    monkeypatch.delenv("CALLS_PER_DAY")
    monkeypatch.setenv("WEB_PORT", "1")  # nobody there
    assert asyncio.run(phone.refused(caller(ANNA))) is None


def test_who_cannot_be_counted_is_not_let_in(monkeypatch):
    monkeypatch.setenv("WEB_PORT", "1")
    assert asyncio.run(phone.refused(caller(ANNA))) == "broken"


@pytest.mark.parametrize("signature", [None, "", "0" * 64])
def test_a_stranger_cannot_use_up_the_calls_of_a_day(monkeypatch, signature):
    async def ring(client):
        asked = {"caller": ANNA} | ({} if signature is None else {"signature": signature})
        return (await client.post("/ring", json=asked)).status, await phone.refused(caller(ANNA))

    assert with_the_page(monkeypatch, ring) == (403, None)


@pytest.mark.parametrize("body", ["", "[]", "nonsense", '{"caller": 5, "signature": 7}', '{"signature": "é", "caller": "a"}'])
def test_nonsense_at_the_door_is_refused_too(monkeypatch, body):
    async def ring(client):
        return (await client.post("/ring", data=body)).status

    assert with_the_page(monkeypatch, ring) == 403


def test_the_number_of_a_caller_stays_outside():
    rule = phone.rule("ST_trunk")
    assert rule.hide_phone_number
    assert list(rule.trunk_ids) == ["ST_trunk"]
    assert [agent.agent_name for agent in rule.room_config.agents] == [AGENT_NAME]
    assert rule.room_config.max_participants == 2
    assert rule.rule.dispatch_rule_individual.room_prefix == "trainer"
    assert not rule.rule.dispatch_rule_individual.no_randomness


def test_only_the_provider_can_ring():
    trunk = phone.trunk("+4921412345678", ["54.172.60.0/30"], longest_call=900)
    assert list(trunk.numbers) == ["+4921412345678"]
    assert list(trunk.allowed_addresses) == ["54.172.60.0/30"]
    assert trunk.max_call_duration.seconds == 900


@pytest.mark.parametrize("number", ["", "0214 123456", "+49 214 12345", "4921412345678", "+0123456789"])
def test_a_number_that_would_let_every_call_in_is_refused(number):
    with pytest.raises(ValueError, match="like \\+49"):
        phone.trunk(number, ["54.172.60.0/30"])


def test_a_trunk_for_everybody_is_refused():
    with pytest.raises(ValueError, match="addresses"):
        phone.trunk("+4921412345678", [])
