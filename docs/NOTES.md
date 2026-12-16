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

## 2026-12-14 - door unit on the hardware

- The S3R was running Nobody Home (C++). Flashed back `nobody_home/backup/atoms3r_original_8MB.bin` (UIFlow2 MicroPython v1.27, Micro_Arcade, SHA-256 matched) with esptool, auto-reset over USB-Serial/JTAG, 34 s with the stub, hash verified. Nobody Home can go back on from its PlatformIO build.
- UIFlow2 enumerates as COM12 (TinyUSB, 303A:816B); download mode was COM11.
- `boot_option` in NVS `uiflow` set to 0: no startup menu, `main.py` runs at once.
- M5GFX API as guessed: `M5.Lcd.newCanvas(128, 128, 16, True)` works, all fill calls exist, a full frame (fill + ellipse + circle + triangle + push) is 8 ms.
- Servo: `PWM(..., duty_ns=...)` raises "PWM is inactive" on this build, and `duty_ns()` as a setter is silently ignored (reads back the old value). `duty_u16` works, 0.3 us per step at 50 Hz. `motion.py` uses `PWM(pin, freq=50, duty_u16=d)` so the first pulse is already right (the bare constructor starts at 5 kHz). The sim's fake PWM now behaves the same way, so it would have caught this.
- On the hardware: PING, SLOT OPEN/CLOSE/SLAM, EYES, BLINK, TALK, DOOR OPEN/CLOSE/RATTLE, SLEEP all reply as specified, servo moves.
- IMU knock demo for testing before the Echo exists (Juha's idea): `knock.py` polls `Imu.getAccel()` every ~2 ms between ticks (36 us per read). Rest noise max 0.011 g; threshold 0.06 g to start, muted while the servo moves and while the button is pressed. 2 knocks open the slot, the button stands in for "Ken sent me", timeout slams. 25 s at rest: no false hits. First real test (Juha, 3 knocks on the S3R): demo worked end to end, but 0.06 g counted 8 hits, because each knock rings at 0.07-0.18 g, and handling the unit to press the button added 6 more. The knocks themselves were 0.80, 2.07 and 3.25 g. Threshold now 0.3 g, debounce 120 ms: the same log gives exactly 3. Re-check once the S3R sits in the printed door, since a knock on the door reaches the IMU weaker than one on the unit. Door->Echo gets `KNOCK n`, a line not in spec 5.1 yet.
- Second hardware run (`logs/door_20261214_215000.log`): a button press 2 s after the knock was ignored, because the demo only listened after the 2.3 s opening animation. The button now counts from the moment the slot starts opening. Picking up the unit to press the button shakes it 0.3-0.5 g, the same as a soft knock: no threshold separates them while it is handheld. Mounted, nobody handles it.

## 2026-12-15 - Echo on the hardware, wireless, rhythm instead of words

- Echo (COM13, FTDI, ESP32-PICO-D4, 4 MB) backed up before anything was written: `backup/atom_echo_original_4MB.bin`, SHA-256 3C84DC16ABF06B67987DE3C6EFBB05BC20990C3BDE9F1C64FAAE469BA05368A7, verified against the chip. The HAL program and its clips are also there as files.
- The serial link drops a byte now and then. One 4 MB read failed at every speed, 460800 and 921600 never worked, 1500000 does. `tools/backup_flash.py` reads 256 KB chunks with retries. Plain `mpremote cp` fails too, so `tools/deploy.py` checks the hash of every file and retries.
- The Echo's filesystem was full (0 free). HAL clips 6, 9, 11 and 16 removed from the Echo for space.
- Change of plan against the spec (Juha): both units have their own USB power and talk by ESP-NOW instead of the UART, same text lines. Broadcast, every line sent 3 times, copies dropped by sequence number. The UART still works. Anyone nearby with an ESP32 could open the door. It is an elf door. The servo may move to the Echo in the end.
- The password is now "Elf sent me". The backend still matches "Ken sent me": change with the STT slice. ESP-NOW and Wi-Fi share one channel, so when the Echo joins the router for STT, the door has to follow to the router's channel.
- Rhythm check: 10 ms loudness, running average over 90 ms, humps counted. The first version worked on clean WAVs but accepted 1 of 3 through the air: "sent" wobbles in the middle and counted twice. Curves recorded on the Echo are in `tools/data/`. After tuning on them: 9 of 9 right through the air (5 phrases with the rhythm accepted, "hello", "no", a long sentence and silence not). All of that is one synthesized voice from PC speakers in a quiet room. No human has tried it yet.
- "Ken sent me" passes as well, and so would "pizza now". That is the point of this slice.
- Phase 0 (10 min gapless streaming over TCP) is still not run. Recording with three queued 60 ms buffers works for the length of a password.
- Door unit flashed with the radio. Wireless works both ways on the hardware: pings answered every 5 s, a knock line sent from the S3R started the Echo, and slot, eyes and slam came back. That knock was sent by software, not knocked. "Elf sent me" from the PC speakers was rejected in this run; the Echo was no longer on the PC's USB, so its log was not seen. The Echo now sends a `LOG` line over the radio and the door prints it.
- Servo moves to the Echo's Grove G26 (Juha's question: safer, since the password opens the door?). Yes: a lost radio packet can then cost an eye movement, but not leave the door open. Price: servo, speaker and radio share the Echo's 5 V, so watch for brownouts. Both units drive the servo for now, so either plug works.
- Light show on the Echo's G21 (the red LED left from the HAL build). Simulated only so far, as is the servo on G26.
- Servo on the Echo, both units on PC USB: signal on G26 measured in the firmware (50 Hz, 5.46 % duty halfway), limp after the hold. 10 open/close cycles with speaker, radio and light show running: no reset. Not yet tried on the wall charger or with the door's weight.
- First complete run by hand: a real knock on the S3R (3.2 and 2.9 g, counted as 4 because of weaker hits after it), slot open, prompt, a spoken answer (3 beats, 1380 ms), light show, door open 4 s, shut. From the last knock to the slot command: 0.7 s, the wait that ends a knock group (`KNOCK_END_MS`).
- The check wants quiet around the phrase. One clip with other noise in the room straight before and after it became 7 beats in 2.4 s and was rejected.
- The G21 LED stayed dark although the firmware reported the right duty. Reading the pad level back (GPIO_IN register) showed 0 % high. PWM on a pin that was never set to `Pin.OUT` does not reach the pin; with `Pin.OUT` first, 25 / 50 / 75 / 100 % came out as asked. The servo worked because `motion.py` sets its pin low first. `echo_sim.py` now fails on this.
- The door gets a club look: red tufted leather, brass slot frame, sign "TONTTUKLUBI - ELVES ONLY", 100 mm wide plate, door 85 mm high (Juha's concept picture). The shutter is now a riveted brushed-steel hatch instead of brown planks. No handle: that would be on the elf's side. Fairy lights behind the eyes were tried in the simulator; Juha kept the black background. The S3R screen is 15 mm wide and the slot band 40 px = 4.8 mm high, close to the slot in the picture.
- Accepted password: the slot now shuts before the door opens (Juha). Before, it stayed open until the door had closed again.

## 2026-12-16 - shut angle

- The servo went too far when closing (Juha). `DOOR_SHUT_DEG` 20 -> 30 -> 35 -> 40 on both units. Open stays 110. At 35 the door also vibrated at the end, probably the servo pushing against the frame, so `SERVO_HOLD_MS` went 300 -> 150 too.

## 2026-12-16 - S3R mounted upside down

- The USB power cable hit the door servo, so the S3R goes in upside down and the screen is turned 180 degrees: `ROTATION = 2` in `door/config.py`. The slot band (44-84) is centred, so it does not move.
