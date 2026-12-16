"""Run the door unit firmware (door/*.py) on the PC with fake M5 / machine / time
modules. The screen is drawn with Pillow, the clock is virtual, the servo PWM
is recorded. For checking logic and drawing before the hardware exists.

    py tools/door_sim.py                 # scripted demo, writes sim_out/contact.png
    py tools/door_sim.py --check         # also asserts the software side of gate 5.5

Not a substitute for the gate on hardware: no SPI timing, no real servo, no
MicroPython heap. It proves the state logic and how the frames look.
"""
import argparse
import importlib
import math
import os
import sys
import types

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOOR = os.path.join(ROOT, "door")


# ---------------- virtual clock

class Clock:
    def __init__(self):
        self.ms = 100000  # not zero: catches code that treats 0 as "unset"

    def advance(self, ms):
        self.ms += ms


CLOCK = Clock()


def make_time():
    t = types.ModuleType("time")
    t.ticks_ms = lambda: CLOCK.ms & 0x3FFFFFFF
    t.ticks_us = lambda: (CLOCK.ms * 1000) & 0x3FFFFFFF
    t.ticks_add = lambda a, b: (a + b) & 0x3FFFFFFF

    def ticks_diff(a, b):
        d = (a - b) & 0x3FFFFFFF
        return d - 0x40000000 if d >= 0x20000000 else d
    t.ticks_diff = ticks_diff
    t.sleep_ms = lambda ms: CLOCK.advance(ms)
    t.sleep = lambda s: CLOCK.advance(int(s * 1000))
    t.time = lambda: CLOCK.ms / 1000
    return t


# ---------------- fake display

def rgb(c):
    return ((c >> 16) & 255, (c >> 8) & 255, c & 255)


class Canvas:
    def __init__(self, w, h, lcd):
        self.img = Image.new("RGB", (w, h))
        self.d = ImageDraw.Draw(self.img)
        self.lcd = lcd
        self.fg = (255, 255, 255)

    def fillScreen(self, c):
        self.d.rectangle([0, 0, self.img.width, self.img.height], fill=rgb(c))

    def fillRect(self, x, y, w, h, c):
        if w > 0 and h > 0:
            self.d.rectangle([x, y, x + w - 1, y + h - 1], fill=rgb(c))

    def fillEllipse(self, x, y, rx, ry, c):
        self.d.ellipse([x - rx, y - ry, x + rx, y + ry], fill=rgb(c))

    def fillCircle(self, x, y, r, c):
        self.d.ellipse([x - r, y - r, x + r, y + r], fill=rgb(c))

    def fillTriangle(self, x0, y0, x1, y1, x2, y2, c):
        self.d.polygon([(x0, y0), (x1, y1), (x2, y2)], fill=rgb(c))

    def setTextColor(self, fg, bg=0):
        self.fg = rgb(fg)

    def drawString(self, s, x, y):
        self.d.text((x, y), s, fill=self.fg)

    def push(self, x, y):
        self.lcd.frame = self.img.copy()
        self.lcd.pushes += 1


class Lcd:
    def __init__(self):
        self.frame = Image.new("RGB", (128, 128))
        self.pushes = 0
        self.brightness = 255
        self.rotation = 0  # frames are kept as the viewer sees them, upright

    def setRotation(self, r):
        self.rotation = r

    def newCanvas(self, w, h, bpp=16, psram=False):
        return Canvas(w, h, self)

    def setBrightness(self, b):
        self.brightness = b


class Btn:
    def __init__(self):
        self.down = False

    def isPressed(self):
        return self.down


class Imu:
    def __init__(self):
        self.accel = (0.0, 0.0, 1.0)

    def getAccel(self):
        return self.accel


def make_m5():
    m = types.ModuleType("M5")
    m.Lcd = Lcd()
    m.BtnA = Btn()
    m.Imu = Imu()
    m.begin = lambda: None
    m.update = lambda: None
    return m


# ---------------- fake machine

class Pin:
    OUT = 1
    IN = 0

    def __init__(self, n, mode=None, value=None):
        self.n = n
        if value is not None:
            MACHINE.pin_levels[n] = value


