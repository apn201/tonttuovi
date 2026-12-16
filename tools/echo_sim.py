"""Run the Echo firmware (echo/*.py) on the PC with fake hardware and a virtual
clock, like door_sim.py. Checks the order of events, the servo and the LED.

    py tools/echo_sim.py
"""
import os
import sys
import types

import door_sim as D

ROOT = D.ROOT
CLOCK = D.CLOCK
pwm = {}        # pin -> [(ms, duty)]
deinits = []


outputs = set()


class Pin(D.Pin):
    def __init__(self, n, mode=None, value=None):
        super().__init__(n, mode, value)
        if mode == self.OUT:
            outputs.add(n)


class PWM:
    def __init__(self, pin, freq=50, duty_u16=0):
        # Measured on the Echo: without Pin.OUT first, nothing reaches the pin.
        assert pin.n in outputs, "PWM on pin %d that was never set to OUT" % pin.n
        self.n = pin.n
        self.duty_u16(duty_u16)

    def duty_u16(self, d):
        assert 0 <= d <= 65535
        pwm.setdefault(self.n, []).append((CLOCK.ms, d))

    def deinit(self):
        deinits.append(self.n)


class Mic:
    """Plays a list of block amplitudes into the recorded buffers."""
    amps = []
    queue = []
    on = False

    def begin(self):
        assert not SPK.on, "mic on while the speaker is on (shared G33)"
        self.on, self.queue, self.t = True, [], CLOCK.ms

    def end(self):
        self.on = False

    def record(self, buf, rate, stereo):
        assert self.on
        self.queue.append(buf)

    def isRecording(self):
        ms = len(self.queue[0]) * 1000 // 8000 if self.queue else 0
        while self.queue and CLOCK.ms - self.t >= ms:
            self.t += ms
            buf = self.queue.pop(0)
            for b in range(0, len(buf), 80):
                a = self.amps.pop(0) if self.amps else 30
                for k in range(80):
                    buf[b + k] = a if k % 2 else -a
        return len(self.queue)


class Speaker:
    on = False
    until = 0
    played = []

    def begin(self):
        assert not MIC.on, "speaker on while the mic is on (shared G33)"
        self.on = True

    def end(self):
        self.on = False

    def setVolumePercentage(self, v):
        pass

    def playWavFile(self, p):
        self.played.append(os.path.basename(p))
        self.until = CLOCK.ms + 800

    def isPlaying(self):
        return CLOCK.ms < self.until


MIC, SPK = Mic(), Speaker()


def load():
    m5 = types.ModuleType("M5")
    m5.Mic, m5.Speaker = MIC, SPK
    m5.BtnA = types.SimpleNamespace(wasPressed=lambda: False)
    m5.begin = m5.update = lambda: None
    mach = types.ModuleType("machine")
    mach.Pin, mach.PWM = Pin, PWM
    hw = types.ModuleType("hardware")
    hw.RGB = lambda: types.SimpleNamespace(set_color=lambda i, c: None)
    sel = types.ModuleType("select")
    sel.POLLIN = 1
    sel.poll = lambda: types.SimpleNamespace(register=lambda *a: None, poll=lambda t: [])
    sys.modules.update(time=D.make_time(), M5=m5, machine=mach, hardware=hw, select=sel, radio=D.make_radio())
    # motion.py is shared; everything else comes from echo/
    sys.path[:0] = [os.path.join(ROOT, "echo"), os.path.join(ROOT, "door")]
    import main
    main.C.CLIP_DIR = os.path.join(ROOT, "echo", "res") + os.sep
    return main


def run(m, amps):
    pwm.clear()
    deinits.clear()
    SPK.played.clear()
    D.MACHINE.radio.tx.clear()
    MIC.amps = list(amps)
    m.visit()
    return [x for x in D.MACHINE.radio.tx if x != "PING"], [int(d * 20000 / 65535) for _, d in pwm.get(26, [])]


beat = [1500] * 15 + [60] * 8
m = load()
gap = [30] * 60
tx, servo = run(m, gap + beat * 3)
print(tx)
assert tx.index("SLOT OPEN") < tx.index("EYES HAPPY") < tx.index("SLOT CLOSE") < tx.index("DOOR OPEN") < tx.index("DOOR CLOSE")
assert SPK.played == ["password.wav", "ok.wav"], SPK.played
us = lambda deg: 500 + 2000 * deg / 180
assert abs(servo[0] - us(m.C.DOOR_SHUT_DEG)) < 2 and abs(max(servo) - us(m.C.DOOR_OPEN_DEG)) < 2 and abs(servo[-1] - us(m.C.DOOR_SHUT_DEG)) < 2, servo
assert max(abs(a - b) for a, b in zip(servo, servo[1:])) < 40, "servo jumps"
assert 26 in deinits and m.motion.idle(), "servo still powered"
light = [d for _, d in pwm[21]]
assert max(light) > 60000 and len(set(light)) > 50 and light[-1] == 0 and not m.lights.running(), "light show"
for name, amps in (("one beat", gap + beat), ("silence", [])):
    tx, servo = run(m, amps)
    print(name, tx)
    assert "DOOR OPEN" not in tx and not servo and 21 not in pwm, name + ": moved or lit"
assert "SLOT CLOSE" in tx
print("PASS: echo logic checks")
