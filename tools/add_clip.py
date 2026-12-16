"""Turn a recording into an Echo clip: mono, 8 kHz, 16-bit, silence trimmed, loud.

    py tools/add_clip.py "recording.wav" password     # -> echo/res/password.wav
    py tools/deploy.py echo COM13 --only password.wav

Reads WAV directly. Phone formats (m4a, mp3) need ffmpeg on the PATH.
"""
import os
import shutil
import subprocess
import sys
import tempfile

import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly

RATE = 8000
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    src, name = sys.argv[1:]
    with tempfile.TemporaryDirectory() as d:
        if not src.lower().endswith(".wav"):
            if not shutil.which("ffmpeg"):
                sys.exit("not a WAV, and ffmpeg is not installed: export the recording as WAV")
            tmp = os.path.join(d, "a.wav")
            subprocess.run(["ffmpeg", "-loglevel", "error", "-i", src, "-c:a", "pcm_s16le", tmp], check=True)
            src = tmp
        rate, a = wavfile.read(src)
    if a.dtype == np.uint8:
        a = a.astype(float) - 128
    a = a.astype(float)
    if a.ndim > 1:
        a = a.mean(axis=1)
    a = resample_poly(a, RATE, rate)
    a -= a.mean()
    loud = np.where(np.abs(a) > np.abs(a).max() * 0.04)[0]
    if not len(loud):
        sys.exit("the recording is silent")
    a = a[max(0, loud[0] - RATE // 20):loud[-1] + RATE // 8]
    a *= 29000 / np.abs(a).max()
    out = os.path.join(ROOT, "echo", "res", name + ".wav")
    wavfile.write(out, RATE, a.astype(np.int16))
    print(f"{out}  {len(a) / RATE:.2f} s")


if __name__ == "__main__":
    main()
