"""Build the pictures for the element14 post.

    py docs/element14/src/make_figures.py            # charts and diagrams
    py docs/element14/src/make_figures.py <folder>   # also resize the original photos from there
"""
import base64
import os
import subprocess
import sys
import tempfile
import time

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "img")
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
BLUE, INK, MUTED, GRID = "#2a78d6", "#1b1b1a", "#6b6a65", "#e3e2dc"

PHOTOS = [("1.png", "02-cad-front"), ("2.png", "03-cad-back"), ("3.jpg", "04-build-raw"),
          ("4.jpg", "12-rats-nest"), ("5.jpg", "01-door-front"), ("6.jpg", "15-door-in-place"),
          ("7.jpg", "11-cables-behind"), ("8.jpg", "13-corner"), ("9.jpg", "14-shoe-for-scale"),
          ("10.jpg", "05-eyes"), ("11.jpg", "06-hatch")]


def photos(src):
    for f, name in PHOTOS:
        im = Image.open(os.path.join(src, f)).convert("RGB")
        im.thumbnail((1600, 1600))
        im.save(os.path.join(OUT, name + ".jpg"), quality=86)      # no EXIF is written
    im = Image.open(os.path.join(src, "5.jpg")).convert("RGB")
    im.crop((300, 0, 1400, 1100)).resize((600, 600)).save(os.path.join(OUT, "00-thumbnail.jpg"), quality=90)


def svg(name, w, h, body):
    html = os.path.join(OUT, "_tmp.html")
    with open(html, "w", encoding="utf-8") as f:
        f.write("<!doctype html><meta charset=utf-8><style>body{margin:0;background:#fff}"
                "text{font-family:'Segoe UI',Arial,sans-serif;fill:#1b1b1a}.m{fill:#6b6a65}"
                ".c{font-family:Consolas,monospace}.b{font-weight:600}</style>"
                f"<svg width='{w}' height='{h}' viewBox='0 0 {w} {h}' xmlns='http://www.w3.org/2000/svg'>"
                "<defs><marker id='a' viewBox='0 0 10 10' refX='9' refY='5' markerWidth='8' markerHeight='8' "
                "orient='auto-start-reverse'><path d='M0 0L10 5L0 10z' fill='#1b1b1a'/></marker></defs>"
                f"<rect width='{w}' height='{h}' fill='#fff'/>{body}</svg>")
    png = os.path.join(OUT, name + ".png")
    if os.path.exists(png):
        os.remove(png)           # Edge can fail silently: never keep an old picture
    # own profile: a running Edge would otherwise swallow the command
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as prof:
        subprocess.run([EDGE, "--headless", "--user-data-dir=" + prof, "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1.5",
                        f"--window-size={w},{h}", "--screenshot=" + png,
                        "file:///" + html.replace("\\", "/")], check=True, capture_output=True)
        for _ in range(100):     # Edge may return before the picture is written
            if os.path.exists(png) and os.path.getsize(png):
                break
            time.sleep(0.2)
        time.sleep(0.5)
    os.remove(html)
    if not os.path.exists(png):
        sys.exit("Edge did not write " + png)


def t(x, y, s, size=16, cls="", anchor="start"):
    return f"<text x='{x}' y='{y}' font-size='{size}' class='{cls}' text-anchor='{anchor}'>{s}</text>"


def box(x, y, w, h, fill="#f6f5f1", stroke="#1b1b1a", r=10):
    return f"<rect x='{x}' y='{y}' width='{w}' height='{h}' rx='{r}' fill='{fill}' stroke='{stroke}' stroke-width='2'/>"


def wire(pts, color, dash="", width=4):
    d = "M" + " L".join(f"{x} {y}" for x, y in pts)
    return f"<path d='{d}' fill='none' stroke='{color}' stroke-width='{width}' stroke-dasharray='{dash}' stroke-linejoin='round'/>"


def pin(x, y, label, side):
    tx, a = (x - 12, "end") if side == "l" else (x + 12, "start")
    return f"<circle cx='{x}' cy='{y}' r='6' fill='#1b1b1a'/>" + t(tx, y + 5, label, 15, "c", a)


