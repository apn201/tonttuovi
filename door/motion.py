# Door servo, a port of Nobody Home motion.cpp (spec 5.2): 50 Hz, 500-2500 us,
# smoothstep easing, PWM attached only while moving, hold the last pulse 300 ms,
# then deinit and drive the pin low. No hum at rest. Stepped from the main tick.
# Boot never moves: the door is assumed shut and no pulse is sent until a move.

import time
from machine import Pin, PWM
import config


def _clamp(d):
    if d < config.SERVO_MIN_DEG:
        return config.SERVO_MIN_DEG
    if d > config.SERVO_MAX_DEG:
        return config.SERVO_MAX_DEG
    return d


class Motion:
    def __init__(self, assumed_deg):
        self.pos = float(assumed_deg)
        self._pwm = None
        self._segs = []        # queued (target_deg, ms_per_deg)
        self._moving = False
        self._from = self._to = self.pos
        self._start = 0
        self._dur = 0
        self._hold_until = None
        self._pin = Pin(config.SERVO_PIN, Pin.OUT, value=0)  # LOW, no pulses

    # --- low level
    def _write(self, deg):
        self.pos = deg
        us = config.SERVO_MIN_US + (config.SERVO_MAX_US - config.SERVO_MIN_US) * deg / 180.0
        # duty_u16, not duty_ns: on UIFlow2 v1.27 (S3R) the duty_ns= kwarg raises
        # "PWM is inactive" and duty_ns() as a setter is ignored. Measured 2026-12-14.
        # One u16 step at 50 Hz is 0.3 us.
        d = int(us * 65535 // 20000)
        if self._pwm is None:
            # freq and duty in the constructor: the first pulse is already right,
            # no default 5 kHz burst reaches the servo.
            self._pwm = PWM(Pin(config.SERVO_PIN), freq=50, duty_u16=d)
        else:
            self._pwm.duty_u16(d)

    def release(self):
        self._moving = False
        self._segs = []
        self._hold_until = None
        self._from = self._to = self.pos
        if self._pwm is not None:
            try:
                self._pwm.deinit()
            except Exception:
                pass
            self._pwm = None
        # A floating signal line makes some servos twitch.
        self._pin = Pin(config.SERVO_PIN, Pin.OUT, value=0)

    # --- moves
    def move_to(self, deg, ms_per_deg):
        """Eased move from wherever it is now. Interrupts any move or queue."""
        self._segs = []
        self._begin(deg, ms_per_deg)

    def sequence(self, segs):
        """Queue of (deg, ms_per_deg) moves, e.g. a rattle."""
        self._segs = list(segs[1:])
        self._begin(segs[0][0], segs[0][1])

    def _begin(self, deg, ms_per_deg):
        self._from = self.pos
        self._to = float(_clamp(deg))
        self._start = time.ticks_ms()
        self._dur = int(abs(self._to - self._from) * ms_per_deg)
        self._moving = True
        self._hold_until = None
        self._write(self._from)  # first pulse at the current angle: attaching does not jump

    def busy(self):
        return self._moving

    def idle(self):
        """Not moving and the hold is over (servo limp)."""
        return not self._moving and self._hold_until is None

    def update(self, now):
        """Step the easing. Returns True on the tick a move sequence finishes."""
        finished = False
        if self._moving:
            el = time.ticks_diff(now, self._start)
            if el >= self._dur:
                self._write(self._to)
                if self._segs:
                    deg, mpd = self._segs.pop(0)
                    self._begin(deg, mpd)
                else:
                    self._moving = False
                    self._hold_until = time.ticks_add(now, config.SERVO_HOLD_MS)
                    finished = True
            else:
                x = el / self._dur
                e = x * x * (3 - 2 * x)  # smoothstep: slow start, slow stop
                self._write(self._from + (self._to - self._from) * e)
        # Hold the last pulse a moment, then stop the signal: no hum at rest.
        if self._hold_until is not None and time.ticks_diff(now, self._hold_until) >= 0:
            self.release()
        return finished
