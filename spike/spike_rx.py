"""Phase 0 receiver, runs on the PC. Start it before the Echo spike.

    py spike/spike_rx.py [--port 20005] [--out logs/spike]

Checks the spike's pass criteria (spec 8, phase 0) and writes:
    <out>/spike_<time>.wav    everything the Echo streamed, gaps filled with silence
    <out>/spike_<time>.csv    one row per buffer: seq, ticks, gap, proc_us, heap_kb, emax
    <out>/spike_<time>.png    5 ms energies, log scale (needs matplotlib)

Stop with Ctrl+C, or it ends when the Echo closes the socket.
"""
import argparse
import csv
import os
import socket
import struct
import sys
import time
import wave

HDR_FMT = "<cIIHHf"
HDR_LEN = struct.calcsize(HDR_FMT)
PAYLOAD = 1024
RATE = 8000
BUF_MS = PAYLOAD // 2 * 1000 // RATE  # 64
MARKER = 0xFFFFFFFF


def recv_exact(conn, n):
    b = bytearray()
    while len(b) < n:
        chunk = conn.recv(n - len(b))
        if not chunk:
            raise EOFError
        b += chunk
    return bytes(b)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=20005)
    ap.add_argument("--out", default="logs/spike")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    base = os.path.join(args.out, f"spike_{stamp}")

    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", args.port))
    srv.listen(1)
    print(f"listening on :{args.port} (allow Python through Windows Firewall, private networks)")
    conn, addr = srv.accept()
    print("echo connected from", addr)

    rows = []
    pcm = bytearray()
    last_seq = None
    last_ticks = None
    lost = 0
    after_clip = False
    clip_at = None  # sample index where the clip happened
    t_print = time.time()
    try:
        while True:
            h = recv_exact(conn, HDR_LEN)
            magic, seq, ticks, proc_us, heap_kb, emax = struct.unpack(HDR_FMT, h)
            if magic != b"S":
                print("bad magic, stream out of sync")
                break
            if seq == MARKER:
                after_clip = True
                clip_at = len(pcm) // 2
                last_ticks = None
                print("clip marker")
                continue
            data = recv_exact(conn, PAYLOAD)
            gap_ms = None if last_ticks is None else (ticks - last_ticks) & 0xFFFFFFFF
            if last_seq is not None and seq != last_seq + 1:
                missing = seq - last_seq - 1
                lost += missing
                pcm += bytes(PAYLOAD * max(missing, 0))
                print(f"LOST {missing} buffer(s) before seq {seq}")
            pcm += data
            rows.append((seq, ticks, gap_ms, proc_us, heap_kb, emax, int(after_clip)))
            last_seq, last_ticks = seq, ticks
            if time.time() - t_print > 10:
                t_print = time.time()
                print(f"seq {seq}  heap {heap_kb} KB  proc {proc_us} us  lost {lost}")
    except (EOFError, ConnectionError):
        print("echo closed the connection")
    except KeyboardInterrupt:
        print("stopped")
    finally:
        conn.close()
        srv.close()

    if not rows:
        print("no data")
        return 1

    with open(base + ".csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["seq", "ticks_ms", "gap_ms", "proc_us", "heap_kb", "emax", "after_clip"])
        w.writerows(rows)
    with wave.open(base + ".wav", "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(bytes(pcm))

    report(rows, lost, base)
    plot(pcm, clip_at, base)
    print("wrote", base + ".csv/.wav/.png")
    return 0


def report(rows, lost, base):
    gaps = [r[2] for r in rows if r[2] is not None]
    procs = [r[3] for r in rows]
    heaps = [r[4] for r in rows]
    off = [g for g in gaps if abs(g - BUF_MS) > 5]
    secs = len(rows) * BUF_MS / 1000
    resumed = any(r[6] for r in rows)
    gaps_sorted = sorted(gaps) or [0]
    p99 = gaps_sorted[int(len(gaps_sorted) * 0.99) - 1] if len(gaps_sorted) > 1 else gaps_sorted[0]
    checks = [
        ("no missing buffers", lost == 0, f"lost {lost} of {len(rows) + lost}"),
        # Polling adds jitter to when we *see* a buffer finish; the stricter check is
        # that no gap is long enough to be a dropped buffer (>= 2 x 64 ms).
        ("buffer timing 64 +-5 ms", len(off) <= len(gaps) * 0.01 and max(gaps or [0]) < 2 * BUF_MS,
         f"{len(off)} of {len(gaps)} outside, max {max(gaps or [0])} ms, p99 {p99} ms"),
        ("energy maths well inside 64 ms", max(procs) < 32000,
         f"max {max(procs) / 1000:.1f} ms, mean {sum(procs) / len(procs) / 1000:.1f} ms"),
        ("heap stable and > 30 KB", min(heaps) > 30 and heaps[-1] >= heaps[len(heaps) // 10] - 4,
         f"min {min(heaps)} KB, start {heaps[0]} KB, end {heaps[-1]} KB"),
        ("recording resumed after clip", resumed, "yes" if resumed else "no buffers after the clip"),
    ]
    lines = [f"Phase 0 spike, {secs / 60:.1f} min of audio"]
    for name, ok, detail in checks:
        lines.append(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    lines.append("  CHECK BY EYE  20 double knocks visible in the energy plot after the clip")
    text = "\n".join(lines)
    print(text)
    with open(base + "_report.txt", "w") as f:
        f.write(text + "\n")


def plot(pcm, clip_at, base):
    try:
        import numpy as np
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("no numpy/matplotlib: skipping plot")
        return
    x = np.frombuffer(bytes(pcm), dtype="<i2").astype(np.float64)
    sub = 40
    n = len(x) // sub
    e = (x[: n * sub].reshape(n, sub) ** 2).mean(axis=1) + 1.0
    t = np.arange(n) * sub / RATE
    fig, axes = plt.subplots(2, 1, figsize=(14, 7))
    axes[0].semilogy(t, e, lw=0.4)
    axes[0].set_title("5 ms energy, whole run")
    if clip_at is not None:
        axes[0].axvline(clip_at / RATE, color="r", lw=1, label="clip")
        axes[0].legend()
        k0 = clip_at // sub
        axes[1].semilogy(t[k0:], e[k0:], lw=0.6)
        axes[1].set_title("after the clip: knock test")
    else:
        axes[1].semilogy(t[-n // 10:], e[-n // 10:], lw=0.6)
        axes[1].set_title("last 10 %")
    for a in axes:
        a.set_xlabel("s")
        a.grid(True, which="both", alpha=0.3)
    fig.tight_layout()
    fig.savefig(base + ".png", dpi=110)


if __name__ == "__main__":
    sys.exit(main())
