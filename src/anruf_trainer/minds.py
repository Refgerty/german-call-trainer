"""Which service thinks: Claude, or DeepSeek, which speaks the same Messages API."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any


@dataclass(frozen=True)
class Mind:
    name: str
    where: str
    key: str  # the environment variable that holds the key
    url: str | None
    live: str
    review: str
    # With thinking the first word takes seconds, without it half of one.
    quick: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({"thinking": {"type": "disabled"}}))


CLAUDE = Mind(
    name="Claude",
    where="USA",
    key="ANTHROPIC_API_KEY",
    url=None,
    live="claude-haiku-5-5",
    review="claude-sonnet-5-6",
    quick=MappingProxyType({"thinking": {"type": "disabled"}, "output_config": {"effort": "low"}}),
)
DEEPSEEK = Mind(
    name="DeepSeek",
    where="China",
    key="DEEPSEEK_API_KEY",
    url="https://api.deepseek.com/anthropic",
    live="deepseek-flash",
    review="deepseek-flash",
)
MINDS: Mapping[str, Mind] = MappingProxyType({"claude": CLAUDE, "deepseek": DEEPSEEK})


def chosen() -> Mind:
    """The service named in MIND, Claude if there is none."""
    name = os.environ.get("MIND") or "claude"
    if name not in MINDS:
        raise ValueError(f"MIND is {name!r}, known are {', '.join(MINDS)}")
    return MINDS[name]
