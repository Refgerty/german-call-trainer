import pytest

from anruf_trainer.door import Door, Limits, limits_from, longest_call, visitor_address

NOON = 20_000 * 86_400 + 43_200
HOME, OFFICE = "203.0.113.7", "198.51.100.20"


def door(per_visitor=2, per_day=5, now=lambda: NOON):
    return Door(Limits(per_visitor, per_day), now)


def test_without_limits_nobody_is_counted():
    line = Door(None)
    assert [line.refuses(HOME) for _ in range(50)] == [None] * 50


def test_a_visitor_gets_their_calls_and_no_more():
    line = door(per_visitor=2)
    assert [line.refuses(HOME) for _ in range(3)] == [None, None, "visitor"]
    assert line.refuses(OFFICE) is None


def test_all_visitors_together_have_a_limit_too():
    line = door(per_visitor=2, per_day=3)
    assert [line.refuses(f"203.0.113.{number}") for number in range(4)] == [None, None, None, "day"]


def test_a_call_that_was_refused_does_not_count():
    line = door(per_visitor=1, per_day=2)
    assert [line.refuses(HOME) for _ in range(5)] == [None] + ["visitor"] * 4
    assert line.refuses(OFFICE) is None


def test_a_new_day_starts_at_zero():
    at = [NOON]
    line = door(per_visitor=1, now=lambda: at[0])
    assert [line.refuses(HOME), line.refuses(HOME)] == [None, "visitor"]
    at[0] += 86_400
    assert line.refuses(HOME) is None


def test_no_address_is_kept():
    line = door()
    line.refuses(HOME)
    assert HOME not in repr(vars(line))


def test_one_home_with_many_addresses_is_one_visitor():
    line = door(per_visitor=1)
    assert line.refuses("2001:db8:1:2::a") is None
    assert line.refuses("2001:db8:1:2:ffff::b") == "visitor"
    assert line.refuses("2001:db8:1:3::a") is None
    assert line.refuses(HOME) is None
    assert line.refuses(f"::ffff:{HOME}") == "visitor"


@pytest.mark.parametrize(
    ("header", "peer", "address"),
    [
        (None, "127.0.0.1", "127.0.0.1"),
        ("", "127.0.0.1", "127.0.0.1"),
        (HOME, "127.0.0.1", HOME),
        (f"1.2.3.4, {HOME}", "127.0.0.1", HOME),  # the visitor made the first one up
        (None, None, ""),
    ],
)
def test_the_address_is_the_one_our_own_proxy_saw(header, peer, address):
    assert visitor_address(header, peer) == address


def test_limits_come_from_the_settings():
    assert limits_from({}) is None
    assert limits_from({"CALLS_PER_VISITOR": "", "CALLS_PER_DAY": ""}) is None
    assert limits_from({"CALLS_PER_VISITOR": "3", "CALLS_PER_DAY": "40"}) == Limits(3, 40)


@pytest.mark.parametrize(
    "settings",
    [
        {"CALLS_PER_VISITOR": "3"},
        {"CALLS_PER_DAY": "40"},
        {"CALLS_PER_VISITOR": "three", "CALLS_PER_DAY": "40"},
        {"CALLS_PER_VISITOR": "0", "CALLS_PER_DAY": "40"},
        {"CALLS_PER_VISITOR": "-1", "CALLS_PER_DAY": "40"},
    ],
)
def test_a_limit_with_a_mistake_in_it_stops_the_start(settings):
    with pytest.raises(ValueError, match="CALLS_PER_"):
        limits_from(settings)


def test_a_call_ends_after_the_minutes_that_were_set():
    assert longest_call({}) is None
    assert longest_call({"CALL_MINUTES": "12"}) == 720
    with pytest.raises(ValueError, match="CALL_MINUTES must be a whole number above zero"):
        longest_call({"CALL_MINUTES": "a while"})