class PWM:
    # Mimics UIFlow2 v1.27 on the S3R as measured: the duty_ns= kwarg raises
    # "PWM is inactive", the duty_ns() setter is silently ignored, duty_u16 works.
    def __init__(self, pin, freq=50, duty_u16=None, **kw):
        if "duty_ns" in kw:
            raise RuntimeError("PWM is inactive")
        if freq != 50:
            raise AssertionError("servo PWM must be 50 Hz from the first pulse")
        self.pin = pin
        MACHINE.pwm_active = True
        if duty_u16 is not None:
            self.duty_u16(duty_u16)

    def duty_u16(self, d):
        MACHINE.pulses.append((CLOCK.ms, d * 20000.0 / 65535))

    def duty_ns(self, ns):
        pass  # ignored on the real firmware

    def deinit(self):
        MACHINE.pwm_active = False
        MACHINE.releases.append(CLOCK.ms)


class UART:
    def __init__(self, *a, **k):
        self.rx = bytearray()
        self.tx = []
        MACHINE.uart = self

    def any(self):
        return len(self.rx)

    def read(self, n):
        b = bytes(self.rx[:n])
        del self.rx[:n]
        return b

    def write(self, s):
        self.tx.append((CLOCK.ms, s.strip()))


class Machine:
    def __init__(self):
        self.pulses = []
        self.releases = []
        self.pwm_active = False
        self.pin_levels = {}
        self.uart = None


MACHINE = Machine()


def make_machine():
    m = types.ModuleType("machine")
    m.Pin = Pin
    m.PWM = PWM
    m.UART = UART
    return m


# ---------------- fake radio: ESP-NOW without loss. tools drive .rx / read .tx

class FakeRadio:
    def __init__(self, me):
        self.rx = []
        self.tx = []
        MACHINE.radio = self

    def send(self, line):
        self.tx.append(line)

    def poll(self):
        out, self.rx = self.rx, []
        return out


def make_radio():
    m = types.ModuleType("radio")
    m.Radio = FakeRadio
    return m


# ---------------- load the firmware

def load_door():
    real_time = sys.modules["time"]
    fake = {"time": make_time(), "M5": make_m5(), "machine": make_machine(),
            "radio": make_radio()}
    saved = {k: sys.modules.get(k) for k in fake}
    sys.modules.update(fake)
    sys.path.insert(0, DOOR)
    try:
        for name in ("config", "knock", "link", "motion", "screen", "main"):
            sys.modules.pop(name, None)
        main = importlib.import_module("main")
    finally:
        sys.path.remove(DOOR)
        for k, v in saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v
        sys.modules["time"] = real_time
    return main, fake["M5"]


class Sim:
    def __init__(self):
        self.main, self.m5 = load_door()
        self.uart = MACHINE.uart
        self.frames = []

    def send(self, line):
        self.uart.rx += (line + "\n").encode()

    def run(self, ms, snap_every=None, label=""):
        end = CLOCK.ms + ms
        last_snap = None
        while CLOCK.ms < end:
            self.main.tick(CLOCK.ms & 0x3FFFFFFF)
            self.main.knock.sample()  # the real loop polls between ticks
            if snap_every and (last_snap is None or CLOCK.ms - last_snap >= snap_every):
                last_snap = CLOCK.ms
                self.snap(label)
            CLOCK.advance(self.main.C.TICK_MS)

    def knock(self, g=0.4):
        """One knock: a single jolt on the fake IMU, sampled before and after."""
        imu = self.m5.Imu
        self.main.knock.sample()
        imu.accel = (g, 0.0, 1.0)
        self.main.knock.sample()
        imu.accel = (0.0, 0.0, 1.0)
        CLOCK.advance(2)
        self.main.knock.sample()

    def press(self, ms=150):
        self.m5.BtnA.down = True
        self.run(ms)
        self.m5.BtnA.down = False
        self.run(40)

    def snap(self, label):
        self.frames.append((label, self.m5.Lcd.frame.copy(), self.m5.Lcd.brightness))

    def replies(self):
        return [s for _, s in self.uart.tx]

    def angle_now(self):
        return self.main.motion.pos


