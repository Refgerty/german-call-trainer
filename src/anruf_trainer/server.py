"""The agent as a LiveKit worker: `python -m anruf_trainer.server start`."""

from __future__ import annotations

import asyncio
import logging
import os

from livekit.agents import AgentServer, AgentSession, JobContext, JobProcess, cli, llm
from livekit.agents.voice import ConversationItemAddedEvent, room_io
from livekit.plugins import silero

from . import __version__, engines, minds, phone
from .agents import SILENT_AFTER_SECONDS, Coach, end_after
from .door import longest_call
from .judge import judge_of
from .names import AGENT_NAME
from .state import Call

log = logging.getLogger("anruf_trainer")

_CALLS_AT_ONCE = 4
_LONGEST_CALL = longest_call(os.environ)
_READY_PROCESSES = 3  # as many callers may ring in the same second; the next one finds the line busy
_MEASURED = ("stopped_speaking_at", "started_speaking_at", "llm_node_ttft", "tts_node_ttfb", "e2e_latency")


def _busy(worker: AgentServer) -> float:
    """How full the line is. Counted in calls, not in processor load: a start-up peak must not block the line."""
    return len(worker.active_jobs) / _CALLS_AT_ONCE


def prewarm(process: JobProcess) -> None:
    process.userdata["vad"] = silero.VAD.load(min_silence_duration=0.4, sample_rate=16000)


server = AgentServer(
    setup_fnc=prewarm,
    host="127.0.0.1",
    port=int(os.environ.get("AGENT_PORT", "8121")),
    num_idle_processes=_READY_PROCESSES,
    load_fnc=_busy,
    load_threshold=0.99,
    initialize_process_timeout=30,
)


@server.rtc_session(agent_name=AGENT_NAME)
async def answer(ctx: JobContext) -> None:
    call = Call()
    mind = minds.chosen()
    judge = judge_of(mind)
    session: AgentSession = AgentSession(
        stt=engines.ears(engines.QUICK),
        vad=ctx.proc.userdata["vad"],
        llm=engines.LiveMind(mind),
        tts=engines.voice(engines.COACH_ENGLISH),
        user_away_timeout=SILENT_AFTER_SECONDS,
        turn_handling={
            "turn_detection": "stt",
            "endpointing": {"mode": "fixed", "min_delay": 0.0, "max_delay": 1.0},
            "interruption": {"enabled": True, "mode": "vad", "min_duration": 0.5, "false_interruption_timeout": 1.5},
            "preemptive_generation": {"enabled": True, "preemptive_tts": True},
        },
    )

    @session.on("conversation_item_added")
    def _remember(event: ConversationItemAddedEvent) -> None:
        item = event.item
        if not isinstance(item, llm.ChatMessage) or not item.text_content:
            return
        if item.role == "user":
            call.caller_said(item.text_content)
        elif item.role == "assistant":
            call.other_said(item.text_content)
        measured = {name: round(item.metrics[name], 2) for name in _MEASURED if name in (item.metrics or {})}
        log.info("turn %s %d characters %.1f s %s", item.role, len(item.text_content), call.turns[-1].seconds, measured)

    await ctx.connect()
    ready = asyncio.Event()
    ctx.room.on("local_track_subscribed", lambda _track: ready.set())
    no_call = await phone.refused(await ctx.wait_for_participant())
    log.info("call started, version %s, %s", __version__, mind.live)
    await session.start(
        agent=Coach(call, judge, ready, no_call),
        room=ctx.room,
        room_options=room_io.RoomOptions(delete_room_on_close=True),
    )
    if _LONGEST_CALL:
        limit = asyncio.create_task(end_after(session, _LONGEST_CALL))
        session.on("close", lambda _event: limit.cancel())


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    log.info("trainer %s with %s", __version__, minds.chosen().name)
    cli.run_app(server)
