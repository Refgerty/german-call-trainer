"""Speech recognition, voices and the live model.

Deepgram is used through its European endpoint: closer to the server, and the audio stays in the EU.
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from typing import Any

from livekit.agents import NOT_GIVEN, llm
from livekit.agents.utils import is_given
from livekit.plugins import anthropic, deepgram

from .minds import Mind

EARS_URL = "wss://api.eu.deepgram.com/v2/listen"
SECOND_EAR_URL = "https://api.eu.deepgram.com/v1/listen"
VOICE_URL = "https://api.eu.deepgram.com/v1/speak"
SAMPLE_RATE = 24000
COACH_ENGLISH = "aura-2-andromeda-en"
COACH_GERMAN = "aura-2-julius-de"
SLOWER = 0.8

# Words from the three calls that a recogniser would otherwise break into pieces or take for another word.
KEYTERMS = (
    "Anmeldung",
    "anmelden",
    "Wohnungsgeberbestätigung",
    "Akutsprechstunde",
    "Rückenschmerzen",
    "Versichertenkarte",
    "Personalausweis",
    "Nebenkosten",
    "Kaltmiete",
    "Besichtigung",
)


# How sure the recogniser has to be that a turn is over. Measured with bench/ears.py: 0.6 answers half a
# second earlier than 0.8, but cuts into every pause of a learner who is looking for a word.
QUICK = 0.6
PATIENT = 0.8
_START_THINKING = 0.3
# In an interview people stop between two sentences to think, and the recogniser takes that for the end. So the turn is
# over two and a half seconds after the last word. In bench/pauses.py nobody who thought for two seconds was interrupted.
LET_THEM_THINK = {
    "endpointing": {"mode": "fixed", "min_delay": 2.5, "max_delay": 2.5},
    # the reply is ready when that time is over, after a long answer with many pauses too
    "preemptive_generation": {"enabled": True, "preemptive_tts": True, "max_speech_duration": 120.0, "max_retries": 10},
}

# With both languages in mind the recogniser takes a short "Nein" for "nine", and on a phone "Hilfe" for "Yes".
# Listening for German only, it got 22 of 22 short answers right on a phone line instead of 13.
BOTH = ("de", "en")
GERMAN_ONLY = ("de",)


def ears(
    sure_that_it_is_over: float, languages: Sequence[str] = BOTH, terms: Sequence[str] = KEYTERMS
) -> deepgram.STTv2:
    """The languages are a hint: whole sentences in another one mostly get through as well."""
    return deepgram.STTv2(
        model="flux-general-multi",
        language_hint=list(languages),
        eager_eot_threshold=_START_THINKING,
        eot_threshold=sure_that_it_is_over,
        eot_timeout_ms=3000,
        keyterm=list(terms),
        mip_opt_out=True,
        base_url=os.environ.get("EARS_URL", EARS_URL),
        api_key=os.environ["DEEPGRAM_API_KEY"],
    )


def second_ear(language: str = "de") -> deepgram.STT:
    """Another model for the same words. It is slower to finish, which does not matter: nobody waits for it."""
    return deepgram.STT(
        model="nova-3",
        language=language,
        interim_results=False,
        punctuate=False,
        filler_words=False,
        vad_events=False,
        endpointing_ms=300,
        mip_opt_out=True,
        base_url=os.environ.get("SECOND_EAR_URL", SECOND_EAR_URL),
        api_key=os.environ["DEEPGRAM_API_KEY"],
    )


def voice(name: str) -> deepgram.TTS:
    return deepgram.TTS(
        model=name,
        sample_rate=SAMPLE_RATE,
        mip_opt_out=True,
        base_url=os.environ.get("VOICE_URL", VOICE_URL),
        api_key=os.environ["DEEPGRAM_API_KEY"],
    )


SAYS_NOTHING = "(The caller says nothing.)"


class LiveMind(anthropic.LLM):
    """The model for a running call: it answers at once and does not think first."""

    def __init__(self, mind: Mind) -> None:
        super().__init__(
            model=mind.live, api_key=os.environ[mind.key], base_url=mind.url or NOT_GIVEN, caching="ephemeral"
        )
        self._quick = mind.quick

    def chat(self, *, chat_ctx: llm.ChatContext, extra_kwargs: Any = NOT_GIVEN, **kwargs: Any) -> Any:
        given = extra_kwargs if is_given(extra_kwargs) else {}
        return super().chat(chat_ctx=_caller_last(chat_ctx), extra_kwargs={**self._quick, **given}, **kwargs)


def _caller_last(context: llm.ChatContext) -> llm.ChatContext:
    """After a silence the last words are the model's own. It would go on with them, or speak for the caller."""
    last = context.items[-1] if context.items else None
    if not isinstance(last, llm.ChatMessage) or last.role != "assistant":
        return context
    longer = context.copy()
    longer.add_message(role="user", content=SAYS_NOTHING)
    return longer
