# Light show for an accepted password: the LED on G21 (wired by Juha) and the
# Echo's own RGB LED. Stepped from the main loop, never sleeps.
#
# Three quickening flashes, then sparkle over a slow swell until stop(), then fade.

import math
import random
import time
from machine import Pin, PWM
import config as C

XMAS = (0x400000, 0x004000, 0x302000, 0x303030)   # red, green, gold, white
FLASHES = ((0, 180), (320, 450), (560, 660))      # ms on from-to


class Lights:
    def __init__(self, led):
        self.led = led                 # main.Led
        # Pin.OUT is needed: without it PWM reports the duty but the pin stays low.
        self.pwm = PWM(Pin(C.LIGHT_PIN, Pin.OUT, value=0), freq=1000, duty_u16=0)
        self._t0 = None
        self._off = None
        self._last = 0
        self._spark = 0.0
        self._next = 0

    def _set(self, v):
        v = max(0.0, min(1.0, v))
        self.pwm.duty_u16(int(v * v * 65535))     # squared: looks even to the eye

    def start(self):
        self._t0 = time.ticks_ms()
        self._off = None
        self._spark = 0.0
        self._next = 0

    def stop(self):
        if self._t0 is not None and self._off is None:
            self._off = time.ticks_ms()

    def running(self):
        return self._t0 is not None

    def update(self, now):
        if self._t0 is None or time.ticks_diff(now, self._last) < 20:
            return
        self._last = now
        t = time.ticks_diff(now, self._t0)
        if t < 700:
            on = False
            for a, b in FLASHES:
                on = on or a <= t < b
            v = 1.0 if on else 0.0
        else:
            if t >= self._next:
                self._spark = 1.0
                self._next = t + random.randint(60, 260)
            self._spark *= 0.82
            v = 0.25 + 0.15 * math.sin(t / 250) + 0.6 * self._spark
        if self._off is not None:
            left = 1.0 - time.ticks_diff(now, self._off) / C.LIGHT_FADE_MS
            if left <= 0:
                self._t0 = None
                self._set(0)
                self.led.set(0)
                return
            v *= left
        self._set(v)
        self.led.set(XMAS[t // 180 % len(XMAS)])
