"""Run a folder of WAVs through the STT engine and matcher, report accept/reject.

    py backend/tests/replay.py <folder> [--config backend/config.toml] [--engine whisper|vosk]

Expected verdict comes from the file name: a name containing "_1" or "yes" (or
inside a folder named yes/) should be accepted; "_0", "no" (or folder no/)
rejected. Files from logs/audio/<time>_<session>_<match>.wav already follow
this. Both engines must pass the same WAV set (spec 7.2).
"""
import argparse
import os
import sys
import time
import wave

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

from match import Matcher  # noqa: E402
from server import load_config  # noqa: E402
from stt.factory import make_engine  # noqa: E402


def expected(path):
    parts = path.replace("\\", "/").lower().split("/")
    if "yes" in parts[:-1]:
        return True
    if "no" in parts[:-1]:
        return False
    stem = os.path.splitext(parts[-1])[0]
    if stem.endswith("_1") or "yes" in stem:
        return True
    if stem.endswith("_0") or "no" in stem.split("_"):
        return False
    return None


def read_wav(path):
    with wave.open(path, "rb") as w:
        if w.getsampwidth() != 2:
            raise ValueError("need 16-bit")
        pcm = w.readframes(w.getnframes())
        rate = w.getframerate()
        if w.getnchannels() == 2:
            import numpy as np
            a = np.frombuffer(pcm, dtype="<i2").reshape(-1, 2).mean(axis=1).astype("<i2")
            pcm = a.tobytes()
    return pcm, rate


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--config", default=os.path.join(HERE, "config.toml"))
    ap.add_argument("--engine")
    args = ap.parse_args()
    cfg = load_config(args.config)
    if args.engine:
        cfg.setdefault("stt", {})["engine"] = args.engine
    m = cfg.get("match", {})
    matcher = Matcher(m.get("passwords", []), m.get("variants", []), int(m.get("threshold", 75)))
    engine = make_engine(cfg.get("stt", {}), m)

    files = sorted(os.path.join(dp, f) for dp, _, fs in os.walk(args.folder)
                   for f in fs if f.lower().endswith(".wav"))
    tp = tn = fp = fn = unk = 0
    times = []
    for f in files:
        pcm, rate = read_wav(f)
        t0 = time.perf_counter()
        text = engine.transcribe(pcm, rate)
        ms = (time.perf_counter() - t0) * 1000
        times.append(ms)
        ok, score = matcher.check(text)
        want = expected(f)
        if want is None:
            unk += 1
            tag = "?  "
        elif ok and want:
            tp += 1
            tag = "ok "
        elif not ok and not want:
            tn += 1
            tag = "ok "
        elif ok:
            fp += 1
            tag = "FP "
        else:
            fn += 1
            tag = "FN "
        print(f"{tag} {score:3d} {'accept' if ok else 'reject'} {ms:6.0f} ms  {text!r:40}  {os.path.relpath(f, args.folder)}")
    n_yes, n_no = tp + fn, tn + fp
    print()
    print(f"engine {engine.name}: {len(files)} files")
    if n_yes:
        print(f"  accepted {tp}/{n_yes} that should pass ({100 * tp / n_yes:.0f} %)")
    if n_no:
        print(f"  accepted {fp}/{n_no} that should fail")
    if unk:
        print(f"  {unk} files with no expected verdict in the name")
    if times:
        times.sort()
        print(f"  STT median {times[len(times) // 2]:.0f} ms, max {times[-1]:.0f} ms")
    return 0 if fp == 0 and fn == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