def wiring():
    R, K, Y = "#d03b3b", "#1b1b1a", "#c98500"
    b = ""
    # wires first
    b += wire([(230, 190), (390, 190)], BLUE, width=7) + t(310, 176, "USB-C", 14, "m", "middle")
    b += wire([(230, 520), (390, 520)], "#eb6834", width=7) + t(310, 506, "USB-C", 14, "m", "middle")
    b += wire([(740, 430), (1060, 430)], Y) + t(900, 420, "signal, 50 Hz PWM", 14, "m", "middle")
    b += wire([(740, 480), (1060, 480)], R) + t(800, 470, "5 V", 14, "m", "middle")
    b += wire([(740, 530), (1060, 530)], K) + t(800, 520, "GND", 14, "m", "middle")
    # planned capacitor
    b += wire([(930, 480), (930, 498)], "#6b6a65", "5 4", 2) + wire([(930, 512), (930, 530)], "#6b6a65", "5 4", 2)
    b += wire([(912, 498), (948, 498)], "#6b6a65", "", 3) + wire([(912, 512), (948, 512)], "#6b6a65", "", 3)
    b += t(930, 556, "1000 uF, optional", 14, "m", "middle")
    # LED
    b += wire([(740, 620), (900, 620)], Y, "", 3) + wire([(740, 670), (1010, 670), (1010, 620), (960, 620)], K, "", 3)
    b += "<path d='M900 598 L900 642 L940 620 Z' fill='#d03b3b'/>" + wire([(942, 598), (942, 642)], R, "", 4) + wire([(942, 620), (962, 620)], K, "", 3)
    b += t(1030, 626, "red LED (light show)", 15) + t(1030, 648, "internal resistor", 14, "m")
    # radio
    b += wire([(565, 292), (565, 368)], BLUE, "9 7", 3) + t(582, 327, "ESP-NOW broadcast, channel 1", 15, "b") + t(582, 347, "text lines, no router", 14, "m")
    # blocks
    b += box(50, 110, 180, 480) + t(140, 300, "USB power bank", 18, "b", "middle") + t(140, 325, "5 V", 15, "m", "middle")
    b += t(218, 195, "0.5 A", 14, "c", "end") + t(218, 525, "1 A", 14, "c", "end")
    b += box(390, 90, 350, 200, "#eaf2fc") + t(565, 125, "M5Stack AtomS3R", 20, "b", "middle") + t(565, 149, "behind the door slot", 15, "m", "middle")
    b += t(415, 185, "screen 128x128: hatch and eyes", 15) + t(415, 211, "IMU: knock sensor", 15) + t(415, 237, "button: demo mode, reset", 15) + t(415, 268, "nothing wired to the pins", 14, "m")
    b += box(390, 370, 350, 330, "#fdf1ea") + t(530, 405, "M5Stack Atom Echo", 20, "b", "middle") + t(415, 429, "decides everything", 15, "m")
    b += t(415, 470, "speaker: I2S, G33 clock", 15) + t(415, 496, "mic: PDM, G33 clock", 15) + t(415, 522, "(so never both at once)", 14, "m") + t(415, 560, "RGB LED: G27", 15) + t(415, 586, "button: G39", 15)
    for y, n in ((430, "G26"), (480, "5V"), (530, "GND"), (620, "G21"), (670, "GND")):
        b += pin(740, y, n, "l")
    b += t(752, 396, "Grove port", 14, "m") + t(752, 600, "header", 14, "m")
    b += box(1060, 385, 210, 190) + t(1165, 415, "Fitec FS90 servo", 20, "b", "middle")
    for y, n in ((440, "orange"), (485, "red"), (530, "brown")):
        b += t(1078, y, n, 15, "c")
    b += t(1078, 560, "944 us shut, 1722 us open", 14, "m")
    b += t(50, 50, "Tonttuovi wiring", 26, "b") + t(50, 75, "Two separate USB feeds. Data goes by radio.", 15, "m")
    svg("07-wiring", 1320, 730, b)


