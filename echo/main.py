# Atom Echo: the elf's voice and ears. Runs on its own USB power and talks to
# the door unit over ESP-NOW (radio.py).
#
# Knock (door unit's IMU) or Echo button -> slot opens, "What's the password?",
# listen. Three beats like "Elf sent me" -> door opens. Anything else -> slam.
# Works alone too: without a door it just plays, listens and shows the LED.

import gc
import math
import sys
import time
import array
import select
import M5
from M5 import Mic, Speaker, BtnA

import config as C
from lights import Lights
from motion import Motion
from radio import Radio
from rhythm import Rhythm

BLUE, PURPLE, AMBER, WHITE, RED = 0x000018, 0x100018, 0x301000, 0x181818, 0x300000


class Led:
    def __init__(self):
        self.c = None
        try:
            from hardware import RGB
            try:
                self.rgb = RGB()
            except Exception:
                self.rgb = RGB(io=27, n=1, type="SK6812")
        except Exception as e:
            print("no led:", e)
            self.rgb = None

    def set(self, c):
        if self.rgb and c != self.c:
            self.c = c
            self.rgb.set_color(0, c)


M5.begin()
led = Led()
lights = Lights(led)
motion = Motion(C.DOOR_SHUT_DEG)      # boot never moves the servo
radio = Radio(b"E")
rhythm = Rhythm()
bufs = [array.array("h", bytes(2 * C.BUF_SAMPLES)) for _ in range(C.N_BUFS)]
stdin = select.poll()
stdin.register(sys.stdin, select.POLLIN)

last_door = None      # ticks of the last line from the door
last_ping = None
knocked = False
typed = ""


def door_alive():
    return last_door is not None and time.ticks_diff(time.ticks_ms(), last_door) < C.DOOR_ALIVE_MS


def say(line):
    print("->", line)
    radio.send(line)


def service():
    """Radio, ping, USB. Call often. Returns the door's new lines."""
    global last_door, last_ping, knocked, typed
    now = time.ticks_ms()
    motion.update(now)
    lights.update(now)
    lines = radio.poll()
    for s in lines:
        last_door = now
        if s != "PONG":
            print("<-", s)
        if s.startswith("KNOCK "):
            try:
                knocked = knocked or int(s[6:]) >= C.KNOCKS_MIN
            except ValueError:
                pass
    if last_ping is None or time.ticks_diff(now, last_ping) >= C.PING_EVERY_MS:
        last_ping = now
        radio.send("PING")
    while stdin.poll(0):              # "go" on USB = knock, for testing
        ch = sys.stdin.read(1)
        if ch in "\r\n":
            if typed == "go":
                knocked = True
            typed = ""
        else:
            typed = (typed + ch)[-16:]
    return lines


def pause(ms, until=None):
    """Wait, keeping the link alive. Ends early on the line `until`."""
    t0 = time.ticks_ms()
    while time.ticks_diff(time.ticks_ms(), t0) < ms:
        if until in service():
            return True
        time.sleep_ms(5)
    return False


def door(how):
    """Open or close. The servo may hang on the Echo or on the door unit."""
    say("DOOR " + how)
    if how == "OPEN":
        motion.move_to(C.DOOR_OPEN_DEG, C.DOOR_OPEN_MS_PER_DEG)
    else:
        motion.move_to(C.DOOR_SHUT_DEG, C.DOOR_CLOSE_MS_PER_DEG)


def clip_ms(path):
    with open(path, "rb") as f:
        h = f.read(44)
        f.seek(0, 2)
        size = f.tell()
    rate = int.from_bytes(h[28:32], "little")   # bytes per second
    return (size - 44) * 1000 // rate if rate else 1000


