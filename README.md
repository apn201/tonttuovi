# Elf Club: a tonttuovi with a bouncer

A tonttuovi (nissedør, elf door) that is not static. Knock and a hatch opens. Suspicious eyes look at you and a voice asks "What's the password?" Say "Elf sent me" and the door opens for a moment. Wrong answer and the hatch slams shut.

![Elf Club door](docs/element14/img/01-door-front.jpg)

Two M5Stack boards on MicroPython (UIFlow2): AtomS3R for the eyes and the knock, Atom Echo for the voice, the microphone and the servo. They talk by ESP-NOW. No router needed.

It does not know the words, it only checks the rhythm: 2 to 4 beats in 0.45 to 1.8 seconds. So "Ken sent me" works too. The speech recognition backend in `backend/` is from an earlier version and the Echo does not use it yet.

Entry for element14 Hack the Holidays 2026. Most of the code was written with Claude Code. The original brief is [ken-sent-me-spec.md](ken-sent-me-spec.md), the project has changed since. Servo driver and lessons from [Nobody Home](https://github.com/apn201/nobody_home).

Status, 2026-12-16: works on the hardware. To build one, start from [Echo + door, wireless](#echo--door-wireless-current-state).

STL files: https://www.printables.com/model/1960903/

## Wiring

![Wiring](docs/element14/img/07-wiring.png)

![One visit as messages](docs/element14/img/08-sequence.png)

## Layout

| Folder | What |
|-|-|
| `door/` | AtomS3R, UIFlow2 MicroPython: slot shutter and eyes, servo, line protocol |
| `spike/` | Phase 0: Echo mic + TCP spike and its PC receiver |
| `echo/` | Atom Echo, UIFlow2 MicroPython: plays the prompt, listens, rhythm check, voice clips (`res/`) |
| `backend/` | STT server: faster-whisper (PC) or Vosk (Pi 3), fuzzy match |
| `tools/` | `door_cli.py`, `door_log.py`, `door_sim.py`, `make_placeholder_clips.py` |
| `reference/` | `hal_echo_voice_detector.py`, what the Echo ran before |
| `backup/` | Flash images of the Atoms. Not in git: they hold Wi-Fi passwords |
| `docs/NOTES.md` | What broke and why |

## One-time setup (Windows)

```
py -m pip install --user mpremote pyserial rapidfuzz numpy scipy faster-whisper pillow pytest
```

Flash UIFlow2 on both Atoms with M5Burner (AtomS3R and Atom Echo images).

## Phase 0: Echo spike

```
copy echo\secrets.example.py echo\secrets.py
```

Fill in Wi-Fi and `PC_IP`. Unplug the Echo's red 5V wire if it is fed from the S3R (spec 1.2.3), then plug its USB.

```
py tools\make_placeholder_clips.py
mpremote connect COM7 fs cp echo\secrets.py :secrets.py
mpremote connect COM7 fs mkdir /flash/res + fs mkdir /flash/res/audio
mpremote connect COM7 fs cp echo\res\mita.wav :/flash/res/audio/mita.wav
py spike\spike_rx.py
```

In a second window:

```
mpremote connect COM7 run spike\echo_mic_spike.py
```

10 minutes of streaming, then the clip, then 2 minutes for the knock test (20 double knocks). `spike_rx.py` prints PASS/FAIL per criterion and writes a CSV, WAV, plot and report to `logs/spike/`.

## Phase 1: door unit

S3R on the PC's USB, the servo (Fitec FS90) on the Grove port (signal G2), nothing on the horn. UIFlow2 v1.27 enumerates as its own COM port (COM12 here), not the one esptool sees in download mode.

```
py -m mpremote connect COM12 cp door\config.py door\knock.py door\link.py door\motion.py door\screen.py :/flash/ + cp door\main.py :/flash/main.py
py -m mpremote connect COM12 exec "import esp32; n=esp32.NVS('uiflow'); n.set_u8('boot_option',0); n.commit()"
py -m mpremote connect COM12 reset
py tools\door_cli.py COM12
```

`boot_option` 0 makes UIFlow2 skip its startup menu and network setup and run `main.py` straight away. Type commands: `PING`, `SLOT OPEN`, `EYES LOOK L`, `DOOR OPEN`, `SLOT SLAM`, ... (spec 5.1). For the load test on the wall charger: `CYCLE 50` from the CLI. Never open these files in the Blockly editor: it overwrites them.

### Standalone demo (no Echo yet)

While no Echo is talking on the UART, the door unit runs a demo on its own (`DEMO = True` in `config.py`):

1. Knock twice on the table or the door. The IMU hears it, the slot opens, the elf squints and "says" Mitä?
2. Press the S3R button within 6 s: that is the correct password. Happy eyes, the door swings open, holds 4 s, closes, the slot shuts.
3. No press: the slot slams shut.

Each knock group is reported as `KNOCK n` on USB and UART. Watch the hits and their size in g with `py tools\door_log.py COM12 180`, then tune `KNOCK_THRESH_G` (rest noise on the bench is under 0.011 g).

Check the frames without hardware:

```
py tools\door_sim.py --check
```

It runs `door/*.py` against fake M5/machine modules, checks the software side of gate 5.5 and writes `sim_out/contact.png`.

## Echo + door, wireless (current state)

Both Atoms run on their own USB power and talk over ESP-NOW: no router, no pairing. The door reports knocks, the Echo decides.

```
py tools\deploy.py echo COM13
py tools\deploy.py door COM12
```

1. Knock twice on the door unit (or press the Echo's button). The slot opens, the Echo plays `password.wav`.
2. Say "Elf sent me" when the LED turns white. For now only the rhythm counts: 2-4 beats in 0.45-1.8 s.
3. Right rhythm: the slot shuts, then the door opens for 4 s. Wrong: slam. Silence for 6 s: the slot closes.

The servo works on either unit: both drive it, G2 on the S3R, G26 on the Echo (same place in the Grove plug). Plan: on the Echo, so the unit that checks the password also opens the door, and the S3R only shows the eyes. Pull the USB power before moving the plug, a 1000 uF capacitor at the servo is optional. An LED on the Echo's G21 plays a light show on the right password (`echo/lights.py`).

Echo logic without hardware: `py tools\echo_sim.py`. What the Echo heard is also printed on the door unit's USB, as `echo: heard ...`.

Echo LED: blue = door found, purple = no door, amber = talking, white = listening, green / red = verdict. Without the Echo the door falls back to the demo above after 15 s.

Own recording for the prompt (the one in `res/` is a synthesized placeholder):

```
py tools\add_clip.py "recording.wav" password
py tools\deploy.py echo COM13 --only password.wav
```

Tuning: the Echo prints `heard: ...` and the loudness curve on USB. Save that as a log and replay it with `py tools\rhythm_test.py --log <file>` after changing `echo/config.py`.

Back to the HAL sounds: `py -m esptool --port COM13 --baud 1500000 write-flash 0 backup\atom_echo_original_4MB.bin`

## Backend

```
copy backend\config.example.toml backend\config.toml
py backend\server.py --config backend\config.toml
```

Set the same token in `backend/config.toml` and `echo/secrets.py`. Allow Python on private networks in Windows Firewall. The first start downloads the Whisper `small` model (about 500 MB).

Tests and replay:

```
py -m pytest backend\tests
py backend\tests\replay.py <folder of WAVs> --config backend\config.toml
```

`replay.py` reads the expected verdict from the path: a `yes/` or `no/` folder, or a name ending `_1` / `_0` (the format `save_audio` writes).

## Licence

GPL-2.0, like Nobody Home.
