"""Calls from a phone: a number at a provider, LiveKit SIP, and from there the same room as from the page.

Nobody fetches a ticket here, so the agent asks at the door itself. The door stands in the process of the page and
counts both ways in together. LiveKit hands over a hash of the caller's number, never the number.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import re
from collections.abc import Sequence
from typing import Literal

import aiohttp
from livekit import api, rtc

from .door import Refusal, limits_from
from .names import AGENT_NAME

log = logging.getLogger(__name__)

NoCall = Refusal | Literal["broken"]
_THE_DOOR_ANSWERS_WITHIN = aiohttp.ClientTimeout(total=2)
_NUMBER = re.compile(r"\+[1-9]\d{6,14}")
_LONGEST_CALL = 1800  # seconds; the last safety net, CALL_MINUTES ends a call with a goodbye before that


async def refused(caller: rtc.RemoteParticipant) -> NoCall | None:
    """Why this caller can't practise now, or None. Whoever can't be counted is not let in."""
    if caller.kind != rtc.ParticipantKind.PARTICIPANT_KIND_SIP or limits_from(os.environ) is None:
        return None
    asked = {"caller": caller.identity, "signature": signature(caller.identity)}
    door = f"http://127.0.0.1:{os.environ.get('WEB_PORT', '8120')}/ring"
    try:
        async with aiohttp.ClientSession(timeout=_THE_DOOR_ANSWERS_WITHIN) as http, http.post(door, json=asked) as answer:
            answer.raise_for_status()
            return (await answer.json())["limit"]
    except (aiohttp.ClientError, TimeoutError) as error:
        log.error("nobody at the door: %s", type(error).__name__)
        return "broken"


def signature(caller: str) -> str:
    """Only our own agent can make it. Otherwise a stranger could use up the calls of a whole day."""
    return hmac.new(os.environ["LIVEKIT_API_SECRET"].encode(), f"ring {caller}".encode(), hashlib.sha256).hexdigest()


def one_call() -> api.RoomConfiguration:
    """A room for one caller and the trainer."""
    trainer = api.RoomAgentDispatch(agent_name=AGENT_NAME)
    return api.RoomConfiguration(agents=[trainer], empty_timeout=20, departure_timeout=5, max_participants=2)


def trunk_name(number: str) -> str:
    return f"{AGENT_NAME} {number}"


def trunk(number: str, addresses: Sequence[str], longest_call: int = _LONGEST_CALL) -> api.SIPInboundTrunkInfo:
    """Calls to this number, and only if they come from the provider."""
    if not _NUMBER.fullmatch(number):
        raise ValueError(f"{number!r} is not a number like +4921412345678")  # an empty one would mean every call
    if not addresses:
        raise ValueError("without the addresses of the provider anybody could call")
    return api.SIPInboundTrunkInfo(
        name=trunk_name(number),
        numbers=[number],
        allowed_addresses=addresses,
        max_call_duration={"seconds": longest_call},
    )


def rule(trunk_id: str) -> api.SIPDispatchRuleInfo:
    """Every call gets a room of its own."""
    own_room = api.SIPDispatchRuleIndividual(room_prefix=AGENT_NAME)
    return api.SIPDispatchRuleInfo(
        name=AGENT_NAME,
        trunk_ids=[trunk_id],
        rule=api.SIPDispatchRule(dispatch_rule_individual=own_room),
        hide_phone_number=True,
        room_config=one_call(),
    )
