# Slot shutter and the eyes behind it (spec 5.3). Drawn shapes, no bitmaps.
# The shutter is a riveted steel hatch that slides sideways out of the slot band.
# Behind it and in the open door: dark room, eyes in the band. No face.
# Everything is drawn into one full-screen canvas and pushed once per frame,
# only while something moves. Without a canvas it draws straight to the LCD.

import time
import math
import random
import config as C

# Lid targets per mode: (top fraction, bottom fraction, top-lid inner slant px,
# brow inner dy, brow outer dy, happy bottom lid)
MODES = {
    "IDLE":   (0.28, 0.10, 4, -2, -8, False),
    "SQUINT": (0.40, 0.22, 3, 0, -6, False),
    "HAPPY":  (0.12, 0.50, 0, -9, -7, True),
    "SHOCK":  (0.00, 0.00, 0, -13, -11, False),
    "SLEEPY": (0.70, 0.12, 0, -6, -6, False),
}
LOOK_DX = {"L": -5, "R": 5, "C": 0}


def blend(a, b, t):
    """Colour a at t=0, b at t=1."""
    if t <= 0:
        return a
    if t >= 1:
        return b
    ar, ag, ab = (a >> 16) & 255, (a >> 8) & 255, a & 255
    br, bg, bb = (b >> 16) & 255, (b >> 8) & 255, b & 255
    return (int(ar + (br - ar) * t) << 16) | (int(ag + (bg - ag) * t) << 8) | int(ab + (bb - ab) * t)


# Brushed streaks on the steel: x, y from the top of the band, length, lighter?
STREAKS = ((4, 10, 34, 1), (52, 12, 40, 1), (96, 11, 28, 0), (14, 15, 22, 0), (78, 17, 44, 1),
           (30, 21, 18, 0), (2, 25, 30, 1), (88, 24, 26, 0), (46, 29, 36, 0), (100, 28, 24, 1))


def approach(v, target, rate):
    d = target - v
    if abs(d) < 0.01:
        return target
    return v + d * rate


