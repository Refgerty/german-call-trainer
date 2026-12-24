"""A stand-in for Claude that costs nothing: fixed answers in the format of the Messages API.

It lets the whole line be tested (hearing, turn taking, voices, tools, silence, the way into the review)
without a key and without cost. It says nothing about how good the real model is.

    python bench/fake_model.py --first-word 0.5
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import re
from collections.abc import AsyncIterator
from typing import Any

from aiohttp import web

log = logging.getLogger("fake_model")

FIRST_WORD: web.AppKey[float] = web.AppKey("first_word", float)
ROLE_LINES = (
    "Worum geht es denn?",
    "Sind Sie gesetzlich oder privat versichert?",
    "Diese Woche ist leider alles voll. Geht Dienstag um acht Uhr zwanzig?",
    "Dann vielleicht Donnerstag um sechzehn Uhr vierzig?",
    "Gut, dann trage ich Sie ein. Bringen Sie bitte Ihre Versichertenkarte mit.",
)
ONCE_MORE = "Entschuldigung, das habe ich nicht genau verstanden. Können Sie das bitte noch einmal sagen?"
SPELL_IT = "Entschuldigung, das habe ich nicht genau verstanden. Können Sie den Namen bitte buchstabieren?"
_LETTERS = re.compile(r"(\w+): (?:\w, )+\w\.")  # how a spelled name reaches the model
ASKS = {"rezept": "Gern. Wie ist Ihr Name?", "zurückrufen": "Gern. Wie ist Ihre Telefonnummer?", "neu bei ihnen": "Dann brauche ich Ihr Geburtsdatum."}
HINT = "<en>You could say:</en> Mein Rücken tut seit einer Woche weh. <en>Now you.</en>"
MISTAKES = (("ein Termin", "einen Termin"), ("ich kann nicht", "kann ich nicht"), ("seit eine Woche", "seit einer Woche"))

Block = dict[str, Any]


def text(words: str) -> Block:
    return {"type": "text", "text": words}


def tool(name: str, **arguments: str) -> Block:
    return {"type": "tool_use", "id": f"toolu_{name}", "name": name, "input": arguments}


def plain(message: dict[str, Any]) -> str:
    content = message["content"]
    if isinstance(content, str):
        return content
    return " ".join(part.get("text", "") for part in content if part.get("type") == "text")


def answer(request: dict[str, Any]) -> list[Block]:
    system = " ".join(part["text"] for part in request["system"]) if isinstance(request["system"], list) else request["system"]
    last = plain(request["messages"][-1])
    said = last.lower()
    if "format" in request.get("output_config", {}):
        return [text(json.dumps(review(last), ensure_ascii=False))]
    if "has been silent" in system or "has been silent" in said:
        return [text(HINT)]
    if "not sure that you got" in system or "not sure that you got" in said:
        return [text(ONCE_MORE)]
    if "did not get the caller's name" in system or "did not get the caller's name" in said:
        return [text(SPELL_IT)]
    if letters := _LETTERS.search(last):
        return [text(f"Danke, {letters.group(1)}.")]
    if system.startswith("You play"):
        return on_the_other_side(request, said)
    if re.search(r"\b(stop|bye|tsch(ü|u)ss?|enough)\b", said):
        return [tool("hang_up")]
    for name, sign in (("doctor", "doctor|arzt"), ("office", "office|amt"), ("flat", "flat|wohnung")):
        if re.search(sign, said):
            return [tool("start_practice", call=name)]
    return [text("Which one: the doctor, the city office, or a flat viewing?")]


def on_the_other_side(request: dict[str, Any], said: str) -> list[Block]:
    if re.search(r"\b(hilfe|help)\b", said):
        return [text(HINT)]
    if re.search(r"tschüs|wiederhören", said):
        return [text("Auf Wiederhören."), tool("end_practice")]
    if "langsam" in said:
        return [tool("speak_slower")]
    for sign, question in ASKS.items():  # for bench/dictate.py
        if sign in said:
            return [text(question)]
    turns = sum(message["role"] == "user" for message in request["messages"])
    return [text(ROLE_LINES[(turns - 1) % len(ROLE_LINES)])]


def review(call: str) -> dict[str, Any]:
    fixes = []
    for number, words in re.findall(r"^(\d+)\. Caller: (.*)$", call, re.M):
        for wrong, right in MISTAKES:
            if found := re.search(rf"\b{re.escape(wrong)}\b", words, re.I):
                fixes.append({"turn": int(number), "said": found.group(0), "better": right, "why": "Fixed answer for tests"})
    return {"reached": "Donnerstag" in call, "good": None, "fixes": fixes[:3]}


async def messages(request: web.Request) -> web.StreamResponse:
    body = await request.json()
    blocks = answer(body)
    await asyncio.sleep(request.app[FIRST_WORD])
    reason = "tool_use" if any(block["type"] == "tool_use" for block in blocks) else "end_turn"
    envelope = {
        "id": "msg_fake", "type": "message", "role": "assistant", "model": body["model"], "content": [],
        "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1},
    }  # fmt: skip
    if not body.get("stream"):
        return web.json_response({**envelope, "content": blocks, "stop_reason": reason})
    response = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
    await response.prepare(request)
    async for event in events(envelope, blocks, reason):
        await response.write(f"event: {event['type']}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n".encode())
    return response


async def events(envelope: dict[str, Any], blocks: list[Block], reason: str) -> AsyncIterator[dict[str, Any]]:
    yield {"type": "message_start", "message": envelope}
    for index, block in enumerate(blocks):
        if block["type"] == "text":
            yield {"type": "content_block_start", "index": index, "content_block": {"type": "text", "text": ""}}
            for piece in re.findall(r".{1,12}", block["text"], re.S):
                yield {"type": "content_block_delta", "index": index, "delta": {"type": "text_delta", "text": piece}}
                await asyncio.sleep(0.02)
        else:
            yield {"type": "content_block_start", "index": index, "content_block": {**block, "input": {}}}
            delta = {"type": "input_json_delta", "partial_json": json.dumps(block["input"])}
            yield {"type": "content_block_delta", "index": index, "delta": delta}
        yield {"type": "content_block_stop", "index": index}
    yield {"type": "message_delta", "delta": {"stop_reason": reason, "stop_sequence": None}, "usage": {"output_tokens": 1}}
    yield {"type": "message_stop"}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--first-word", type=float, default=0.5, help="seconds until the first word")
    parser.add_argument("--port", type=int, default=8123)
    args = parser.parse_args()
    app = web.Application()
    app[FIRST_WORD] = args.first_word
    app.add_routes([web.post("/v1/messages", messages)])
    web.run_app(app, host="127.0.0.1", port=args.port, print=log.info)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
