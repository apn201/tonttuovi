# Notes

What broke and why, written as we go.

## 2026-12-14 - first code

- `reference/hal_echo_voice_detector.py` was not in the folder. The spike follows the patterns the spec quotes from it (Mic.record + isRecording polling, the mic/speaker swap with the 1500 ms ignore, `rgb.set_color`). Put the file in `reference/` and diff the spike against it before running.
- Spec inconsistency: 8 kHz with 1024-byte buffers is 512 samples (64 ms), not 1024. 5 ms sub-blocks at 8 kHz are 40 samples (6.1), not 80 (6.2 says 80, which is 16 kHz). The code uses 512 samples per buffer and 40-sample sub-blocks.
- Door unit written against the UIFlow2 M5GFX API from memory: `M5.Lcd.newCanvas`, `fillEllipse`, `fillTriangle`, `push(0, 0)`, `setBrightness`. `screen.py` tries three `newCanvas` signatures and falls back to drawing straight on the LCD, and prints which it got. First thing in phase 1: read that line.
- `door_sim.py` runs the real `door/*.py` on the PC with fake M5/machine/time. It passes: boot sends no servo pulse, every 5.1 command, ERR on bad input, slam from half open, PWM released after the 300 ms hold, CYCLE 3 releases 6 times, both watchdogs. It does not prove SPI frame rate, real servo or MicroPython heap.
- Matching: `partial_ratio` alone accepts "ken" and "send me" (both are pieces of the password, score 100 and ~86). Fixes: partial_ratio only when the utterance is longer than the password, and a cap below threshold when no word is close to "ken". "santa sent me", "sent me", "nobody sent me" score 74 against threshold 75. That margin is thin: watch it in `logs/attempts.csv`.
- Fuzzy matching on the variants list let "santa sent me" in through "can sent me" (78). Variants are exact hits only, as the spec says.
- faster-whisper with `device = "auto"` picked CUDA on this PC and died on a missing cublas64_12.dll. Config default is now `cpu`; the engine also falls back to CPU once if the GPU fails.
- Replay with Windows SAPI voices at 8 kHz, Whisper `base.en` on CPU: 3/3 "Ken sent me" accepted, 0/4 wrong phrases accepted, ~0.55 s per utterance after warm-up (first call 1.8 s, now paid at startup). TTS voices are not kids: the real gate is phase 4.

## 2026-12-14 - no face, sideways shutter

- Dropped the FACE scene (hat, nose, beard on door open). Juha: the slot and the eyes behind it are the whole act. `DOOR OPEN` / `DOOR CLOSE` now leave the screen alone: dark room, eyes in the band.
- The shutter slides sideways (out to the right) instead of up. Planks travel with it, leading edge has a dark line.
- For the Echo brain later: SECRET opens the door from IDLE with the slot shut. It should send `SLOT OPEN` too, or the open door shows a shut shutter.
