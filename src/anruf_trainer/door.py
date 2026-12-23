"""Keeps an open line affordable: so many calls a day for one visitor, so many for all of them together, and an end
for every call.

Nothing is counted unless CALLS_PER_VISITOR and CALLS_PER_DAY are set, and nothing ends a call unless CALL_MINUTES is.
On your own machine you don't need them.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import secrets
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Literal

Refusal = Literal["visitor", "day"]
_DAY_SECONDS = 86_400
_IPV6_HOME = 64  # bits; everybody behind one connection has at least this many of the address to themselves


@dataclass(frozen=True)
class Limits:
    per_visitor: int
    per_day: int


def limits_from(settings: Mapping[str, str]) -> Limits | None:
    """Both limits or none. Anything else stops the start: a typing mistake must not leave the line open."""
    visitor, day = (_above_zero(settings, name) for name in ("CALLS_PER_VISITOR", "CALLS_PER_DAY"))
    if visitor is None and day is None:
        return None
    if visitor is None or day is None:
        raise ValueError("CALLS_PER_VISITOR and CALLS_PER_DAY only work together")
    return Limits(visitor, day)


def longest_call(settings: Mapping[str, str]) -> int | None:
    """After so many seconds a call ends, whatever is going on in it."""
    minutes = _above_zero(settings, "CALL_MINUTES")
    return minutes and minutes * 60


def _above_zero(settings: Mapping[str, str], name: str) -> int | None:
    value = settings.get(name, "").strip()
    if not value:
        return None
    if not value.isdecimal() or int(value) == 0:
        raise ValueError(f"{name} must be a whole number above zero")
    return int(value)


class Door:
    """Counts the tickets of one day. No address is kept: a visitor is a keyed hash, and the key goes with the day."""

    def __init__(self, limits: Limits | None, now: Callable[[], float] = time.time) -> None:
        self._limits, self._now = limits, now
        self._day = -1
        self._key = b""
        self._calls: Mapping[str, int] = {}

    def refuses(self, address: str) -> Refusal | None:
        """Lets this call in and counts it, or says which limit is reached."""
        if self._limits is None:
            return None
        if (day := int(self._now() // _DAY_SECONDS)) != self._day:
            self._day, self._key, self._calls = day, secrets.token_bytes(16), {}
        if sum(self._calls.values()) >= self._limits.per_day:
            return "day"
        visitor = hmac.new(self._key, _connection(address).encode(), hashlib.sha256).hexdigest()
        so_far = self._calls.get(visitor, 0)
        if so_far >= self._limits.per_visitor:
            return "visitor"
        self._calls = {**self._calls, visitor: so_far + 1}
        return None


def visitor_address(forwarded_for: str | None, peer: str | None) -> str:
    """Where a request comes from. The page listens on localhost only, so a header can only come from our own proxy.
    The proxy adds the address it sees at the end. Whatever stands before it was written by the visitor."""
    return (forwarded_for or "").split(",")[-1].strip() or peer or ""


def _connection(address: str) -> str:
    """One home has one IPv4 address, but more IPv6 addresses than anybody can count."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return address
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped:
            return str(ip.ipv4_mapped)
        return str(ipaddress.ip_network((ip, _IPV6_HOME), strict=False))
    return str(ip)