def sequence():
    X = [130, 450, 850, 1190]
    b = t(40, 42, "One visit, from knock to closed door", 26, "b")
    names = [("Visitor", ""), ("AtomS3R", "eyes, IMU"), ("Atom Echo", "voice, ears, brain"), ("Servo + LED", "on the Echo")]
    H = 1010
    for x, (n, s) in zip(X, names):
        b += wire([(x, 120), (x, H - 30)], "#c9c8c1", "4 5", 2) + box(x - 100, 66, 200, 54)
        b += t(x, 91, n, 18, "b", "middle") + t(x, 110, s, 13, "m", "middle")

    def msg(y, a, c, s, cls="c", dash=""):
        x0, x1 = X[a], X[c]
        d = 4 if x1 > x0 else -4
        col = BLUE if {a, c} == {1, 2} else INK
        return (f"<line x1='{x0+d}' y1='{y}' x2='{x1-d}' y2='{y}' stroke='{col}' stroke-width='2.5' marker-end='url(#a)'/>"
                + t((x0 + x1) / 2, y - 9, s, 15, cls, "middle"))

    def note(y, i, lines, h=None):
        h = h or 14 + 20 * len(lines)
        o = box(X[i] - 125, y, 250, h, "#fffbe9", "#c9b98a", 6)
        for k, s in enumerate(lines):
            o += t(X[i], y + 22 + 20 * k, s, 14, "", "middle")
        return o
    b += msg(160, 0, 1, "knock knock", "")
    b += note(174, 1, ["700 ms quiet ends the group"])
    b += msg(240, 1, 2, "KNOCK 2")
    b += msg(285, 2, 1, "SLOT OPEN")
    b += note(299, 1, ["hatch slides 250 ms, eyes look around"])
    b += msg(365, 2, 1, "TALK 1166")
    b += msg(405, 2, 0, "\"What's the password?\"", "")
    b += msg(455, 0, 2, "\"Elf sent me\"", "")
    b += note(469, 2, ["500 ms quiet ends the phrase", "2-4 beats in 450-1800 ms = ok"])
    b += msg(560, 2, 1, "EYES HAPPY")
    b += msg(560, 2, 3, "light show", "")
    b += msg(605, 2, 1, "SLOT CLOSE")
    b += msg(645, 1, 2, "DONE SLOT")
    b += msg(690, 2, 3, "944 to 1722 us, 560 ms", "")
    b += note(704, 3, ["door open 4 s"])
    b += msg(775, 2, 3, "1722 to 944 us, 980 ms", "")
    b += msg(820, 2, 1, "EYES IDLE")
    b += box(40, 862, 1260, 104, "#faf9f6", "#c9c8c1", 8)
    b += t(62, 892, "Wrong rhythm:", 15, "b") + t(215, 892, "EYES SQUINT, TALK, SLOT SLAM (60 ms)", 15, "c")
    b += t(62, 919, "6 s of silence:", 15, "b") + t(215, 919, "EYES SLEEPY, SLOT CLOSE", 15, "c")
    b += t(62, 946, "Every 5 s:", 15, "b") + t(215, 946, "PING, answered with PONG. No line for 12 s and the Echo LED goes from blue to purple", 15)
    svg("08-sequence", 1340, H, b)


def rhythm_chart():
    import rhythm_test as rt
    import config as C
    log = os.path.join(ROOT, "tools", "data", "heard_tts_20261215.log")
    envs = [np.array([float(v) for v in l.split()[1:]]) for l in open(log) if l.startswith("env ")]
    # Phrase length as the Echo measured it live, beats counted with today's echo/config.py.
    labels = [l[3:].strip() for l in open(log) if l.startswith("###")]
    lengths = [int(l.split(" ms")[0].split()[-1]) for l in open(log) if l.startswith("heard")]
    res = []
    for label, e, ms in zip(labels, envs, lengths):
        r = rt.Rhythm()
        for k, v in enumerate(e):
            r.env[k] = v
        r.last_loud = ms // C.BLOCK_MS - 1
        res.append((label, r._verdict(), r.beats, r.dur_ms))
        print(*res[-1])
    said = {"elf": "Elf sent me", "hi": "hello", "no": "no"}
    pick = [(1, "normal speed"), (2, "slower voice"), (4, "faster voice"), (6, ""), (7, ""), (8, "slower voice")]
    plt.rcParams.update({"font.family": "Segoe UI", "font.size": 11, "axes.edgecolor": "#b9b8b1"})
    fig, ax = plt.subplots(2, 3, figsize=(13, 7), sharex=True, sharey=True)
    for a, (i, how) in zip(ax.flat, pick):
        label, v, beats, ms = res[i]
        n = ms // C.BLOCK_MS
        e = envs[i]
        sm, acc = [], 0.0
        for k in range(len(e)):
            acc += e[k] - (e[k - C.SMOOTH] if k >= C.SMOOTH else 0)
            sm.append(acc / C.SMOOTH)
        x = np.arange(len(e)) * C.BLOCK_MS
        a.fill_between(x, e, color="#c9c8c1", lw=0)
        a.plot(x[:n], sm[:n], color=BLUE, lw=2.2)
        a.axvline(ms, color=MUTED, lw=1, ls=(0, (4, 3)))
        name = said[label.split("_")[0]]
        a.set_title(f"\"{name}\"" + (f", {how}" if how else ""), loc="left", fontsize=13, color=INK, weight="semibold")
        a.text(0.98, 0.93, f"{'ACCEPTED' if v == 'ok' else 'REJECTED'}\n{beats} beat{'s' if beats != 1 else ''}, {ms} ms",
               transform=a.transAxes, ha="right", va="top", fontsize=12, color=INK)
        a.grid(axis="y", color=GRID, lw=.8)
        a.set_axisbelow(True)
        a.spines[["top", "right", "left"]].set_visible(False)
        a.tick_params(length=0, colors=MUTED)
    for a in ax[1]:
        a.set_xlabel("ms from start of speech", color=MUTED)
    for a in ax[:, 0]:
        a.set_ylabel("loudness (RMS)", color=MUTED)
    ax[0, 0].set_xlim(0, 1800)
    ax[0, 0].set_ylim(0, 1700)
    fig.suptitle("What the Atom Echo heard", x=0.012, ha="left", fontsize=17, weight="semibold", color=INK)
    fig.text(0.012, 0.915, "Grey: loudness in 10 ms blocks. Blue: 90 ms running average, the beats are counted from this. "
             "Dashed: where the phrase ended. Synthesized voice from PC speakers.", color=MUTED)
    fig.tight_layout(rect=(0, 0, 1, 0.91))
    fig.savefig(os.path.join(OUT, "10-rhythm.png"), dpi=125, facecolor="white")


