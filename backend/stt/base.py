"""STT engine interface (spec 7.2)."""
import numpy as np


class Engine:
    name = "base"

    def transcribe(self, pcm: bytes, rate: int) -> str:
        raise NotImplementedError


def pcm_to_float(pcm: bytes) -> "np.ndarray":
    return np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0


def resample(x: "np.ndarray", rate: int, target: int) -> "np.ndarray":
    if rate == target:
        return x
    try:
        from scipy.signal import resample_poly
        from math import gcd
        g = gcd(rate, target)
        return resample_poly(x, target // g, rate // g).astype(np.float32)
    except ImportError:
        n = int(round(len(x) * target / rate))
        return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)


class FakeEngine(Engine):
    """Returns a fixed text. For tests and for running the Echo without an STT engine."""
    name = "fake"

    def __init__(self, text="ken sent me", **_):
        self.text = text

    def transcribe(self, pcm, rate):
        return self.text
