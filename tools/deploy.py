"""Copy the firmware to an Atom, checking every file's hash and retrying.
The Echo's USB serial drops a byte now and then, and a plain mpremote cp dies on it.

    py tools/deploy.py door COM12
    py tools/deploy.py echo COM13
    py tools/deploy.py echo COM13 --only password.wav     # just a new recording
    py tools/deploy.py pull COM13 /flash/x.wav out.wav

Stops the running program, sets boot_option 0 (run main.py at once) and resets.
"""
import argparse
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETS = {
    "door": [("door/%s.py" % m, "/flash/%s.py" % m)
             for m in ("config", "knock", "link", "motion", "radio", "screen", "main")],
    # radio.py and motion.py are shared, they live in door/
    "echo": [("echo/config.py", "/flash/config.py"), ("door/radio.py", "/flash/radio.py"),
             ("door/motion.py", "/flash/motion.py"), ("echo/lights.py", "/flash/lights.py"),
             ("echo/rhythm.py", "/flash/rhythm.py")]
            + [("echo/res/%s.wav" % c, "/flash/res/audio/%s.wav" % c) for c in ("password", "ok", "no")]
            + [("echo/main.py", "/flash/main.py")],
}
HASH = """
import hashlib,binascii
h=hashlib.sha256()
try:
  with open(%r,'rb') as f:
    while 1:
      b=f.read(1024)
      if not b: break
      h.update(b)
  print('H='+binascii.hexlify(h.digest()).decode())
except OSError: print('H=none')
"""


def mp(port, *args):
    try:
        r = subprocess.run([sys.executable, "-m", "mpremote", "connect", port, *args],
                           capture_output=True, text=True, errors="replace", timeout=120)
        return r.returncode, r.stdout + r.stderr
    except subprocess.TimeoutExpired:
        return 1, "timeout"


def remote_hash(port, path):
    for _ in range(4):
        _, out = mp(port, "exec", HASH % path)
        for line in out.splitlines():
            if line.startswith("H=") and len(line.strip()) in (6, 66):
                return line.strip()[2:]
    sys.exit("cannot talk to the board on %s:\n%s" % (port, out[-500:]))


def local_hash(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def copy(port, local, remote, pull=False):
    want = remote_hash(port, remote) if pull else local_hash(local)
    if pull and want == "none":
        sys.exit("no such file on the board: " + remote)
    out = ""
    for attempt in range(10):
        have = (local_hash(local) if os.path.exists(local) else "none") if pull else remote_hash(port, remote)
        if have == want:
            print("ok      " if attempt else "same    ", remote, flush=True)
            return
        src, dst = (":" + remote, local) if pull else (local, ":" + remote)
        _, out = mp(port, "fs", "cp", src, dst)
    sys.exit("FAILED %s\n%s" % (remote, out[-500:]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["door", "echo", "pull"])
    ap.add_argument("port")
    ap.add_argument("paths", nargs="*")
    ap.add_argument("--only", help="deploy only files whose name contains this")
    a = ap.parse_args()
    if a.what == "pull":
        copy(a.port, a.paths[1], a.paths[0], pull=True)
        return
    for local, remote in SETS[a.what]:
        if a.only and a.only not in local:
            continue
        copy(a.port, os.path.join(ROOT, local), remote)
    mp(a.port, "exec", "import esp32; n=esp32.NVS('uiflow'); n.set_u8('boot_option',0); n.commit()")
    mp(a.port, "reset")
    print("reset, running")


if __name__ == "__main__":
    main()
