"""Beep WAVs under the real clip names (spec 6.4), so the Echo firmware runs
before Juha records the real lines. Each clip has its own beep pattern, so you
can tell by ear which state the brain is in.

    py tools/make_placeholder_clips.py            # writes echo/res/*.wav
    py tools/make_placeholder_clips.py --force    # overwrite real recordings too

Copy to the Echo:
    mpremote connect COMx fs cp echo/res/mita.wav :/flash/res/audio/mita.wav   (etc.)
"""
import argparse
import math
import os
import struct
import wave

RATE = 8000
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "echo", "res")

# name: list of (freq Hz or 0 for silence, ms)
CLIPS = {
    "mita":    [(660, 120), (0, 60), (880, 220)],                    # "Mitä?" rising
    "who":     [(523, 120), (0, 50), (659, 120), (0, 50), (784, 200)],
    "again":   [(880, 90), (0, 60), (880, 90), (0, 60), (1046, 220)],
    "ok":      [(523, 150), (659, 150), (784, 150), (1046, 300)],    # fanfare
    "no":      [(392, 250), (0, 50), (262, 450)],                    # falling
    "goaway":  [(220, 150), (0, 60), (220, 150), (0, 60), (220, 300)],
    "notnow":  [(330, 200), (0, 80), (294, 200), (0, 80), (262, 300)],
    "secret":  [(784, 100), (988, 100), (1175, 100), (1568, 300)],
    "twobits": [("knock", 60), (0, 240), ("knock", 60)],
}


def tone(freq, ms, vol=0.35):
    n = int(RATE * ms / 1000)
    out = []
    for i in range(n):
        env = min(1.0, i / 80, (n - i) / 80)  # 10 ms fades: no clicks
        if freq == 0:
            v = 0.0
        elif freq == "knock":
            # short damped low thud
            t = i / RATE
            v = math.exp(-t * 60) * math.sin(2 * math.pi * 140 * t) * 1.6
            env = 1.0
        else:
            v = math.sin(2 * math.pi * freq * i / RATE)
        out.append(int(max(-1, min(1, v * vol * env)) * 32767))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    for name, pattern in CLIPS.items():
        path = os.path.join(OUT, name + ".wav")
        if os.path.exists(path) and not args.force:
            print("keep   ", path)
            continue
        samples = []
        for f, ms in pattern:
            samples += tone(f, ms)
        with wave.open(path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(struct.pack("<%dh" % len(samples), *samples))
        print("wrote  ", path, f"{len(samples) * 1000 // RATE} ms")


if __name__ == "__main__":
    main()
