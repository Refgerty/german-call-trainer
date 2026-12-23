import pytest

from anruf_trainer import minds


def test_claude_answers_unless_another_service_is_named(monkeypatch):
    monkeypatch.delenv("MIND", raising=False)
    assert minds.chosen() is minds.CLAUDE
    monkeypatch.setenv("MIND", "deepseek")
    assert minds.chosen() is minds.DEEPSEEK


def test_a_name_nobody_knows_stops_the_start(monkeypatch):
    monkeypatch.setenv("MIND", "deepsek")
    with pytest.raises(ValueError, match="deepsek.*claude, deepseek"):
        minds.chosen()


@pytest.mark.parametrize("mind", [minds.CLAUDE, minds.DEEPSEEK])
def test_no_service_thinks_before_it_speaks(mind):
    assert mind.quick["thinking"] == {"type": "disabled"}


def test_the_page_can_say_where_the_words_go():
    assert (minds.DEEPSEEK.name, minds.DEEPSEEK.where) == ("DeepSeek", "China")
