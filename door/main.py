# Door unit (AtomS3R). Dumb display and servo driver: the Echo decides.
# One non-blocking ~30 Hz tick: link, servo, screen, button, watchdogs.
# Never time.sleep() inside an animation: it would freeze the UART.

import time
import M5
from M5 import BtnA
from machine import UART

import config as C
from link import Link
from motion import Motion
from screen import Screen

M5.begin()

try:
    uart = UART(C.UART_ID, baudrate=C.UART_BAUD, tx=C.UART_TX, rx=C.UART_RX,
                timeout=0, rxbuf=512)
except Exception as e:
    print("uart failed:", e)
    uart = None

link = Link(uart)
motion = Motion(C.DOOR_SHUT_DEG)      # boot never moves the servo
screen = Screen(M5.Lcd)

pinged = False
last_ready = None
last_rx = None                        # last line from anywhere (Echo or USB)
last_uart_rx = None                   # last line from the Echo
door_open = False
door_opened_at = 0
door_move = None                      # 'OPEN' / 'CLOSE' / 'RATTLE' / None
btn_down_at = None
btn_long_done = False
script = []                           # local sequences: ('cmd', str) / ('wait', ms) / ('idle',)
script_wait_until = None
script_tag = None


# ---------- commands

def door(how, now):
    global door_open, door_opened_at, door_move
    screen.wake()
    if how == "OPEN":
        motion.move_to(C.DOOR_OPEN_DEG, C.DOOR_OPEN_MS_PER_DEG)
        door_open = True
        door_opened_at = now
        screen.set_scene("face")
    elif how == "CLOSE":
        motion.move_to(C.DOOR_SHUT_DEG, C.DOOR_CLOSE_MS_PER_DEG)
        door_open = False
        screen.set_scene("slot")
    elif how == "RATTLE":
        p = motion.pos
        r = C.RATTLE_DEG
        mpd = C.RATTLE_MS_PER_DEG
        motion.sequence([(p + r, mpd), (p - r, mpd), (p + r, mpd), (p - r, mpd), (p, mpd)])
    else:
        return False
    door_move = how
    return True


def run_script(steps, tag):
    global script, script_wait_until, script_tag
    script = list(steps)
    script_wait_until = None
    script_tag = tag


def handle(line, now):
    """One command line. Returns the reply line or None."""
    parts = line.split(" ", 1)
    word = parts[0].upper()
    arg = parts[1].strip() if len(parts) > 1 else ""
    argu = arg.upper()

    if word != "SLEEP":
        screen.wake()

    if word == "PING":
        return "PONG"
    if word == "SLOT":
        if argu not in ("OPEN", "CLOSE", "SLAM"):
            return "ERR SLOT " + argu
        if argu != "OPEN" and screen.shutter >= 1.0 and not screen._sh_moving:
            return "DONE SLOT"  # already shut: nothing to animate
        screen.slot(argu, now)
        return None
    if word == "EYES":
        return None if screen.eyes(argu, now) else "ERR EYES " + argu
    if word == "BLINK":
        screen.blink(now)
        return None
    if word == "TALK":
        try:
            ms = int(arg)
        except ValueError:
            return "ERR TALK " + arg
        if not 0 < ms <= 20000:
            return "ERR TALK " + arg
        screen.talk(ms, now)
        return None
    if word == "DOOR":
        return None if door(argu, now) else "ERR DOOR " + argu
    if word == "SLEEP":
        if door_open:
            door("CLOSE", now)
        screen.sleep(now)
        return None
    if word == "MSG":
        screen.msg(arg, now)
        return None
    if word == "CYCLE":
        try:
            n = int(arg)
        except ValueError:
            return "ERR CYCLE " + arg
        if not 0 < n <= 1000:
            return "ERR CYCLE " + arg
        steps = []
        for i in range(n):
            steps += [("cmd", "MSG cycle %d/%d" % (i + 1, n)), ("cmd", "DOOR OPEN"), ("idle",),
                      ("wait", 1000), ("cmd", "DOOR CLOSE"), ("idle",), ("wait", 1000)]
        run_script(steps, "CYCLE")
        return None
    return "ERR " + word


def echo_connected(now):
    return last_uart_rx is not None and time.ticks_diff(now, last_uart_rx) < C.LINK_TIMEOUT_MS


def step_script(now):
    global script_wait_until, script_tag
    while script:
        kind = script[0][0]
        if kind == "wait":
            if script_wait_until is None:
                script_wait_until = time.ticks_add(now, script[0][1])
            if time.ticks_diff(now, script_wait_until) < 0:
                return
            script_wait_until = None
            script.pop(0)
        elif kind == "idle":
            if motion.busy():
                return
            script.pop(0)
        else:
            reply = handle(script.pop(0)[1], now)
            if reply:
                link.send(reply)
    if script_tag:
        link.send("DONE " + script_tag)
        script_tag = None


def close_all(now, why):
    print("watchdog:", why)
    run_script([], None)
    if door_open:
        door("CLOSE", now)
    if screen.slot_open():
        screen.slot("CLOSE", now)


def button(now):
    global btn_down_at, btn_long_done
    if BtnA.isPressed():
        if btn_down_at is None:
            btn_down_at = now
            btn_long_done = False
        elif not btn_long_done and time.ticks_diff(now, btn_down_at) >= C.BTN_LONG_MS:
            btn_long_done = True
            close_all(now, "long press reset")
            screen.eyes("IDLE", now)
            screen.wake()
            link.send("MSG reset")
    elif btn_down_at is not None:
        if not btn_long_done:
            link.send("BTN")
            if not echo_connected(now):
                # local test cycle: slot open, look around, slot close
                run_script([("cmd", "SLOT OPEN"), ("wait", 3500), ("cmd", "BLINK"),
                            ("wait", 600), ("cmd", "SLOT CLOSE")], "TEST")
        btn_down_at = None


# ---------- main loop

def tick(now):
    global pinged, last_ready, last_rx, last_uart_rx, door_move

    for src, line in link.poll():
        last_rx = now
        if src == "uart":
            last_uart_rx = now
        if line is None:
            link.send("ERR TOOLONG")
            continue
        if line.upper() == "PING":
            pinged = True
        reply = handle(line, now)
        if reply:
            link.send(reply)

    if not pinged and (last_ready is None or time.ticks_diff(now, last_ready) >= C.READY_EVERY_MS):
        last_ready = now
        link.send("READY")

    step_script(now)

    if motion.update(now):
        link.send("DONE DOOR")
        door_move = None

    for w in screen.update(now):
        link.send("DONE " + w)

    button(now)

    # Safety watchdogs, independent of the Echo.
    if door_open and time.ticks_diff(now, door_opened_at) >= C.DOOR_MAX_OPEN_MS:
        close_all(now, "door open too long")
    if (door_open or screen.slot_open()) and not script:
        quiet_since = last_rx if last_rx is not None else 0
        if last_rx is None or time.ticks_diff(now, quiet_since) >= C.LINK_TIMEOUT_MS:
            if not screen._sh_moving or screen._sh_to < 1.0:
                last_rx = now  # once per timeout, not every tick
                close_all(now, "link quiet")


def main():
    print("door unit up")
    nxt = time.ticks_ms()
    while True:
        M5.update()
        now = time.ticks_ms()
        tick(now)
        nxt = time.ticks_add(nxt, C.TICK_MS)
        wait = time.ticks_diff(nxt, time.ticks_ms())
        if wait > 0:
            time.sleep_ms(wait)  # between ticks only, never inside an animation
        else:
            nxt = time.ticks_ms()


if __name__ == "__main__":
    main()
