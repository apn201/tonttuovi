"""Full flash backup in small chunks with retries, then verify against the chip.
One long esptool read drops bytes on the Echo's FTDI link and starts over; chunks don't.

    py tools/backup_flash.py COM13 backup/atom_echo_original_4MB.bin --mb 4

Restore:  py -m esptool --port COM13 --baud 1500000 write-flash 0 <file>
The image holds NVS (saved Wi-Fi passwords): keep it out of git.
"""
import argparse
import hashlib
import os
import subprocess
import sys
import tempfile

ap = argparse.ArgumentParser()
ap.add_argument("port")
ap.add_argument("out")
ap.add_argument("--mb", type=int, default=4)
ap.add_argument("--baud", default="1500000")
a = ap.parse_args()
if os.path.exists(a.out):
    sys.exit(a.out + " exists: not overwriting a backup")
CHUNK = 0x40000


def esptool(*args):
    return subprocess.run([sys.executable, "-m", "esptool", "--port", a.port, "--baud", a.baud, *args],
                          capture_output=True, text=True, errors="replace")


data = b""
with tempfile.TemporaryDirectory() as d:
    for off in range(0, a.mb << 20, CHUNK):
        for attempt in range(6):
            p = os.path.join(d, f"{off:x}_{attempt}")
            esptool("read-flash", hex(off), hex(CHUNK), p)
            if os.path.exists(p) and os.path.getsize(p) == CHUNK:
                break
            print(f"0x{off:06x} retry {attempt + 1}", flush=True)
        else:
            sys.exit(f"gave up at 0x{off:x}")
        with open(p, "rb") as f:
            data += f.read()
os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
with open(a.out, "wb") as f:
    f.write(data)
print(len(data), "bytes, SHA-256", hashlib.sha256(data).hexdigest().upper(), flush=True)
for attempt in range(5):
    r = esptool("verify-flash", "0", a.out)
    if r.returncode == 0:
        print("verified against the chip")
        break
else:
    sys.exit("VERIFY FAILED\n" + (r.stdout + r.stderr)[-600:])
