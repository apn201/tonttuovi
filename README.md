# Ken Sent Me

A Finnish tonttuovi (elf door) on the wall. Knock and a slot opens. Two grumpy elf eyes look at you. "Mitä?" Say the password, "Ken sent me", and the door opens. Say anything else and the slot slams shut.

Entry for element14 Hack the Holidays 2026. Full brief: [ken-sent-me-spec.md](ken-sent-me-spec.md). Hardware and lessons from [Nobody Home](https://github.com/apn201/nobody_home).

Status, 2026-12-14: phase 0 spike and phase 1 door unit written, not yet run on hardware. Door logic passes in the PC simulator. Backend runs with faster-whisper and passes its tests. Echo firmware (phase 2+) waits for the phase 0 result: MicroPython or C++.

## Layout

| Folder | What |
|-|-|
| `door/` | AtomS3R, UIFlow2 MicroPython: slot shutter and eyes, servo, line protocol |
| `spike/` | Phase 0: Echo mic + TCP spike and its PC receiver |
| `echo/` | Atom Echo: secrets template, voice clips (`res/`). Firmware after phase 0 |
| `backend/` | STT server: faster-whisper (PC) or Vosk (Pi 3), fuzzy match |
| `tools/` | `door_cli.py`, `door_sim.py`, `make_placeholder_clips.py` |
| `reference/` | Put `hal_echo_voice_detector.py` here (missing) |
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

S3R on the PC's USB, nothing on the servo horn.

```
mpremote connect COM5 fs cp door\config.py door\link.py door\motion.py door\screen.py door\main.py :
mpremote connect COM5 reset
py tools\door_cli.py COM5
```

Type commands: `PING`, `SLOT OPEN`, `EYES HAPPY`, `DOOR OPEN`, `SLOT SLAM`, ... (spec 5.1). For the load test on the wall charger: `CYCLE 50` from the CLI first, or the S3R button's local test cycle.

Files go to the root of the filesystem, `/flash` on UIFlow2. If UIFlow2 runs its own `main.py` from elsewhere, check with `mpremote connect COM5 fs ls :` and copy to the folder that holds the existing `main.py`. Never open these files in the Blockly editor: it overwrites them.

Check the frames without hardware:

```
py tools\door_sim.py --check
```

It runs `door/*.py` against fake M5/machine modules, checks the software side of gate 5.5 and writes `sim_out/contact.png`.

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
