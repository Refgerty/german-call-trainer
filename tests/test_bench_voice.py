"""The speech service sometimes sends next to nothing. A measurement must not take that for a sentence."""

import asyncio

import numpy as np
import pytest

pytest.importorskip("livekit.agents")

from bench import phone

TEXT = "Mein Name ist Anna Novak."
WHOLE, BROKEN = np.ones(phone.RATE * 2, np.int16), np.ones(phone.RATE // 6, np.int16)


def _service(monkeypatch, tmp_path, *answers):
    left = list(answers)

    async def synthesised(*_):
        return left.pop(0)

    monkeypatch.setattr(phone, "_KEPT", tmp_path / "voices")
    monkeypatch.setattr(phone, "_synthesised", synthesised)
    return left


def _spoken():
    return asyncio.run(phone.spoken(None, "key", "voice", TEXT))


def test_a_broken_clip_is_ordered_again_and_only_the_whole_one_is_kept(monkeypatch, tmp_path):
    left = _service(monkeypatch, tmp_path, BROKEN, WHOLE)
    assert len(_spoken()) == len(_spoken()) == len(WHOLE)
    assert left == []


def test_a_broken_clip_from_before_is_not_used(monkeypatch, tmp_path):
    _service(monkeypatch, tmp_path, WHOLE)
    _spoken()
    kept = next((tmp_path / "voices").iterdir())
    np.save(kept, BROKEN)
    _service(monkeypatch, tmp_path, WHOLE)
    assert len(_spoken()) == len(WHOLE)


def test_a_service_that_stays_silent_is_an_error(monkeypatch, tmp_path):
    _service(monkeypatch, tmp_path, BROKEN, BROKEN, BROKEN)
    with pytest.raises(RuntimeError, match="Anna Novak"):
        _spoken()