def eyes():
    s = Image.open(os.path.join(ROOT, "sim_out", "contact.png")).convert("RGB")
    cells = [(0, 0, "hatch shut"), (0, 2, "SLOT OPEN, sliding"), (0, 4, "EYES IDLE"), (1, 3, "EYES SQUINT"),
             (1, 4, "EYES HAPPY"), (1, 5, "EYES SHOCK"), (1, 6, "EYES SLEEPY"), (2, 6, "BLINK")]
    W, H, G = 384, 120, 18
    im = Image.new("RGB", (4 * W + 5 * G, 2 * (H + 34) + G * 2), "white")
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype("segoeui.ttf", 20)
    for k, (r, c, name) in enumerate(cells):
        x, y = 6 + 262 * c, 6 + 278 * r
        p = s.crop((x, y + 88, x + 256, y + 168)).resize((W, H), Image.NEAREST)
        px, py = G + (k % 4) * (W + G), G + (k // 4) * (H + 40)
        im.paste(p, (px, py))
        d.text((px, py + H + 3), name, fill=INK, font=f)
    im.save(os.path.join(OUT, "09-eyes-sheet.png"))


def annotated():
    raw = os.path.join(OUT, "04-build-raw.jpg")
    if not os.path.exists(raw):
        return
    data = base64.b64encode(open(raw, "rb").read()).decode()
    k = 1600 / 2000
    b = f"<image href='data:image/jpeg;base64,{data}' width='1600' height='1200'/>"
    for n, (x, y, lx, ly) in enumerate([(1215, 385, 1010, 190), (1195, 600, 1010, 700), (1290, 460, 1480, 330), (1300, 500, 1500, 560),
                                       (1650, 505, 1600, 350), (1750, 415, 1860, 330), (1800, 590, 1890, 560), (200, 400, 200, 200)], 1):
        x, y, lx, ly = (v * k for v in (x, y, lx, ly))
        b += f"<line x1='{lx}' y1='{ly}' x2='{x}' y2='{y}' stroke='#000' stroke-width='6'/><line x1='{lx}' y1='{ly}' x2='{x}' y2='{y}' stroke='#fff' stroke-width='3'/>"
        b += f"<circle cx='{lx}' cy='{ly}' r='26' fill='#fff' stroke='#000' stroke-width='3'/>" + t(lx, ly + 10, n, 28, "b", "middle")
    svg("04-build-annotated", 1600, 800, b)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    if len(sys.argv) > 1:
        photos(sys.argv[1])
    wiring()
    sequence()
    rhythm_chart()
    eyes()
    annotated()
    print("\n".join(sorted(os.listdir(OUT))))
