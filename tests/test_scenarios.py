import re

import pytest

from anruf_trainer import prompts
from anruf_trainer.scenarios import SCENARIOS

ALL = list(SCENARIOS.values())


@pytest.mark.parametrize("scenario", ALL, ids=lambda s: s.id)
def test_what_is_read_aloud_has_no_digits_or_symbols(scenario):
    for text in (scenario.briefing, scenario.opening, scenario.done, scenario.not_done, *scenario.facts):
        assert not re.search(r"[0-9€%/&*#]", text), text


@pytest.mark.parametrize("scenario", ALL, ids=lambda s: s.id)
def test_role_prompt_holds_everything_the_role_needs(scenario):
    text = prompts.role(scenario)
    for part in (scenario.goal, scenario.friction, *scenario.facts, *scenario.needs):
        assert part in text


@pytest.mark.parametrize("scenario", ALL, ids=lambda s: s.id)
def test_role_prompt_names_the_tools_that_exist(scenario):
    assert {"speak_slower", "end_practice"} <= set(re.findall(r"tool (\w+)", prompts.role(scenario)))


def test_the_coach_offers_exactly_the_calls_that_exist():
    text = prompts.coach(ALL)
    assert re.findall(r"^- (\w+): ", text, re.M) == list(SCENARIOS)


def test_the_first_words_say_that_it_is_an_ai_and_that_nothing_is_recorded():
    assert "I'm an AI" in prompts.WHO_IS_THIS
    assert "not recorded" in prompts.WHO_IS_THIS


def test_after_the_call_the_coach_knows_the_review():
    assert "I heard" in prompts.after(ALL[0], "I heard <de>ein Termin</de>")


def test_every_call_has_its_own_voice():
    assert len({scenario.voice for scenario in ALL}) == len(ALL)
