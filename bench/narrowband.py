"""What is left of a voice after a phone call.

A mobile call to a landline number: 300 to 3400 Hz, some noise from the room, a mobile codec and A-law, both at 8000
samples a second. The mobile codec is Opus at 12 kbit/s, because an encoder for AMR was not at hand. It is about as
good as AMR at 12.2 kbit/s, so a bad connection will be worse than this.
"""

from __future__ import annotations

import av
import numpy as np

NARROW = 8000
_OPUS_RATE = 48000
_FRAME = NARROW // 50
_OPUS_DELAY = 312  # samples at 48000 that the decoder puts in front
_A = 87.6
_LOUD = 350.0


def through_a_phone(samples: np.ndarray, rate: int, snr: float = 25.0) -> np.ndarray:
    """The same words as they arrive at the other end. `snr`: 25 is a quiet room, 10 a street."""
    voice = samples.astype(np.float64)
    loud = voice[np.abs(voice) > _LOUD]
    level = float(np.sqrt(np.mean(loud**2))) if len(loud) else 0.0
    noise = np.random.default_rng(1).normal(size=len(voice)) * level / 10 ** (snr / 20)
    narrow = _at(_band(voice + noise, rate), rate, NARROW)
    heard = _at(_alaw(_mobile(narrow)), NARROW, rate)
    return np.clip(np.pad(heard, (0, max(0, len(samples) - len(heard))))[: len(samples)], -32768, 32767).astype(np.int16)


def _band(samples: np.ndarray, rate: int, low: float = 300.0, high: float = 3400.0) -> np.ndarray:
    spectrum, hertz = np.fft.rfft(samples), np.fft.rfftfreq(len(samples), 1 / rate)
    keep = 1 / np.sqrt(1 + (low / np.maximum(hertz, 1.0)) ** 8) / np.sqrt(1 + (hertz / high) ** 24)
    return np.fft.irfft(spectrum * keep, len(samples))


def _at(samples: np.ndarray, rate: int, wanted: int) -> np.ndarray:
    """Only for sound without anything above half of the lower rate."""
    count = int(len(samples) * wanted / rate)
    spectrum = np.fft.rfft(samples)
    size = count // 2 + 1
    fitted = np.zeros(size, complex)
    fitted[: min(size, len(spectrum))] = spectrum[:size]
    return np.fft.irfft(fitted, count) * count / len(samples)


def _mobile(samples: np.ndarray) -> np.ndarray:
    encoder = av.CodecContext.create("libopus", "w")
    encoder.sample_rate, encoder.layout, encoder.format, encoder.bit_rate = NARROW, "mono", "s16", 12000
    encoder.options = {"application": "voip", "frame_duration": "20"}
    decoder = av.CodecContext.create("libopus", "r")
    decoder.sample_rate, decoder.layout = _OPUS_RATE, "mono"
    padded = np.clip(np.pad(samples, (0, 3 * _FRAME)), -32768, 32767).astype(np.int16)
    packets = []
    for number, start in enumerate(range(0, len(padded) - _FRAME + 1, _FRAME)):
        frame = av.AudioFrame.from_ndarray(padded[None, start : start + _FRAME], format="s16", layout="mono")
        frame.sample_rate, frame.pts = NARROW, number * _FRAME
        packets += encoder.encode(frame)
    packets += encoder.encode(None)
    decoded = [frame.to_ndarray() for packet in packets for frame in decoder.decode(packet)]
    sound = np.concatenate([d.reshape(-1) for d in decoded]).astype(np.float64)
    if decoded[0].dtype.kind == "f":
        sound *= 32768
    return _at(sound[_OPUS_DELAY:], _OPUS_RATE, NARROW)[: len(samples)]


def _alaw(samples: np.ndarray) -> np.ndarray:
    size, scale = np.abs(samples) / 32768, 1 + np.log(_A)
    small = size < 1 / _A
    pressed = np.where(small, _A * size / scale, (1 + np.log(np.maximum(_A * size, 1.0))) / scale)
    steps = np.round(np.minimum(pressed, 1.0) * 127) / 127
    opened = np.where(steps < 1 / scale, steps * scale / _A, np.exp(steps * scale - 1) / _A)
    return np.sign(samples) * opened * 32768
