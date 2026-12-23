"""Asks the model for the review of a finished practice call."""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import anthropic
from pydantic import ValidationError

from .heard import Turn
from .minds import CLAUDE, DEEPSEEK, Mind
from .review import Review, as_numbered_turns, instructions
from .scenarios import Scenario

log = logging.getLogger(__name__)

# If the safety system declines a harmless call by mistake, the API repeats it on another model.
_FALLBACK_BETA = "server-side-fallback-2026-07-01"
_TOOL = "hand_in_review"
NO_THINKING = "none"


def by_schema(effort: str = "low") -> dict[str, Any]:
    """Claude: the API makes sure that the answer has the shape of a Review."""
    return {
        "output_config": {
            "effort": effort,
            "format": {"type": "json_schema", "schema": anthropic.transform_schema(Review)},
        },
        "betas": [_FALLBACK_BETA],
        "extra_body": {"fallbacks": "default"},
    }


def by_tool(effort: str = "low") -> dict[str, Any]:
    """DeepSeek: no enforced shape, so the model fills in a tool. It can only be forced to while it does not think.

    A second of thinking is worth it: without it the review corrected good German (bench/run_review.py).
    """
    tool = {
        "name": _TOOL,
        "description": "Hands in your review. Always use it, it is the only way the caller gets to hear the review.",
        "input_schema": Review.model_json_schema(),
    }
    if effort != NO_THINKING:
        return {"tools": [tool], "thinking": {"type": "enabled"}, "output_config": {"effort": effort}}
    return {
        "tools": [tool],
        "tool_choice": {"type": "tool", "name": _TOOL},
        "thinking": {"type": "disabled"},
        "extra_body": {"temperature": 0},
    }


@dataclass(frozen=True)
class Judge:
    client: anthropic.AsyncAnthropic
    model: str = CLAUDE.review
    shape: Mapping[str, Any] = field(default_factory=by_schema)
    timeout: float = 15.0  # for everything together: the caller is on the line

    async def review(self, scenario: Scenario, turns: Sequence[Turn]) -> Review | None:
        """The model's review, still unchecked; None if there is no usable answer in time."""
        client = self.client.with_options(max_retries=1)
        try:
            async with asyncio.timeout(self.timeout):
                answer = await client.beta.messages.create(
                    model=self.model,
                    max_tokens=8000,
                    system=instructions(scenario),
                    messages=[{"role": "user", "content": as_numbered_turns(turns)}],
                    **self.shape,
                )
        except (TimeoutError, anthropic.APIConnectionError, anthropic.APIStatusError) as error:
            log.warning("no review: %s", type(error).__name__)
            return None
        log.info("review: %d tokens in, %d out", answer.usage.input_tokens, answer.usage.output_tokens)
        if answer.stop_reason not in ("end_turn", "tool_use"):
            log.warning("no review: stopped with %s", answer.stop_reason)
            return None
        return _parsed(answer.content)


def judge_of(mind: Mind, model: str | None = None, effort: str = "low", timeout: float = 15.0) -> Judge:
    client = anthropic.AsyncAnthropic(api_key=os.environ[mind.key], base_url=mind.url)
    shape = by_tool(effort) if mind is DEEPSEEK else by_schema(effort)
    return Judge(client, model or mind.review, shape, timeout)


def _parsed(content: Sequence[Any]) -> Review | None:
    handed_in = next((block.input for block in content if block.type == "tool_use"), None)
    try:
        if handed_in is not None:
            return Review.model_validate({"good": None, "fixes": [], **handed_in})
        return Review.model_validate_json("".join(block.text for block in content if block.type == "text"))
    except ValidationError as error:
        log.warning("no review: %d fields do not fit", error.error_count())
        return None
