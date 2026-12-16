"""Run the Echo's rhythm check (echo/rhythm.py) on WAV files on the PC.

    py tools/rhythm_test.py file.wav [...]     # any rate, mono or stereo, 16-bit
    py tools/rhythm_test.py --log tools/data/heard_tts_20261215.log

--log replays loudness curves the Echo printed ("env ..." lines, LOG_ENV).
"""
import os
import sys
import wave

import numpy as np
from scipy.signal import resample_poly

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "echo"))
import config as C  # noqa: E402
from rhythm import Rhythm  # noqa: E402


def load(path):
    with wave.open(path, "rb") as w:
        assert w.getsampwidth() == 2, "16-bit WAV only"
        a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(float)
        a = a.reshape(-1, w.getnchannels()).mean(axis=1)
        rate = w.getframerate()
    return resample_poly(a, C.RATE, rate) if rate != C.RATE else a


def check(samples, noise=40.0, peak=6000.0, seed=1):
    """Speech scaled to peak, 1 s of room noise before and after."""
    samples = samples * peak / max(1.0, np.abs(samples).max())
    pad = np.zeros(C.RATE)
    a = np.concatenate([pad, samples, pad])
    a = a + np.random.default_rng(seed).normal(0, noise, len(a))
    r = Rhythm()
    for i in range(0, len(a) - C.BLOCK, C.BLOCK):
        b = a[i:i + C.BLOCK]
        v = r.feed(float(b.std()))
        if v:
            return v, r
    return "silence", r


def replay(path):
    """[(label, verdict, beats, dur_ms)] for every env line in a log."""
    out, label = [], "?"
    for line in open(path):
        if line.startswith("###"):
            label = line[3:].strip()
        elif line.startswith("env "):
            env = [float(x) for x in line.split()[1:]]
            r = Rhythm()
            r.n = len(env)
            for i, v in enumerate(env):
                r.env[i] = v
            r.last_loud = max(i for i, v in enumerate(env) if v > C.LEVEL_MIN * C.END_PART)
            out.append((label, r._verdict(), r.beats, r.dur_ms))
    return out


if __name__ == "__main__":
    if sys.argv[1] == "--log":
        for label, v, beats, ms in replay(sys.argv[2]):
            print(f"{v:8} beats {beats}  {ms:5} ms  {label}")
        sys.exit()
    for p in sys.argv[1:]:
        v, r = check(load(p))
        print(f"{v:8} beats {r.beats}  {r.dur_ms:5} ms  {os.path.basename(p)}")
