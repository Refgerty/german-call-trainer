# Where the code comes from

Everything in this repository was written for it, starting on 22 December 2026. Nothing comes from an employer:
no code, no prompts, no data, no recordings and no voices.

Three pieces have a history of their own, all by the same author:

- `quoteguard` (MIT, github.com/Refgerty/quoteguard) is used unchanged to check the quotes in a review.
- `tools/cov.py` comes from `incident-swarm` (MIT, github.com/Refgerty/incident-swarm).
- Three ideas in `agents.py` and `engines.py` were worked out before in a private project of the author: a model that
  doesn't think during live turns, filling the prompt cache during the greeting, and waiting until the caller can hear
  the line.

## Used as they are

| Part | Version | Licence | What it does here |
|---|---|---|---|
| LiveKit server | 1.13.9 | Apache-2.0 | carries the call between the browser and the agent |
| livekit-agents with the plugins deepgram, anthropic and silero | 1.8.6 | Apache-2.0 | turn taking, interruptions, tools |
| livekit, livekit-api (Python) | 1.1.20, 1.2.2 | Apache-2.0 | audio frames, tickets into a room |
| livekit-client (JavaScript, from jsDelivr with a checksum) | 2.26.3 | Apache-2.0 | the call in the browser |
| Silero VAD (inside livekit-plugins-silero) | | MIT | notices when somebody speaks |
| anthropic | 0.125.0 | MIT | the way to the model, for Claude and for DeepSeek, which speaks the same protocol |
| aiohttp | 3.14.5 | Apache-2.0 and MIT | the page and the ticket |
| pydantic | 2.14.1 | MIT | the shape of a review |
| numpy | 2.5.4 | BSD-3-Clause | audio |
| PyAV with FFmpeg inside | 19.0.2 | BSD-3-Clause, FFmpeg LGPL/GPL | slower speech at the same pitch |
| pytest | 9.1.1 | MIT | tests |

Services: speech recognition (Flux, and Nova-3 as a second opinion) and voices (Aura-2) by Deepgram through their
European endpoint. The conversation and the review by DeepSeek V4.1 Flash (DeepSeek, China) or by Claude (Anthropic),
whichever is chosen. The page uses fonts that are already on the visitor's computer.
