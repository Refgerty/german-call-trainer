"""Names that the page, the worker and the tests have to agree on."""

import os

AGENT_NAME = os.environ.get("AGENT_NAME", "trainer")  # a second line on the same server needs another one
CALLER = "caller"
PART = "trainer.part"  # participant attribute: who is on the line right now