class Screen:
    def __init__(self, lcd):
        self.lcd = lcd
        self.g = None
        lcd.setRotation(C.ROTATION)  # before the canvas is made
        try:
            lcd.setBrightness(C.BRIGHTNESS)
        except Exception:
            pass
        for args in ((C.W, C.H, 16, True), (C.W, C.H, 16), (C.W, C.H)):
            try:
                self.g = lcd.newCanvas(*args)
                break
            except Exception:
                self.g = None
        self.canvas = self.g is not None
        if not self.canvas:
            self.g = lcd
        print("screen: canvas" if self.canvas else "screen: no canvas, drawing direct")

        # Row colours of the band, worked out once.
        n = C.SLOT_Y1 - C.SLOT_Y0
        self._steel = []
        for i in range(n):
            t = i / (n - 1)
            self._steel.append(blend(C.STEEL_RGB, C.STEEL_HI_RGB, 1 - abs(t - 0.25) / 0.25) if t < 0.5
                               else blend(C.STEEL_RGB, C.STEEL_LO_RGB, (t - 0.5) * 2))

        self.shutter = 1.0           # 1 = shut, 0 = open
        self._sh_from = 1.0
        self._sh_to = 1.0
        self._sh_start = 0
        self._sh_dur = 0
        self._sh_moving = False
        self._shake_until = None
        self._fade = 0.0             # eyes 0 = invisible, 1 = full
        self._fade_start = None
        self.mode = "IDLE"
        self.top = MODES["IDLE"][0]
        self.bot = MODES["IDLE"][1]
        self.px = 0.0
        self.py = 0.0
        self._px_t = 0.0
        self._py_t = 0.0
        self._looks = []             # [(at_ms, dx)] scripted look-around
        self._blink_start = None
        self._next_blink = self._rand_blink(time.ticks_ms())
        self._next_drift = time.ticks_ms()
        self._talk_until = None
        self._talk_start = 0
        self._msg = None
        self._msg_until = None
        self.asleep = False
        self._dirty = True

    # ---------- commands
    def slot(self, how, now):
        if how == "OPEN":
            self._shutter_to(0.0, C.SLOT_OPEN_MS, now)
            if self._fade < 1:
                self._fade_start = time.ticks_add(now, -int(self._fade * C.FADE_MS))
            self._looks = [(time.ticks_add(now, 350), "L"), (time.ticks_add(now, 900), "R"),
                           (time.ticks_add(now, 1450), "C")]
        elif how == "CLOSE":
            self._shutter_to(1.0, C.SLOT_CLOSE_MS, now)
        elif how == "SLAM":
            self._shutter_to(1.0, C.SLOT_SLAM_MS, now)
            self._shake_until = time.ticks_add(now, C.SLOT_SLAM_MS + C.SHAKE_MS)
        else:
            return False
        return True

    def _shutter_to(self, target, full_ms, now):
        self._sh_from = self.shutter
        self._sh_to = target
        self._sh_start = now
        # Duration scales with the distance left: a slam from half open is half as long.
        self._sh_dur = int(full_ms * abs(target - self.shutter))
        self._sh_moving = True
        self._dirty = True

    def eyes(self, mode, now):
        parts = mode.split()
        if parts[0] == "LOOK":
            if len(parts) != 2 or parts[1] not in LOOK_DX:
                return False
            self._looks = []
            self._px_t = LOOK_DX[parts[1]]
            self._py_t = 0
            if self.mode not in ("IDLE", "SQUINT"):
                self.mode = "IDLE"
        elif len(parts) == 1 and parts[0] in MODES:
            self.mode = parts[0]
            if self.mode != "IDLE":
                self._py_t = -2 if self.mode == "SLEEPY" else 0
        else:
            return False
        self._dirty = True
        return True

    def blink(self, now):
        self._blink_start = now
        self._dirty = True

    def talk(self, ms, now):
        self._talk_start = now
        self._talk_until = time.ticks_add(now, ms)
        self._dirty = True

    def msg(self, text, now):
        self._msg = text[:20]
        self._msg_until = time.ticks_add(now, C.MSG_MS)
        self._dirty = True

    def sleep(self, now):
        self.slot("CLOSE", now)
        self.shutter = 1.0
        self._sh_moving = False
        self._fade = 0.0
        self.asleep = True
        self._render(now)
        self._push()
        try:
            self.lcd.setBrightness(0)
        except Exception:
            pass

    def wake(self):
        if self.asleep:
            self.asleep = False
            try:
                self.lcd.setBrightness(C.BRIGHTNESS)
            except Exception:
                pass
            self._dirty = True

    def slot_open(self):
        return self.shutter < 0.999 or self._sh_moving

    # ---------- per tick
    def _rand_blink(self, now):
        return time.ticks_add(now, random.randint(C.BLINK_MIN_MS, C.BLINK_MAX_MS))

    def update(self, now):
        """Advance animations, draw and push if anything changed.
        Returns a list of finished command words, e.g. ['SLOT']."""
        done = []
        anim = False

        if self._sh_moving:
            el = time.ticks_diff(now, self._sh_start)
            if el >= self._sh_dur:
                self.shutter = self._sh_to
                self._sh_moving = False
                done.append("SLOT")
                if self.shutter >= 1.0:
                    self._fade = 0.0
                    self._fade_start = None
                    self._looks = []
            else:
                x = el / self._sh_dur
                if self._sh_dur > 100:
                    x = x * x * (3 - 2 * x)
                self.shutter = self._sh_from + (self._sh_to - self._sh_from) * x
            anim = True

        if self._shake_until is not None:
            if time.ticks_diff(now, self._shake_until) >= 0:
                self._shake_until = None
            anim = True

        if self._fade_start is not None:
            f = time.ticks_diff(now, self._fade_start) / C.FADE_MS
            if f >= 1:
                f = 1.0
                self._fade_start = None
            self._fade = f
            anim = True

        visible = self.shutter < 0.999
        if visible and not self.asleep:
            # scripted look-around after SLOT OPEN
            while self._looks and time.ticks_diff(now, self._looks[0][0]) >= 0:
                self._px_t = LOOK_DX[self._looks.pop(0)[1]]
            # idle pupil drift
            if self.mode == "IDLE" and not self._looks and time.ticks_diff(now, self._next_drift) >= 0:
                self._next_drift = time.ticks_add(now, random.randint(900, 2200))
                if abs(self._px_t) < 3:
                    self._px_t = random.randint(-2, 2)
                    self._py_t = random.randint(-1, 1)
            # random blink
            if time.ticks_diff(now, self._next_blink) >= 0:
                self._blink_start = now
                self._next_blink = self._rand_blink(now)

            m = MODES[self.mode]
            nt = approach(self.top, m[0], 0.35)
            nb = approach(self.bot, m[1], 0.35)
            npx = approach(self.px, self._px_t, 0.3)
            npy = approach(self.py, self._py_t, 0.3)
            if nt != self.top or nb != self.bot or npx != self.px or npy != self.py:
                anim = True
            self.top, self.bot, self.px, self.py = nt, nb, npx, npy
            if self._blink_start is not None or self._talk_until is not None:
                anim = True

        if self._talk_until is not None and time.ticks_diff(now, self._talk_until) >= 0:
            self._talk_until = None
            anim = True
        if self._msg_until is not None and time.ticks_diff(now, self._msg_until) >= 0:
            self._msg_until = None
            self._msg = None
            anim = True

        if (anim or self._dirty) and not self.asleep:
            self._render(now)
            self._push()
            self._dirty = False
        return done

    def _push(self):
        if self.canvas:
            self.g.push(0, 0)

    # ---------- drawing
    def _render(self, now):
        g = self.g
        ox = 0
        if self._shake_until is not None:
            ox = C.SHAKE_PX if (time.ticks_ms() // 30) % 2 else -C.SHAKE_PX
        g.fillRect(0, C.SLOT_Y0, C.W, C.SLOT_Y1 - C.SLOT_Y0, C.INSIDE_RGB)
        if self.shutter < 0.999 and self._fade > 0:
            self._draw_eyes(g, now, C.INSIDE_RGB, self._fade, ox)
        # Black outside the band, drawn after the eyes so no lid shape spills out.
        g.fillRect(0, 0, C.W, C.SLOT_Y0, 0)
        g.fillRect(0, C.SLOT_Y1, C.W, C.H - C.SLOT_Y1, 0)
        self._draw_shutter(g, ox)
        if self._msg:
            g.fillRect(0, C.EYE_CY - 6, C.W, 13, 0)
            try:
                g.setTextColor(0xFFFFFF, 0)
                g.drawString(self._msg, 2, C.EYE_CY - 4)
            except Exception:
                pass

    def _draw_shutter(self, g, ox):
        # Slides sideways: shut covers the band, opening moves it out to the right.
        y0, y1 = C.SLOT_Y0, C.SLOT_Y1
        x0 = int(round((1 - self.shutter) * C.W)) + ox
        if x0 >= C.W:
            return
        dark, hi = C.STEEL_DARK_RGB, C.STEEL_HI_RGB
        y = y0
        for c in self._steel:
            g.fillRect(x0, y, C.W - x0, 1, c)
            y += 1
        for x, sy, n, light in STREAKS:
            g.fillRect(x0 + x, y0 + sy, n, 1, blend(self._steel[sy], hi if light else dark, 0.25))
        # grooves between the plate and the riveted rails
        for yg in (y0 + 8, y1 - 10):
            g.fillRect(x0, yg, C.W - x0, 1, dark)
            g.fillRect(x0, yg + 1, C.W - x0, 1, hi)
        # rivets on both rails: shadow, head, glint
        for x in range(x0 + 10, C.W + 3, 18):
            for yr in (y0 + 4, y1 - 5):
                g.fillCircle(x + 1, yr + 1, 2, dark)
                g.fillCircle(x, yr, 2, C.STEEL_RGB)
                g.fillRect(x - 1, yr - 1, 2, 1, 0xFFFFFF)
        # leading edge: bright bevel, then shadow over whatever is behind
        g.fillRect(x0, y0, 1, y1 - y0, hi)
        g.fillRect(x0 + 1, y0, 1, y1 - y0, dark)
        if x0 > 3:
            g.fillRect(x0 - 3, y0, 3, y1 - y0, 0)

    def _lids(self, now):
        top, bot = self.top, self.bot
        if self._blink_start is not None:
            el = time.ticks_diff(now, self._blink_start)
            if el >= C.BLINK_MS:
                self._blink_start = None
            else:
                b = 1 - abs(2 * el / C.BLINK_MS - 1)  # 0 -> 1 -> 0
                top = max(top, b * 1.02)
        if self._talk_until is not None:
            ph = time.ticks_diff(now, self._talk_start) / 90.0
            top = min(1.0, top + 0.14 * abs(math.sin(ph)))
        return top, bot

    def _draw_eyes(self, g, now, surround, fade, ox=0):
        top, bot = self._lids(now)
        m = MODES[self.mode]
        slant, brow_in, brow_out, happy = m[2], m[3], m[4], m[5]
        white = blend(surround, C.EYE_RGB, fade)
        pupil = blend(surround, C.PUPIL_RGB, fade)
        brow = blend(surround, C.BROW_RGB, fade)
        cy = C.EYE_CY
        rx, ry = C.EYE_RX, C.EYE_RY
        for side in (-1, 1):
            cx = C.W // 2 + side * C.EYE_DX + ox
            inner = -side  # direction towards the nose
            g.fillEllipse(cx, cy, rx, ry, white)
            g.fillCircle(int(cx + self.px), int(cy + self.py), C.PUPIL_R, pupil)
            # top lid, inner corner lower: grumpy
            yl = cy - ry - 1 + int(top * (2 * ry + 2))
            g.fillRect(cx - rx - 1, cy - ry - 2, 2 * rx + 3, yl - (cy - ry - 2), surround)
            if slant and top < 0.98:
                xi = cx + inner * (rx + 1)
                xo = cx - inner * (rx + 1)
                g.fillTriangle(xo, yl, xi, yl, xi, yl + slant, surround)
            # bottom lid
            if happy:
                ty = cy + ry - int(bot * 2 * ry)
                g.fillEllipse(cx, ty + ry + 1, rx + 3, ry + 1, surround)
            elif bot > 0:
                yb = cy + ry + 1 - int(bot * (2 * ry + 2))
                g.fillRect(cx - rx - 1, yb, 2 * rx + 3, cy + ry + 2 - yb, surround)
            # brow: a thick slanted bar
            xi = cx + inner * (rx - 1)
            xo = cx - inner * (rx + 2)
            yi = cy - ry + brow_in
            yo = cy - ry + brow_out
            g.fillTriangle(xo, yo, xi, yi, xi, yi + 3, brow)
            g.fillTriangle(xo, yo, xo, yo + 3, xi, yi + 3, brow)