def contact_sheet(frames, path, scale=2, cols=8):
    w = 128 * scale
    rows = math.ceil(len(frames) / cols)
    sheet = Image.new("RGB", (cols * (w + 6) + 6, rows * (w + 22) + 6), (40, 40, 40))
    d = ImageDraw.Draw(sheet)
    for i, (label, img, bright) in enumerate(frames):
        x = 6 + (i % cols) * (w + 6)
        y = 6 + (i // cols) * (w + 22)
        im = img.resize((w, w), Image.NEAREST)
        if bright == 0:
            im = Image.new("RGB", (w, w))
        sheet.paste(im, (x, y))
        d.text((x, y + w + 4), label[:36], fill=(220, 220, 220))
    sheet.save(path)


def demo(check):
    s = Sim()
    out = os.path.join(ROOT, "sim_out")
    os.makedirs(out, exist_ok=True)
    problems = []

    def expect(cond, what):
        if not cond:
            problems.append(what)

    # Boot: nothing moves, READY is sent.
    s.run(600)
    s.snap("boot")
    expect(not MACHINE.pulses, "boot sent servo pulses")
    expect("READY" in s.replies(), "no READY at boot")
    s.send("PING")
    s.run(100)
    expect("PONG" in s.replies(), "no PONG")

    s.send("SLOT OPEN")
    s.run(120, 40, "SLOT OPEN")
    s.run(1700, 220, "look around")
    expect("DONE SLOT" in s.replies(), "no DONE SLOT after open")
    for mode in ("SQUINT", "HAPPY", "SHOCK", "SLEEPY", "LOOK L", "IDLE"):
        s.send("EYES " + mode)
        s.run(400)
        s.snap("EYES " + mode)
    s.send("TALK 600")
    s.run(600, 100, "TALK")
    s.send("BLINK")
    s.run(70)
    s.snap("BLINK mid")
    s.run(200)

    # Slam interrupts an opening slot.
    s.send("SLOT CLOSE")
    s.run(1000)
    n_done = s.replies().count("DONE SLOT")
    s.send("SLOT OPEN")
    s.run(99)
    s.snap("half open")
    s.send("SLOT SLAM")
    s.run(66, 33, "SLAM")
    s.run(300)
    s.snap("slammed")
    expect(s.main.screen.shutter == 1.0, "slam did not shut")
    expect(s.replies().count("DONE SLOT") >= n_done + 1, "no DONE SLOT after slam")

    # Door open: eased servo, release after the hold.
    s.send("SLOT OPEN")
    s.run(400)
    s.send("EYES HAPPY")
    s.send("DOOR OPEN")
    s.run(1500, 250, "DOOR OPEN")
    expect("DONE DOOR" in s.replies(), "no DONE DOOR")
    expect(abs(s.angle_now() - s.main.C.DOOR_OPEN_DEG) < 0.01, "door did not reach open angle")
    expect(not MACHINE.pwm_active, "PWM still attached after hold (hum at rest)")
    s.send("DOOR RATTLE")
    s.run(600)
    s.send("DOOR CLOSE")
    s.send("EYES IDLE")
    s.run(1800, 450, "DOOR CLOSE")
    s.send("SLOT CLOSE")
    s.run(1000)
    s.snap("closed")
    s.send("MSG hello tonttu")
    s.run(100)
    s.snap("MSG")
    s.run(2100)
    s.send("SLEEP")
    s.run(100)
    s.snap("SLEEP")

    # Errors.
    for bad in ("WHAT", "SLOT UP", "EYES CROSS", "TALK x", "DOOR FLY", "X" * 80):
        s.send(bad)
    s.run(100)
    errs = [r for r in s.replies() if r.startswith("ERR")]
    expect(len(errs) == 6, "expected 6 ERR replies, got %d: %s" % (len(errs), errs))

    # CYCLE 3: three open/close pairs, then DONE CYCLE, servo limp.
    rel_before = len(MACHINE.releases)
    s.send("CYCLE 3")
    s.run(15000)
    expect("DONE CYCLE" in s.replies(), "no DONE CYCLE")
    expect(len(MACHINE.releases) - rel_before == 6, "CYCLE 3 should release the servo 6 times, got %d"
           % (len(MACHINE.releases) - rel_before))
    expect(not MACHINE.pwm_active, "PWM attached after CYCLE")

    # Watchdog: slot left open with no traffic closes after LINK_TIMEOUT_MS.
    s.send("SLOT OPEN")
    s.run(500)
    s.run(s.main.C.LINK_TIMEOUT_MS + 1500)
    expect(s.main.screen.shutter == 1.0, "link watchdog did not close the slot")

    # Watchdog: door left open closes after DOOR_MAX_OPEN_MS even with traffic.
    s.send("DOOR OPEN")
    for _ in range(int(s.main.C.DOOR_MAX_OPEN_MS / 5000) + 2):
        s.send("PING")
        s.run(5000)
    expect(not s.main.door_open, "door max-open watchdog did not close the door")

    # Demo: IMU knocks open the slot, the button stands in for the password.
    # Needs a quiet UART (no Echo), so wait out LINK_TIMEOUT_MS first.
    C = s.main.C
    s.run(C.LINK_TIMEOUT_MS + 1000)
    s.knock()
    s.run(C.KNOCK_END_MS + 200)
    expect("KNOCK 1" in s.replies(), "single knock not reported")
    expect(s.main.screen.shutter == 1.0 and s.main.demo_phase is None, "one knock woke the elf")
    s.knock(); s.run(250); s.knock()
    s.run(C.KNOCK_END_MS + 100)
    expect("KNOCK 2" in s.replies(), "double knock not reported")
    s.run(400, 130, "demo: knock")
    s.run(2400)
    expect(s.main.demo_phase == "listen" and s.main.screen.slot_open(), "demo not listening after knock")
    s.snap("demo: listening")
    n_demo = s.replies().count("DONE DEMO")
    s.press()
    s.run(2500, 300, "demo: password")
    expect(s.main.screen.shutter == 1.0, "slot not shut before the door opened")
    expect(abs(s.angle_now() - C.DOOR_OPEN_DEG) < 0.01, "demo door did not open fully")
    s.knock(); s.knock()  # knocks while the door is open must not restart anything
    s.run(C.DEMO_HOLD_MS + 4000)
    expect(s.replies().count("DONE DEMO") == n_demo + 1, "no DONE DEMO after accept")
    expect(abs(s.angle_now() - C.DOOR_SHUT_DEG) < 0.01 and not s.main.door_open, "demo door did not close")
    expect(s.main.screen.shutter == 1.0, "demo slot not shut after accept")
    expect(not MACHINE.pwm_active, "PWM attached after demo")
    s.run(1000)
    s.knock(); s.run(250); s.knock()
    s.run(C.KNOCK_END_MS + 3000)
    angle = s.angle_now()
    s.run(C.DEMO_LISTEN_MS + 1500, 600, "demo: no password")
    expect(s.replies().count("DONE DEMO") == n_demo + 2, "no DONE DEMO after reject")
    expect(s.main.screen.shutter == 1.0 and s.angle_now() == angle, "reject did not slam, or moved the door")
    expect(s.main.demo_phase is None, "demo stuck in %s" % s.main.demo_phase)
    # A press while the slot is still opening counts too (lost on the first hardware test).
    s.run(1000)
    s.knock(); s.run(250); s.knock()
    s.run(C.KNOCK_END_MS + 300)
    expect(s.main.demo_phase == "opening", "demo not opening after knock")
    s.press()
    s.run(3000)
    expect(s.main.door_open, "press during opening did not open the door")
    s.run(C.DEMO_HOLD_MS + 4000)
    expect(s.replies().count("DONE DEMO") == n_demo + 3, "no DONE DEMO after early press")

    # Wireless Echo: the door reports the knock and leaves the rest to the Echo.
    s.run(1000)
    MACHINE.radio.rx.append("PING")
    s.run(100)
    expect("PONG" in MACHINE.radio.tx, "no PONG over the radio")
    s.knock(); s.run(250); s.knock()
    s.run(C.KNOCK_END_MS + 1000)
    expect("KNOCK 2" in MACHINE.radio.tx, "knock not sent over the radio")
    expect(s.main.demo_phase is None and s.main.screen.shutter == 1.0, "demo ran although the Echo is there")
    MACHINE.radio.rx += ["SLOT OPEN", "DOOR OPEN"]
    s.run(1500)
    expect(s.main.door_open and s.main.screen.slot_open(), "radio commands did nothing")
    MACHINE.radio.rx += ["DOOR CLOSE", "SLOT CLOSE"]
    s.run(2500)
    expect(not s.main.door_open and s.main.screen.shutter == 1.0, "radio close did nothing")
    s.run(C.ECHO_ALIVE_MS)
    s.knock(); s.run(250); s.knock()
    s.run(C.KNOCK_END_MS + 1000)
    expect(s.main.demo_phase is not None, "demo did not come back when the Echo went away")
    s.run(C.DEMO_LISTEN_MS + 6000)

    # Easing: pulses within limits, monotonic on an open move.
    us = [p for _, p in MACHINE.pulses]
    expect(min(us) >= 500 and max(us) <= 2500, "pulse out of 500-2500 us")

    contact_sheet(s.frames, os.path.join(out, "contact.png"))
    print("frames:", len(s.frames), "-> sim_out/contact.png")
    print("pushes:", s.m5.Lcd.pushes, " servo pulses:", len(MACHINE.pulses),
          " releases:", len(MACHINE.releases))
    if check:
        if problems:
            print("FAIL")
            for p in problems:
                print("  -", p)
            return 1
        print("PASS: door logic checks")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    sys.exit(demo(ap.parse_args().check))
