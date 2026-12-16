"""Log the door unit's USB output with timestamps, without resetting it.

    py tools/door_log.py COM12 180          # 180 s, also written to logs/door_<time>.log

Useful while tuning the IMU knock threshold: every hit prints its size in g.
"""
import os
import sys
import time

import serial

port = sys.argv[1]
secs = float(sys.argv[2]) if len(sys.argv) > 2 else 120
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.makedirs(os.path.join(root, "logs"), exist_ok=True)
path = os.path.join(root, "logs", time.strftime("door_%Y%m%d_%H%M%S.log"))
s = serial.Serial(port, 115200, timeout=0.2)
s.dtr = False
s.rts = False
buf = b""
end = time.time() + secs
with open(path, "w", encoding="utf-8") as f:
    while time.time() < end:
        buf += s.read(256)
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            text = line.decode(errors="replace").strip()
            if text and text != "READY":
                out = "%s  %s" % (time.strftime("%H:%M:%S"), text)
                print(out, flush=True)
                f.write(out + "\n")
print("log:", path)
