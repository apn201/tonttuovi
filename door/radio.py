# Wireless line link between the door unit and the Echo: ESP-NOW broadcast.
# No router, no passwords, no pairing. The same file runs on both Atoms
# (tools/deploy.py copies it). Carries the same text lines as the UART (spec 5.1).
#
# Broadcasts are not acknowledged, so every line goes out REPEATS times and the
# receiver drops the copies by sender boot id + sequence number.
#
# Packet: "TT" | to: b"D" (door) or b"E" (Echo) | boot u16 | seq u16 | line

import os
import struct
import network

REPEATS = 3
CHANNEL = 1
ALL = b"\xff" * 6
HDR = "<2s1sHH"
HDR_LEN = 7


class Radio:
    def __init__(self, me):
        self.me = me                       # b"D" or b"E"
        self.to = b"E" if me == b"D" else b"D"
        self.ok = False
        self.seq = 0
        self.boot = struct.unpack("<H", os.urandom(2))[0]
        self._peer = None                  # (boot, seq) of the last line taken
        try:
            import espnow
            w = network.WLAN(network.STA_IF)
            w.active(True)
            try:
                w.disconnect()             # a saved network would move the channel
            except Exception:
                pass
            w.config(channel=CHANNEL)
            try:
                w.config(pm=w.PM_NONE)     # a napping radio drops packets
            except Exception as e:
                print("radio: power save stays on:", e)
            self.e = espnow.ESPNow()
            self.e.active(True)
            try:
                self.e.add_peer(ALL)
            except OSError:
                pass                       # already there after a soft reset
            self.ok = True
            print("radio: up, channel", w.config("channel"))
        except Exception as e:
            print("radio: failed:", e)

    def send(self, line):
        if not self.ok:
            return
        self.seq = (self.seq + 1) & 0xFFFF
        p = struct.pack(HDR, b"TT", self.to, self.boot, self.seq) + line.encode()[:64]
        for _ in range(REPEATS):
            try:
                self.e.send(ALL, p, False)
            except OSError:
                pass                       # tx queue full: the other copies may get through

    def poll(self):
        """New lines since the last call."""
        out = []
        if not self.ok:
            return out
        for _ in range(12):                # bounded: never stall the caller's loop
            if not self.e.any():
                break
            _, p = self.e.recv(0)
            if not p or len(p) <= HDR_LEN:
                continue
            magic, to, boot, seq = struct.unpack(HDR, p[:HDR_LEN])
            if magic != b"TT" or to != self.me:
                continue
            if self._peer and self._peer[0] == boot:
                d = (seq - self._peer[1]) & 0xFFFF
                if d == 0 or d > 0x7FFF:
                    continue               # copy of a line already taken
            self._peer = (boot, seq)
            try:
                out.append(bytes(p[HDR_LEN:]).decode().strip())
            except Exception:
                pass
        return out
