# Ken Sent Me - build spec

Entry for element14 Hack the Holidays 2026. Deadline 23:59 UK time, Tuesday 12 January 2027.

A Finnish tonttuovi (elf door) on the wall. Knock and a slot opens. Two grumpy elf eyes look at you. "Mitä?" Say the password, "Ken sent me", and the door opens. Say anything else and the slot slams shut.

"Ken sent me" is the password to the back room at Lefty's in Leisure Suit Larry (1987).

This document is the brief for the firmware on two Atoms and the STT backend. Hardware is Nobody Home (https://github.com/apn201/nobody_home) plus an Atom Echo. Reuse that repo's toolchain, servo driver and lessons. Wiring: `docs/wiring.svg`.

---

## 1. Hardware

| Part | Role |
|-|-|
| M5Stack AtomS3R | Door unit and 5V hub. Powered by USB-C, feeds the servo and the Echo. 128x128 screen behind the door slot, door servo. No Wi-Fi. |
| M5Stack Atom Echo | Brain. Knock detection, voice clips, mic streaming, state machine. Only networked device. |
| SG90 micro servo | Opens the door. Same part and driver as Nobody Home. |
| 1000 uF 10V+ electrolytic | At the servo. Not optional: the door is a load. |
| 5V 2.4A USB wall charger + USB-C cable | Into the S3R. The only power input. |
| Grove-to-Dupont cables x2, short Dupont jumpers | |
| Backend | PC (faster-whisper) for development, Pi 3 (Vosk) for the demo. |
| 3D-printed tonttuovi, frame, back box | Mechanics, not code. |

### 1.1 Pins

AtomS3R (door unit):

| Pin | Use | Notes |
|-|-|-|
| Grove G2 | Door servo signal | Proven in Nobody Home (`SERVO_PIN 2`) |
| Grove G1 | Spare | Treat-drawer servo later |
| Grove 5V / GND | Servo power (red, brown) | As in Nobody Home |
| Header 5V / GND | Power out to the Echo | Short wires |
| Header G5 | UART RX (from Echo G26) | Bottom header. Check silkscreen for the physical position |
| Header G6 | UART TX (to Echo G32) | |
| Internal, do not use | G0, G45 (I2C), G14, G15, G21, G42, G48 (display), G41 (button), G47 (IR) | |

Atom Echo:

| Pin | Use | Notes |
|-|-|-|
| Grove G26 | UART TX -> S3R G5 | |
| Grove G32 | UART RX <- S3R G6 | |
| Grove 5V / GND | Power in, from S3R header 5V / GND | |
| Internal | Speaker NS4168: DATA G22, BCLK G19, LRCK G33. Mic SPM1423 PDM: CLK G33, DATA G23. LED SK6812 G27. Button G39 | G33 is shared: mic and speaker cannot run at the same time |

### 1.2 Power rules

1. The S3R's USB-C is the only power input. Everything else hangs off its 5V: servo on the Grove port (as in Nobody Home), Echo on the header 5V/GND.
2. Budget: servo moving 150-250 mA (stall ~650 mA), Echo Wi-Fi TX peaks ~300 mA, speaker peaks ~300 mA, S3R ~150 mA. Worst case about 1.2 A, all through the S3R's USB input. Use a 2.4 A wall charger. A PC port is for flashing only: no servo moves on it.
3. Never plug the Echo's own USB-C while it is fed from the S3R. Atom USB 5V and Grove 5V are the same net, so two sources fight. To flash the Echo: pull its red 5V wire, then plug USB. Flashing the S3R over its own USB is fine, it is the power input anyway.
4. 1000 uF at the servo, minus leg to GND.
5. Short, thick 5V/GND wires from the S3R header to the Echo. The Echo browns out first if they are thin and long.
6. Grove cable colours lie (Nobody Home NOTES, 2026-10-21: two wires had to be swapped before the servo moved). Confirm G1/G2 and G26/G32 with a multimeter.

### 1.3 Mechanics (for context, not code)

- The S3R is fixed in the back box, screen facing out, directly behind the door.
- The door has a slot cutout aligned with a horizontal band of the screen (`SLOT_Y0`..`SLOT_Y1`, see 5.3). Door shut: only that band is visible. Door open: the whole screen is visible.
- The servo swings the door via a horn and pushrod inside the box.
- The Echo is mounted against the door frame, so knocks reach the mic through the body as well as the air.

---

## 2. Architecture

```
 [Atom Echo]  --- Wi-Fi, plain TCP --->  [Backend: STT + match]
  knock detect (local)                    returns verdict JSON
  state machine
  voice clips (LittleFS)
      |
      | UART 115200, ASCII lines
      v
 [AtomS3R]
  screen: slot shutter, eyes, face
  door servo
```

Principles:

- The Echo decides. The S3R is a dumb display and servo driver. All timing logic lives in one place.
- Knocks are detected on the Echo. No backend needed to wake up.
- The backend only turns audio into text and a yes/no. It never drives the door.
- Backend down is a normal state, not a crash. The elf says "not now" and the slot closes. The secret knock (phase 6) still opens the door offline.
- The S3R has no Wi-Fi. Fewer radios, fewer brownouts, nothing to configure.

---

## 3. Toolchain

MicroPython on UIFlow2 firmware where it can carry the job. Nobody Home needed C++ only because UIFlow2 does not expose the ESP-IDF CSI callback. Nothing here needs CSI.

Door unit (AtomS3R): UIFlow2 MicroPython. Settled.

- Flash the UIFlow2 firmware for AtomS3R with M5Burner. Same device and firmware family as Micro_Arcade.
- Code is plain `.py` files, written by hand (by Claude Code), not Blockly. Deploy with `mpremote` (`mpremote connect COMx fs cp door/*.py :`), run `main.py` from `/flash`. Once a file is hand-written, never open it in the Blockly editor again: it will be overwritten.
- `import M5`, `from M5 import *`, `M5.begin()`, `M5.update()` every loop. Display via `M5.Lcd` (or `Widgets`), button `BtnA`.
- Double buffering: use a canvas from `M5.Lcd.newCanvas()` if this firmware has it (check in phase 1, first thing), push once per frame. If not, redraw only the slot band and eye rectangles that changed.
- Servo: `machine.PWM(Pin(2), freq=50)`, `duty_ns()` for the pulse. `deinit()` after the hold, then drive the pin low. Same behaviour as Nobody Home `motion.cpp`.
- UART: `machine.UART(1, baudrate=115200, tx=6, rx=5)`, non-blocking reads, line assembly in Python.
- Do not touch the Grove port as I2C. The servo lives on it.

Echo: MicroPython, unless the phase 0 spike fails. Otherwise C++.

What is already proven, by Juha's earlier HAL voice detector on this same Atom Echo (`reference/hal_echo_voice_detector.py`, read it first):

- UIFlow2 runs on the Atom Echo with `Mic` and `Speaker` from `M5`.
- `Mic.record(buf, 8000, False)` + polling `Mic.isRecording()` works. A pure-Python RMS over a 2048-byte chunk (1024 samples) keeps up at 8 kHz.
- `Speaker.playWavFile("/flash/res/audio/<n>.wav")` works, volume around 40 %.
- The mic/speaker swap that works: `Mic.end()`, sleep 100 ms, `Speaker.end()`, sleep 50 ms, `Speaker.begin()`, play, wait `Speaker.isPlaying()`, `Speaker.end()`, sleep 100 ms, `Mic.begin()`, then ignore the mic for 1500 ms (pop, room echo). Keep this sequence.
- `from hardware import RGB`, `rgb.set_color(0, 0xRRGGBB)` drives the Echo's LED.

What that code does not prove, and the spike must:

- Gapless capture. It records a chunk, then stops to compute and print, and the mic is deaf meanwhile. A knock lasts 20-50 ms and can fall into that gap. Fix: keep two or three preallocated buffers queued with back-to-back `Mic.record()` calls (`isRecording()` returns how many are queued in M5Unified), process the finished one while the next records.
- Streaming PCM over TCP at the same time.
- Heap: it allocates a new `bytearray` every chunk. Here every buffer is allocated once at boot.

Sample rate: 8 kHz, same as the proven code. Knocks and speech both survive it, it halves the CPU work, and the backend resamples for the STT engine. Move to 16 kHz only if the spike shows plenty of headroom.

- Pure-Python sample loops are fine at 8 kHz on 1024-sample chunks (proven). If the sub-block energies for the knock detector push it over, use `@micropython.viper` for that one loop.
- Fallback: PlatformIO + Arduino, board `m5stack-atom`, M5Unified for mic/speaker/LED (it handles the shared G33: `M5.Mic.end()` before `M5.Speaker.begin()`), raw `WiFiClient` for the TCP link, LittleFS for clips. Toolchain as Nobody Home (pioarduino, PowerShell not Git Bash).
- The UART text protocol (5.1) is the boundary, so the door unit does not care which language the Echo is in.

Backend: Python 3.11+, `rapidfuzz`, `numpy`, plus one STT engine: `faster-whisper` (PC) or `vosk` (Pi 3).

Secrets (SSID, password, backend host, port, token): `secrets.py` (MicroPython) or `secrets.h` (C++), gitignored.

---

## 4. Repository layout

New repo `ken_sent_me`, GPL-2.0 like Nobody Home.

```
door/                 AtomS3R, UIFlow2 MicroPython
  main.py             setup, main loop (~30 Hz tick)
  config.py           pins, slot band, colours, timings
  link.py             UART line protocol, also reads the same commands from the USB REPL stdin
  screen.py           shutter, eyes, face, animations
  motion.py           servo: smoothstep easing, attach only while moving, hold, release
echo/                 Atom Echo: MicroPython if phase 0 passes
  main.py
  config.py
  secrets.example.py
  knock.py            knock detector on the mic stream
  vad.py              end-of-speech detection for the password
  voice.py            WAV clip playback
  net.py              Wi-Fi, socket, reconnect
  door.py             UART client to the door unit
  brain.py            state machine
  telemetry.py        UDP debug stream (mic levels, knock events, states)
  res/                WAV clips, copied to /flash/res/audio
echo_cpp/             fallback, only if phase 0 fails: same modules as .cpp/.h, PlatformIO
spike/
  echo_mic_spike.py   phase 0 test, on the Echo
  spike_rx.py         phase 0 receiver, on the PC
reference/
  hal_echo_voice_detector.py  Juha's earlier UIFlow2 Echo project: proven mic/speaker patterns
backend/
  server.py           asyncio TCP server, framing as 6.5
  stt/base.py         engine interface
  stt/whisper_engine.py
  stt/vosk_engine.py
  match.py            normalise + fuzzy match against the password list
  config.example.toml
  tests/test_match.py
  tests/replay.py     run a folder of WAVs through engine + match, report accept/reject
tools/
  mic_scope.py        live view of Echo mic level, knock threshold, knock events (UDP)
  door_cli.py         send door commands over USB serial for testing
  make_placeholder_clips.py  beep WAVs so firmware runs before real recordings
docs/
  wiring.svg / wiring.png / gen_wiring.py
  NOTES.md            what broke and why, written as we go
README.md
```

---

## 5. Door unit (AtomS3R)

### 5.1 Link protocol

UART1 on G5 (RX) / G6 (TX), 115200 8N1. ASCII, one command per line, `\n` terminated, max 64 chars. The same parser also reads USB serial, so the door can be driven from a PC with `tools/door_cli.py` before the Echo exists.

Echo -> door:

| Command | Effect |
|-|-|
| `PING` | Reply `PONG` |
| `SLOT OPEN` | Shutter slides open (~250 ms), eyes fade in, look around once |
| `SLOT CLOSE` | Shutter slides shut slowly (~800 ms) |
| `SLOT SLAM` | Shutter shut in ~60 ms, 2 px screen shake |
| `EYES <mode>` | `IDLE`, `LOOK L`, `LOOK R`, `LOOK C`, `SQUINT`, `HAPPY`, `SHOCK`, `SLEEPY`. Persistent until changed |
| `BLINK` | One blink |
| `TALK <ms>` | Eyelids twitch / bounce for `ms`, used while a clip plays |
| `DOOR OPEN` | Servo eases to `DOOR_OPEN_DEG`. Screen switches to `FACE` scene |
| `DOOR CLOSE` | Servo eases to `DOOR_SHUT_DEG`. Screen back to slot scene |
| `DOOR RATTLE` | Two short jerks of the servo (+-`RATTLE_DEG`), the elf knocking back |
| `SLEEP` | Shutter shut, screen backlight off |
| `MSG <text>` | Debug text on screen for 2 s |
| `CYCLE <n>` | Debug: door open/close n times, for the load test |

Door -> Echo:

| Line | Meaning |
|-|-|
| `READY` | Sent on boot and every 5 s until the first `PING` |
| `PONG` | |
| `DONE <command word>` | An animation or move finished, e.g. `DONE SLOT`, `DONE DOOR` |
| `ERR <reason>` | Unknown command, bad argument |
| `BTN` | S3R button pressed (manual reset / test) |

Unknown commands reply `ERR` and do nothing. A new command interrupts the running animation of the same kind (a `SLOT SLAM` during `SLOT OPEN` slams from wherever the shutter is).

Safety watchdogs on the door unit, independent of the Echo:

- No line from the Echo for `LINK_TIMEOUT_MS` (60 s) while the slot or door is open: close both slowly.
- Door open longer than `DOOR_MAX_OPEN_MS` (30 s): close it.
- Boot never moves the servo. On boot it assumes the door is shut (`DOOR_SHUT_DEG`) and sends no pulses until the first move, same rule as Nobody Home.

### 5.2 Servo

Port Nobody Home `motion.cpp` behaviour to `motion.py`: 50 Hz, 500-2500 us for 0-180 deg, smoothstep easing, PWM attached only while moving, hold the last pulse 300 ms, then `deinit()` and pin low. No hum at rest. Easing is stepped from the main loop tick, never with blocking sleeps.

```python
SERVO_PIN = 2
DOOR_SHUT_DEG = 20        # set after mounting
DOOR_OPEN_DEG = 110       # set after mounting
DOOR_OPEN_MS_PER_DEG = 8  # ~0.7 s open
DOOR_CLOSE_MS_PER_DEG = 14
RATTLE_DEG = 4
SERVO_MIN_DEG = 5
SERVO_MAX_DEG = 175
```

### 5.3 Screen

128x128, drawn into a full-screen canvas (see 3) and pushed at up to 30 fps while animating, nothing pushed while static. If MicroPython cannot hold 20 fps, simplify shapes before anything else.

Slot band: the rows visible through the door cutout.

```python
SLOT_Y0 = 44              # measure after the door is printed
SLOT_Y1 = 84
DOOR_RGB = 0x8B4513       # match the painted door
INSIDE_RGB = 0x0A0604     # dark room behind the slot
```

Scenes:

1. SLOT (door shut). Outside the band: black (it is behind the door anyway). Inside the band: a shutter in `DOOR_RGB` with a few darker plank lines. Opening slides it up and out of the band. Behind it: `INSIDE_RGB` with the eyes.
2. EYES. Two eyes centred in the band. Each eye is a white ellipse (about 22x18 px) with a dark pupil (8 px) that moves for `LOOK`. Eyelids are `INSIDE_RGB` shapes drawn over the eye from the top and bottom, so `SQUINT`, `SLEEPY`, `HAPPY` (bottom lid curved up) and `BLINK` are lid positions. Idle: blink every 3-7 s at random, small pupil drift.
3. FACE (door open). The whole screen. The same eyes at the same screen position, plus the rest of the tonttu: red pointed hat at the top, nose, white beard filling the bottom half. The eyes must not jump when the scene changes: they stay where they were in the slot band.

Style: flat shapes, no bitmaps needed. If it looks too clean, add a 1 px dark outline. Everything readable from 1.5 m.

### 5.4 Button

Short press: `BTN` to the Echo, and a local test cycle when the Echo is not connected (slot open, look around, slot close). Long press 3 s: close door and slot, reset.

### 5.5 Gate (door unit)

Two bench setups, because the S3R's USB-C is both power and serial:

- Commands: S3R on the PC's USB port, servo with nothing on the horn. `tools/door_cli.py` sends commands over USB serial.
- Load: S3R on the 2.4 A wall charger, door mounted. The S3R button's local test cycle drives it (5.4), plus a `CYCLE <n>` debug command run beforehand that repeats open/close n times on its own.

Pass when:

- every command in 5.1 does what the table says,
- 50 cycles of `DOOR OPEN` / `DOOR CLOSE` with no S3R reset and no hum at rest (on the wall charger; repeat in phase 3 with the Echo connected and Wi-Fi on),
- `SLOT SLAM` interrupts `SLOT OPEN` cleanly,
- boot moves nothing.

---

## 6. Echo

### 6.1 Audio

8 kHz (see 3), 16-bit, mono, via `Mic`. Queued 1024-byte buffers (64 ms), processed as 5 ms sub-blocks (40 samples) for the knock detector and 10 ms blocks (80 samples) for the VAD. The mic runs all the time except while a clip plays. Mic and speaker share G33: use the proven swap sequence from section 3, including the 1500 ms ignore window after playback.

### 6.2 Knock detector (local, no backend)

Knocks are short broadband transients. Speech is sustained. Work on 5 ms sub-blocks (80 samples).

1. High-pass, first order, ~300 Hz, to drop rumble and most voice fundamentals.
2. Sub-block energy `e` = mean of squares.
3. Noise floor `f`: slow EMA of `e` (time constant ~2 s), updated only when not inside a knock.
4. Onset: `e > f * KNOCK_RATIO` and `e > e_prev * KNOCK_RISE` and `e > KNOCK_ABS_MIN`.
5. Confirm it as a knock only if the energy falls below `e_peak * 0.25` within `KNOCK_DECAY_MS`. Sustained sound is not a knock.
6. Dead time `KNOCK_DEAD_MS` after each onset (ringing).
7. Grouping: knocks with inter-onset gaps of `KNOCK_GAP_MIN_MS`..`KNOCK_GAP_MAX_MS` form a sequence. The sequence ends after `KNOCK_END_MS` without a knock. Store the onset times.
8. A sequence of `KNOCK_MIN_COUNT` or more knocks is a KNOCK event, passed to the brain with its onset times.

```python
KNOCK_RATIO = 10.0
KNOCK_RISE = 4.0
KNOCK_ABS_MIN = 2.0e5     # tune with mic_scope
KNOCK_DECAY_MS = 40
KNOCK_DEAD_MS = 80
KNOCK_GAP_MIN_MS = 100
KNOCK_GAP_MAX_MS = 900
KNOCK_END_MS = 1000
KNOCK_MIN_COUNT = 2
```

Constants live in `config.py` (or `config.h`). The audio read path never logs, allocates or blocks. In MicroPython: preallocate every buffer at boot, use `memoryview`, no list or string building per block, `gc.collect()` only in IDLE between sequences.

Secret knock (phase 6): "shave and a haircut" is 5 knocks, quarter, eighth, eighth, quarter, quarter, so the onset gaps are about 2:1:1:2. Match by normalising the gaps to the sequence's total length and comparing to a template with tolerance `SECRET_TOL` (0.25). The template lives in `config.h` as an array, so another rhythm is a one-line change.

### 6.3 End of speech (password capture)

Energy VAD on 10 ms blocks.

- Speech start: block energy above `noise * VAD_START_RATIO` for 3 blocks in a row.
- Speech end: below `noise * VAD_END_RATIO` for `VAD_HANG_MS` (700) after speech started.
- No speech within `VAD_NO_SPEECH_MS` (4000) after the greeting: silence path.
- Hard cap `VAD_MAX_MS` (5000).
- Stream from about 200 ms before speech start (keep the last 3-4 buffers as pre-roll), so the "K" is not cut.

### 6.4 Voice clips

WAV, 8 or 16 kHz mono 16-bit, in `/flash/res/audio` (MicroPython) or LittleFS (C++). Played with `Speaker.playWavFile()` / `M5.Speaker.playWav()`. While a clip plays, the Echo sends `TALK <clip length ms>` to the door.

| File | Line (Juha records these, any language mix) |
|-|-|
| `mita.wav` | "Mitä?" |
| `who.wav` | "Who sent you?" |
| `again.wav` | "Hä? Speak up." |
| `ok.wav` | "...Fine. Get in." |
| `no.wav` | "Never heard of him." |
| `goaway.wav` | "I said go away." (knock during lockout) |
| `notnow.wav` | "Not now, I'm counting presents." (backend down) |
| `secret.wav` | "...Oh. It's you." (secret knock) |
| `twobits.wav` | Two knocks, for the knock-back |

`tools/make_placeholder_clips.py` generates distinct beep patterns under the same names, so everything runs before the real recordings exist. Missing file: log it and continue silently, never crash.

### 6.5 Network and backend link

- Wi-Fi STA with power save off (Nobody Home lesson: a napping radio drops data). MicroPython: `wlan.config(pm=wlan.PM_NONE)` if the build has it.
- Transport: one persistent plain TCP connection to `BACKEND_HOST:BACKEND_PORT` (8765). No WebSocket: MicroPython has no standard client, and plain TCP is the same in both languages. Reconnect every 5 s on failure. Ping frame every 10 s.
- Framing: every frame is `type u8 | length u16 little-endian | payload`. Type 1 = JSON text, type 2 = PCM audio, type 3 = ping, type 4 = pong.
- The first frame after connecting is JSON `{"type":"hello","token":"<BACKEND_TOKEN>"}`. Wrong token: the backend closes the connection.
- LED (G27): dim blue = idle and backend connected, dim purple = idle and backend down, amber = slot open, green flash = accepted, red = rejected / lockout, white pulse = listening.
- Backend down when a password is needed: play `notnow.wav`, `SLOT CLOSE`, back to IDLE. No retries in that session.

Protocol, Echo -> backend:

```
JSON   {"type":"start","session":<u32>,"rate":8000,"fmt":"s16le"}
PCM    one frame per captured buffer (1024 bytes, 64 ms), pre-roll first
JSON   {"type":"end","session":<u32>,"reason":"vad"|"cap"}
```

Backend -> Echo:

```
{"type":"verdict","session":<u32>,"match":true|false,"text":"ken sent me","score":0-100,"ms":<processing ms>}
{"type":"error","session":<u32>,"reason":"..."}
```

The Echo ignores verdicts whose session does not match the current one. Verdict timeout `VERDICT_TIMEOUT_MS` (5000): treat as backend down.

### 6.6 State machine (brain)

| State | Enter | Exit |
|-|-|-|
| IDLE | Slot and door shut, mic on | KNOCK event -> SLOT_OPENING. Secret knock -> SECRET |
| SLOT_OPENING | `SLOT OPEN` | `DONE SLOT` or 600 ms -> GREET |
| GREET | play `mita.wav` (first try) or `again.wav` (second try) | clip done -> LISTEN |
| LISTEN | mic on, VAD armed, LED white | speech end or cap -> WAIT_VERDICT. No speech -> GIVE_UP. Backend down -> NOT_NOW |
| WAIT_VERDICT | `EYES SQUINT` (thinking) | match -> ACCEPT. No match, first try -> GREET (second try). No match, second try -> REJECT. Timeout -> NOT_NOW |
| ACCEPT | `EYES HAPPY`, play `ok.wav`, then `DOOR OPEN` | `DOOR_HOLD_MS` (10 s) -> CLOSING |
| REJECT | play `no.wav`, then `SLOT SLAM` | -> LOCKOUT |
| LOCKOUT | `LOCKOUT_MS` (30 s), knocks answered with `goaway.wav` + `DOOR RATTLE` (rate-limited, once per 5 s) | timer -> IDLE |
| NOT_NOW | play `notnow.wav`, `SLOT CLOSE` | -> IDLE |
| GIVE_UP | `EYES SLEEPY`, `SLOT CLOSE` | -> IDLE |
| SECRET | play `secret.wav`, `EYES HAPPY`, `DOOR OPEN` | `DOOR_HOLD_MS` -> CLOSING |
| CLOSING | `DOOR CLOSE`, then `SLOT CLOSE` | both `DONE` -> IDLE |

Rules:

- Knocks are ignored outside IDLE and LOCKOUT.
- The mic is off while any clip plays, so the elf never hears itself.
- The mic is muted while the servo moves (servo whine is broadband and looks like knocks). The brain knows when it sent a door command; mute until `DONE DOOR` + 200 ms.
- Every state change goes to serial and to UDP telemetry.
- Door unit not answering `PING` at boot: keep trying every 2 s, LED red blink. Knocks are still logged, so the knock detector can be tuned without the door.

### 6.7 Telemetry (debug)

UDP to `PC_IP:20004`, broadcast discovery like Nobody Home's scope (a hello from the PC every 2 s, stream to whoever said hello). Header style from Nobody Home: magic `'K'` (0x4B), type, session.

```
LEVEL  0x01  seq u32 | uptime_ms u32 | e f32 | floor f32 | threshold f32 | state u8     (every 10 ms block, batched 10 per packet)
EVENT  0x02  seq u32 | uptime_ms u32 | code u8 | arg u16
```

Event codes: 1 boot, 2 knock (arg = count), 3 knock sequence done (arg = count), 4 state change (arg = new state), 5 verdict match, 6 verdict no match, 7 backend up, 8 backend down, 9 secret knock, 10 door not answering.

`tools/mic_scope.py`: live plot of `e`, floor and threshold on a log scale, knock markers, current state. This is how the knock constants get tuned, same as the Nobody Home scope.

---

## 7. Backend

### 7.1 Server

`backend/server.py`, asyncio TCP server (`asyncio.start_server`), framing as 6.5. No extra dependency for the transport.

- Expect `hello` with the right token as the first frame, within 3 s, or close.
- One session at a time per connection. On `start`, open a buffer. On PCM, append. On `end`, run STT on the whole utterance in a worker thread, then match, then send the verdict.
- Log every attempt to `logs/attempts.csv`: time, session, duration, text, score, match, engine, processing ms.
- `save_audio = false` by default. When true, write `logs/audio/<time>_<session>_<match>.wav`. Default off: these are the kids' voices.

### 7.2 STT engines

Interface:

```python
class Engine:
    def transcribe(self, pcm: bytes, rate: int) -> str: ...
```

- `whisper_engine.py`: faster-whisper, model from config (start with `small`), `language="en"`, `initial_prompt="Ken sent me."`, `beam_size=1`, `vad_filter=False` (the Echo already cut it).
- `vosk_engine.py`: Vosk `vosk-model-small-en-us-0.15` with a grammar built from the password list plus `[unk]`, so it can only say "ken sent me" or not. This is the Pi 3 engine.

Input arrives at 8 kHz. Resample to 16 kHz before faster-whisper (`soxr` or `scipy.signal.resample_poly`). Vosk takes the rate in `KaldiRecognizer(model, 8000, grammar)`.

Engine chosen in `config.toml`. Both must pass `tests/replay.py` on the same WAV set.

### 7.3 Matching

`match.py`:

1. Lowercase, strip punctuation, collapse spaces.
2. Score = max over `passwords` of `rapidfuzz.fuzz.ratio` and `partial_ratio` against the text.
3. Also accept exact hits on a `variants` list (known mishearings).
4. `match = score >= threshold` (start 75).

```toml
[match]
passwords = ["ken sent me"]
variants  = ["can sent me", "ken send me", "kent sent me", "can't end me", "ken cent me", "kensentme"]
threshold = 75
```

`tests/test_match.py` covers the variants, near misses that must fail ("santa sent me", "ken", "open the door", "send me"), empty text and noise strings.

### 7.4 Running

- PC (Windows): `py backend\server.py --config backend\config.toml`. Allow Python on private networks in Windows Firewall.
- Pi 3: Raspberry Pi OS Lite 64-bit, systemd service, Vosk engine.
- helppox.com: not supported. Needs wss, puts the internet in the loop and the kids' voices on a public server.

---

## 8. Build phases

Each phase has a gate. Do not start the next one until the gate passes.

### Phase 0 - Echo language spike (one evening)

`spike/echo_mic_spike.py` on the Echo with UIFlow2, starting from the patterns in `reference/hal_echo_voice_detector.py`:

- Record continuously at 8 kHz into 2-3 preallocated buffers of 1024 bytes (64 ms) queued back to back, for 10 minutes.
- For each finished buffer, compute 5 ms sub-block energies (40 samples each).
- At the same time, send each buffer over TCP with a sequence number and a `ticks_ms` timestamp to `spike/spike_rx.py` on the PC, which checks for missing sequence numbers and timing gaps.
- Print free heap (`gc.mem_free()`) every 10 s.
- At the end, play one WAV with the proven swap sequence and resume recording.

Pass: no missing buffers in 10 minutes, buffer timestamps steady (64 ms +-5 ms), energy maths finishes well inside 64 ms, free heap stable and above 30 KB, recording resumes after the clip without a reboot. A knock test at the end: 20 double knocks, all visible in the energies on the PC.

Pass: Echo is MicroPython. Fail on any point: Echo is C++ (`echo_cpp/`), and NOTES says which point failed. Do not spend more than one evening trying to rescue it.

### Phase 1 - Door unit alone

Section 5 end to end, driven from `tools/door_cli.py`.

Gate: 5.5.

### Phase 2 - Knock detector alone

Echo firmware with knock detector, LED feedback and telemetry. No door, no backend.

Gate, using `mic_scope.py`, Echo mounted on the actual door frame:

- 20 double knocks by an adult: at least 18 detected as one sequence each.
- 20 double knocks by a 6-year-old: at least 16.
- 10 minutes of normal talking, TV, and a door slammed elsewhere: at most 1 false KNOCK event.
- Record the numbers and plots in `docs/NOTES.md`.

### Phase 3 - Echo drives the door

UART link, `PING`/`READY`, knock -> `SLOT OPEN` -> eyes -> 10 s -> `SLOT CLOSE`. Placeholder clips playing, `TALK` working, mic muted during playback and servo moves.

Gate: 30 knock cycles with no lost command, no S3R reset, no knock triggered by the elf's own clip or the servo.

### Phase 4 - Backend and password

Backend with the PC engine. Echo streams after the greeting. Full state machine except SECRET.

Gate:

- Adult says "Ken sent me" 20 times: at least 19 accepted.
- 6-year-old says it 10 times: at least 8 accepted.
- 20 wrong phrases, including "Santa sent me" and "open the door": at most 1 accepted.
- Knock-to-door-open latency (end of speech to `DOOR OPEN`) under 2.5 s median. Log it.
- Backend killed mid-session: `notnow.wav`, slot closes, nothing hangs. Backend restarted: Echo reconnects within 10 s.

### Phase 5 - Pi 3 backend

Same gate as phase 4 with the Vosk engine on the Pi 3. If the Pi misses the latency gate, the PC stays the demo backend and NOTES says why.

### Phase 6 - Secret knock and knock-back

- Secret knock opens the door without the backend.
- In LOCKOUT, knocks get `DOOR RATTLE` + `goaway.wav`.
- Optional: knock "shave and a haircut" in IDLE and the elf answers `DOOR RATTLE` twice ("two bits") before opening.

Gate: secret knock by an adult 10 times, at least 8 recognised. Ordinary double knocks never recognised as secret in the phase 2 recordings.

### Phase 7 - Real recordings and filming

Real clips recorded, mechanics finished, slot band measured and set, colours matched. Film: kid knocks, eyes, password, door opens. Then a wrong password, the slam.

---

## 9. Known gotchas

- Mic and speaker share G33. Never both at once. End one before starting the other, in MicroPython and C++ alike.
- MicroPython on the S3R: blocking `time.sleep()` inside an animation freezes the UART. Everything runs off one non-blocking tick.
- MicroPython heap on the Echo (no PSRAM) is the first thing to run out. Preallocate.
- Servo whine and the speaker are loud right next to the mic. Mute the knock detector while either runs.
- Brownout: servo current plus Echo Wi-Fi TX plus speaker, all through the S3R's USB input. Cap at the servo, 2.4 A charger, short thick wires to the Echo. If the Echo resets when the door moves, add 470 uF at the Echo's 5V too.
- Echo USB plugged while fed from the S3R backfeeds 5V. Rule 1.2.3.
- Grove colours lie. Multimeter.
- Knock detection depends on where the Echo is mounted. Tune in place, not on the desk.
- A 6-year-old's "Ken sent me" will be transcribed creatively. The variants list grows from `logs/attempts.csv`, not from guessing.
- The backend never controls the door. If it misbehaves, the worst case is a closed door.
- Boot never moves the servo.

## 10. Write-up evidence to collect along the way

- Phase 2 knock plots: adult, kid, talking, TV.
- `logs/attempts.csv` summary: accept rate, mishearings, latency.
- The variants list and where each one came from.
- Photos of the slot band alignment, the inside of the box, the wiring.
- Video: the full flow, a wrong password, the secret knock, backend unplugged.
- `docs/NOTES.md`, honestly, including what failed.
- Explain the tonttuovi tradition in two sentences. Nobody on element14 will know it.
