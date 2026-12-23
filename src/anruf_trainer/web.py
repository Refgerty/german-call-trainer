"""The page with the call button, and the ticket into a call: `python -m anruf_trainer.web`.

Listens on localhost only. Before this faces the internet it needs a proxy with HTTPS and the limits from door.py.
"""

from __future__ import annotations

import datetime as dt
import hmac
import json
import logging
import os
import secrets
from pathlib import Path

from aiohttp import web
from livekit import api

from . import minds
from .door import Door, limits_from, visitor_address
from .names import CALLER
from .phone import one_call, signature

log = logging.getLogger("anruf_trainer.web")

PAGE = Path(__file__).resolve().parents[2] / "page"
_DOOR = web.AppKey("door", Door)
_TICKET_MINUTES = 20
_POLICY = (
    "default-src 'self'; script-src 'self' https://cdn.jsdelivr.net; style-src 'self'; "
    "connect-src 'self' {livekit}; media-src blob:; frame-ancestors 'none'"
)


def ticket(room: str) -> str:
    """Lets one caller into one room and calls the trainer into it."""
    grants = api.VideoGrants(room_join=True, room=room, can_publish=True, can_subscribe=True, can_publish_data=False)
    token = api.AccessToken(os.environ["LIVEKIT_API_KEY"], os.environ["LIVEKIT_API_SECRET"])
    valid = dt.timedelta(minutes=_TICKET_MINUTES)
    return token.with_identity(CALLER).with_ttl(valid).with_grants(grants).with_room_config(one_call()).to_jwt()


async def new_call(request: web.Request) -> web.Response:
    forwarded_for = ",".join(request.headers.getall("X-Forwarded-For", []))
    limit = request.app[_DOOR].refuses(visitor_address(forwarded_for, request.remote))
    if limit:
        log.info("no ticket, the limit for one %s is reached", limit)
        return web.json_response({"limit": limit}, status=429, headers={"Cache-Control": "no-store"})
    room = f"trainer-{secrets.token_hex(8)}"
    answer = {"url": _public_url(), "ticket": ticket(room), "test": bool(os.environ.get("TEST_MODE"))}
    return web.json_response(answer, headers={"Cache-Control": "no-store"})


async def ring(request: web.Request) -> web.Response:
    """Somebody calls from a phone, and the agent asks whether they may."""
    try:
        asked = json.loads(await request.text())
        caller, given = str(asked["caller"]), str(asked["signature"])
    except (ValueError, KeyError, TypeError):
        return web.Response(status=403)
    if not hmac.compare_digest(given.encode(), signature(caller).encode()):
        return web.Response(status=403)
    limit = request.app[_DOOR].refuses(caller)
    if limit:
        log.info("a phone call is refused, the limit for one %s is reached", limit)
    return web.json_response({"limit": limit})


async def index(_request: web.Request) -> web.Response:
    livekit, mind = _public_url(), minds.chosen()
    policy = _POLICY.format(livekit=f"{livekit} {livekit.replace('ws', 'http', 1)}")
    page = (PAGE / "index.html").read_text(encoding="utf-8").replace("{mind}", f"{mind.name} ({mind.where})")
    return web.Response(text=page, content_type="text/html", headers={"Content-Security-Policy": policy})


async def health(_request: web.Request) -> web.Response:
    return web.Response(text="ok")


def app() -> web.Application:
    application = web.Application()
    application[_DOOR] = Door(limits_from(os.environ))
    application.add_routes([web.get("/", index), web.get("/health", health), web.post("/call", new_call), web.post("/ring", ring)])
    application.router.add_static("/static", PAGE)
    return application


def _public_url() -> str:
    """Where the browser finds LiveKit; through the tunnel that is the visitor's own machine."""
    return os.environ.get("PUBLIC_LIVEKIT_URL", "ws://localhost:7880")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    web.run_app(app(), host="127.0.0.1", port=int(os.environ.get("WEB_PORT", "8120")), print=log.info)
