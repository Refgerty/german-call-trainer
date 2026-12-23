"""Asks the model for the review of a finished practice call."""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, TypeVar

import anthropic
from pydantic import BaseModel, ValidationError

from .heard import Turn
from .interview import Interview
from .interview_review import German, Told, german_instructions, the_talk, told_instructions
from .minds import CLAUDE, DEEPSEEK, Mind
from .review import Review, as_numbered_turns, instructions
from .scenarios import Scenario

log = logging.getLogger(__name__)

# If the safety system declines a harmless call by mistake, the API repeats it on another model.
_FALLBACK_BETA = "server-side-fallback-2026-07-01"
_TOOL = "hand_in_review"
NO_THINKING = "none"
_NOTHING = Told(strong=None, gap=None)

Shape = Callable[[type[BaseModel]], dict[str, Any]]
R = TypeVar("R", bound=BaseModel)


def by_schema(effort: str = "low") -> Shape:
    """Claude: the API makes sure that the answer has the shape of a review."""
    return lambda review: {
        "output_config": {
            "effort": effort,
            "format": {"type": "json_schema", "schema": anthropic.transform_schema(review)},
        },
        "betas": [_FALLBACK_BETA],
        "extra_body": {"fallbacks": "default"},
    }


def by_tool(effort: str = "low") -> Shape:
    """DeepSeek: no enforced shape, so the model fills in a tool. It can only be forced to while it does not think.

    A second of thinking is worth it: without it the review corrected good German (bench/run_review.py).
    """
    mode: dict[str, Any] = {"thinking": {"type": "enabled"}, "output_config": {"effort": effort}}
    if effort == NO_THINKING:
        mode = {
            "tool_choice": {"type": "tool", "name": _TOOL},
            "thinking": {"type": "disabled"},
            "extra_body": {"temperature": 0},
        }
    return lambda review: {
        "tools": [
            {
                "name": _TOOL,
                "description": "Hands in your review. Always use it, it is the only way the caller gets to hear the review.",
                "input_schema": review.model_json_schema(),
            }
        ],
        **mode,
    }


@dataclass(frozen=True)
class Judge:
    client: anthropic.AsyncAnthropic
    model: str = CLAUDE.review
    shape: Shape = field(default_factory=by_schema)
    timeout: float = 15.0  # for everything together: the caller is on the line
    interview_timeout: float = 35.0  # ten minutes of talk take longer to read

    async def review(self, scenario: Scenario, turns: Sequence[Turn]) -> Review | None:
        """The model's review, still unchecked; None if there is no usable answer in time."""
        return await self._read(Review, instructions(scenario), turns, self.timeout)

    async def weigh(self, interview: Interview, turns: Sequence[Turn]) -> Told | None:
        """After an interview: what the answers were worth. If nothing was strong and nothing weak, it is asked again:
        one review in 28 came back like that, for an interview that had both."""
        asked = Told, told_instructions(interview), the_talk(turns), self.interview_timeout
        told = await self._read(*asked)
        return await self._read(*asked) if told == _NOTHING else told

    async def correct(self, interview: Interview, turns: Sequence[Turn]) -> German | None:
        """After an interview: the mistakes in the German."""
        return await self._read(German, german_instructions(interview), the_talk(turns), self.interview_timeout)

    async def _read(self, review: type[R], system: str, turns: Sequence[Turn], within: float) -> R | None:
        if not turns:
            return None
        client = self.client.with_options(max_retries=1)
        try:
            async with asyncio.timeout(within):
                answer = await client.beta.messages.create(
                    model=self.model,
                    max_tokens=8000,
                    system=system,
                    messages=[{"role": "user", "content": as_numbered_turns(turns)}],
                    **self.shape(review),
                )
        except (TimeoutError, anthropic.APIConnectionError, anthropic.APIStatusError) as error:
            log.warning("no review: %s", type(error).__name__)
            return None
        log.info("%s: %d tokens in, %d out", review.__name__, answer.usage.input_tokens, answer.usage.output_tokens)
        if answer.stop_reason not in ("end_turn", "tool_use"):
            log.warning("no review: stopped with %s", answer.stop_reason)
            return None
        return _parsed(review, answer.content)


def judge_of(mind: Mind, model: str | None = None, effort: str = "low", timeout: float = 15.0) -> Judge:
    client = anthropic.AsyncAnthropic(api_key=os.environ[mind.key], base_url=mind.url)
    shape = by_tool(effort) if mind is DEEPSEEK else by_schema(effort)
    return Judge(client, model or mind.review, shape, timeout)


def _parsed(review: type[R], content: Sequence[Any]) -> R | None:
    handed_in = next((block.input for block in content if block.type == "tool_use"), None)
    try:
        if handed_in is not None:
            # a model that leaves out an empty field means that there is nothing
            nothing = {name: [] if name == "fixes" else None for name in review.model_fields if name != "reached"}
            return review.model_validate({**nothing, **handed_in})
        return review.model_validate_json("".join(block.text for block in content if block.type == "text"))
    except ValidationError as error:
        log.warning("no review: %d fields do not fit", error.error_count())
        return None