def play(name):
    """One clip. The mic is off here: mic and speaker share G33."""
    path = C.CLIP_DIR + name + ".wav"
    try:
        ms = clip_ms(path)
    except OSError:
        print("no clip", path)
        return
    Speaker.begin()
    Speaker.setVolumePercentage(C.VOLUME_PCT)
    say("TALK %d" % max(1, min(ms, 20000)))
    Speaker.playWavFile(path)
    t0 = time.ticks_ms()
    while Speaker.isPlaying() and time.ticks_diff(time.ticks_ms(), t0) < ms + 1000:
        service()
        time.sleep_ms(10)
    Speaker.end()
    time.sleep_ms(50)



def level(buf, i):
    """RMS of one block, DC removed."""
    s = q = 0
    for k in range(i, i + C.BLOCK):
        v = buf[k]
        s += v
        q += v * v
    m = s / C.BLOCK
    return math.sqrt(max(0.0, q / C.BLOCK - m * m))


def listen():
    """Record until the rhythm check has a verdict."""
    rhythm.reset()
    Mic.begin()
    queued = [0, 1]
    for i in queued:
        Mic.record(bufs[i], C.RATE, False)
    free = 2
    skip = C.IGNORE_AFTER_CLIP_MS // C.BLOCK_MS
    verdict = None
    t0 = time.ticks_ms()
    while verdict is None:
        if time.ticks_diff(time.ticks_ms(), t0) > C.NO_SPEECH_MS + C.LISTEN_MAX_MS + 3000:
            print("mic stuck")
            verdict = "silence"
        if Mic.isRecording() >= len(queued):
            service()
            time.sleep_ms(2)
            continue
        i = queued.pop(0)
        Mic.record(bufs[free], C.RATE, False)   # requeue first: no gap
        queued.append(free)
        free = i
        for b in range(0, C.BUF_SAMPLES, C.BLOCK):
            if skip:
                skip -= 1
                continue
            verdict = rhythm.feed(level(bufs[i], b))
            if verdict:
                break
    while Mic.isRecording():
        time.sleep_ms(5)
    Mic.end()
    time.sleep_ms(50)
    print("heard: %s  beats %d  %d ms  peak %d  floor %d"
          % (verdict, rhythm.beats, rhythm.dur_ms, rhythm.peak, rhythm.floor))
    radio.send("LOG heard %s beats %d %d ms peak %d floor %d"
               % (verdict, rhythm.beats, rhythm.dur_ms, rhythm.peak, rhythm.floor))
    if C.LOG_ENV and verdict != "silence":   # tools/rhythm_test.py --log replays these
        print("env", " ".join(str(int(rhythm.env[i])) for i in range(rhythm.n)))
    return verdict


def visit():
    """One visitor, from knock to closed door."""
    led.set(AMBER)
    say("SLOT OPEN")
    if door_alive():
        pause(600, "DONE SLOT")
    play("password")
    led.set(WHITE)
    verdict = listen()
    if verdict == "ok":
        lights.start()
        say("EYES HAPPY")
        play("ok")
        say("SLOT CLOSE")         # the hatch shuts first, then the door opens
        if door_alive():
            pause(1500, "DONE SLOT")
        pause(200)
        door("OPEN")
        pause(C.DOOR_HOLD_MS)
        lights.stop()
        door("CLOSE")
        while not motion.idle():
            pause(5)
        say("EYES IDLE")
    elif verdict == "no":
        led.set(RED)
        say("EYES SQUINT")
        play("no")
        say("SLOT SLAM")
        pause(500)
        say("EYES IDLE")
    else:
        say("EYES SLEEPY")
        pause(700)
        say("SLOT CLOSE")
        pause(900)
        say("EYES IDLE")
    pause(1000)


def main():
    global knocked
    print("echo up, heap", gc.mem_free())
    Speaker.end()
    Mic.end()
    while True:
        M5.update()
        service()
        led.set(BLUE if door_alive() else PURPLE)
        if knocked or BtnA.wasPressed():
            visit()
            knocked = False       # knocks during the visit do not count
            gc.collect()
        time.sleep_ms(10)


if __name__ == "__main__":
    main()
