"""Drive the door unit over USB serial, before the Echo exists (spec 5.5).

    py tools/door_cli.py COM5                      # interactive: type commands
    py tools/door_cli.py COM5 "SLOT OPEN" "EYES HAPPY" --gap 1.5
    py tools/door_cli.py COM5 "CYCLE 50" --wait "DONE CYCLE" --timeout 300

The door unit's main.py reads the same line protocol from USB stdin as from the
Echo's UART. Close mpremote / Thonny / M5Burner first: one program per port.
Do not send Ctrl+C: it stops main.py on the device.
"""
import argparse
import sys
import threading
import time

import serial


def reader(ser, seen, stop):
    buf = b""
    while not stop.is_set():
        try:
            data = ser.read(ser.in_waiting or 1)
        except serial.SerialException:
            print("[port lost]")
            stop.set()
            return
        if not data:
            continue
        buf += data
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            text = line.decode(errors="replace").strip()
            if text:
                print(f"{time.strftime('%H:%M:%S')}  < {text}")
                seen.append(text)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("port")
    ap.add_argument("commands", nargs="*")
    ap.add_argument("--gap", type=float, default=1.0, help="seconds between scripted commands")
    ap.add_argument("--wait", help="after the last command, wait for a reply starting with this")
    ap.add_argument("--timeout", type=float, default=30.0)
    args = ap.parse_args()

    ser = serial.Serial(args.port, 115200, timeout=0.1)
    # Opening the port must not reset the S3R into download mode.
    ser.dtr = False
    ser.rts = False
    seen = []
    stop = threading.Event()
    threading.Thread(target=reader, args=(ser, seen, stop), daemon=True).start()

    def send(line):
        ser.write((line.strip() + "\n").encode())
        print(f"{time.strftime('%H:%M:%S')}  > {line.strip()}")

    try:
        if args.commands:
            for c in args.commands:
                send(c)
                time.sleep(args.gap)
            if args.wait:
                t0 = time.time()
                while not any(s.startswith(args.wait) for s in seen):
                    if time.time() - t0 > args.timeout:
                        print(f"timeout waiting for {args.wait!r}")
                        return 1
                    time.sleep(0.1)
            return 0
        print("type commands (PING, SLOT OPEN, EYES HAPPY, DOOR OPEN ...), empty line or Ctrl+Z to quit")
        while not stop.is_set():
            try:
                line = input()
            except EOFError:
                break
            if not line.strip():
                break
            send(line)
    finally:
        stop.set()
        time.sleep(0.15)
        ser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
