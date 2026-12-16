# IMU knock detector for the door unit. Stand-in until the Echo's mic detector
# exists, and a second sensor after that. sample() runs every few ms between
# main ticks; update() runs once per tick and returns a finished knock group.

import time
import config as C

try:
    from M5 import Imu
except ImportError:
    Imu = None


class Knock:
    def __init__(self):
        self.ok = Imu is not None
        self._prev = None
        self._hits = 0
        self._last_hit = 0
        self._peak = 0.0
        self._mute_until = 0
        if not self.ok:
            print("knock: no IMU")

    def mute(self, now, ms=C.KNOCK_MUTE_MS):
        """Ignore the IMU for a while (servo moving, button pressed)."""
        until = time.ticks_add(now, ms)
        if time.ticks_diff(until, self._mute_until) > 0:
            self._mute_until = until
        self._prev = None

    def sample(self):
        if not self.ok:
            return
        try:
            a = Imu.getAccel()
        except Exception:
            return
        p = self._prev
        self._prev = a
        if p is None:
            return
        now = time.ticks_ms()
        if time.ticks_diff(now, self._mute_until) < 0:
            return
        d = abs(a[0] - p[0]) + abs(a[1] - p[1]) + abs(a[2] - p[2])
        if d < C.KNOCK_THRESH_G:
            return
        if self._hits and time.ticks_diff(now, self._last_hit) < C.KNOCK_DEBOUNCE_MS:
            if d > self._peak:
                self._peak = d
            return
        self._hits += 1
        self._last_hit = now
        self._peak = d
        if C.KNOCK_LOG:
            print("knock hit %d  %.3f g" % (self._hits, d))

    def update(self, now):
        """Number of knocks in a group that just ended, else 0."""
        if self._hits and time.ticks_diff(now, self._last_hit) >= C.KNOCK_END_MS:
            n = self._hits
            self._hits = 0
            return n
        return 0
