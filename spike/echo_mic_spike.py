# Phase 0 spike, runs on the Atom Echo under UIFlow2 MicroPython.
#
# Question: can MicroPython record gaplessly at 8 kHz, compute 5 ms energies and
# stream every buffer over TCP at the same time, with a stable heap, and come
# back after a speaker clip? Pass -> the Echo firmware is MicroPython. Fail on
# any point -> C++ (echo_cpp/), and NOTES says which point failed.
#
# Deploy (pull the Echo's red 5V wire first if it is fed from the S3R, spec 1.2.3):
#   mpremote connect COMx fs cp echo/secrets.py :secrets.py
#   mpremote connect COMx fs mkdir /flash/res ; fs mkdir /flash/res/audio   (once)
#   mpremote connect COMx fs cp echo/res/mita.wav :/flash/res/audio/mita.wav
#   py spike/spike_rx.py          (on the PC first)
#   mpremote connect COMx run spike/echo_mic_spike.py
#
# Wire format to spike_rx.py, one record per buffer:
#   magic 'S' | seq u32 | ticks_ms u32 | proc_us u16 | heap_kb u16 | emax f32 | 1024 bytes s16le
# A record with seq 0xFFFFFFFF marks the clip (mic off), so the receiver does
# not count that gap as lost audio.

import gc
import time
import struct
import array
import socket
import network
import M5
from M5 import Mic, Speaker

import secrets

RATE = 8000
BUF_BYTES = 1024               # 512 samples = 64 ms
BUF_SAMPLES = BUF_BYTES // 2
SUB = 40                       # 5 ms at 8 kHz
N_BUFS = 3
RUN_S = 600                    # 10 minutes of streaming
KNOCK_TEST_S = 120             # after the clip: knock 20 double knocks
CLIP = "/flash/res/audio/mita.wav"
HEAP_EVERY_MS = 10000

M5.begin()

# --- LED (Echo SK6812 on G27). Missing API: carry on without it.
try:
    from hardware import RGB
    try:
        _rgb = RGB()
    except Exception:
        _rgb = RGB(io=27, n=1, type="SK6812")
except Exception:
    _rgb = None


def led(c):
    if _rgb:
        try:
            _rgb.set_color(0, c)
        except Exception:
            pass


# --- Every buffer allocated once, here.
bufs = [array.array("h", bytes(BUF_BYTES)) for _ in range(N_BUFS)]
hdr = bytearray(1 + 4 + 4 + 2 + 2 + 4)
HDR_FMT = "<cIIHHf"
sub_e = array.array("f", [0.0] * ((BUF_SAMPLES + SUB - 1) // SUB))


def wifi():
    w = network.WLAN(network.STA_IF)
    w.active(True)
    try:
        w.config(pm=w.PM_NONE)  # a napping radio drops data (Nobody Home lesson)
        print("wifi: power save off")
    except Exception as e:
        print("wifi: no PM_NONE in this build:", e)
    if not w.isconnected():
        w.connect(secrets.WIFI_SSID, secrets.WIFI_PASS)
        t0 = time.ticks_ms()
        while not w.isconnected():
            if time.ticks_diff(time.ticks_ms(), t0) > 15000:
                raise RuntimeError("wifi timeout")
            time.sleep_ms(100)
    print("wifi:", w.ifconfig())


def connect():
    s = socket.socket()
    s.connect(socket.getaddrinfo(secrets.PC_IP, secrets.SPIKE_PORT)[0][-1])
    print("tcp: connected to", secrets.PC_IP, secrets.SPIKE_PORT)
    return s


def energies(a):
    # Mean of squares per 5 ms sub-block. Pure Python; the spike measures its cost.
    n = 0
    emax = 0.0
    i = 0
    while i < BUF_SAMPLES:
        j = i + SUB
        if j > BUF_SAMPLES:
            j = BUF_SAMPLES
        acc = 0
        k = i
        while k < j:
            v = a[k]
            acc += v * v
            k += 1
        e = acc / (j - i)
        sub_e[n] = e
        if e > emax:
            emax = e
        n += 1
        i = j
    return emax


def send(sock, seq, ticks, proc_us, emax, payload):
    struct.pack_into(HDR_FMT, hdr, 0, b"S", seq, ticks, proc_us,
                     min(gc.mem_free() // 1024, 65535), emax)
    sock.write(hdr)
    if payload is not None:
        sock.write(payload)


def mic_on():
    Mic.begin()


def play_clip_swap(sock):
    # The proven swap sequence (spec section 3). Mic and speaker share G33.
    Mic.end()
    time.sleep_ms(100)
    Speaker.end()
    time.sleep_ms(50)
    Speaker.begin()
    try:
        Speaker.setVolumePercentage(40)
    except Exception:
        try:
            Speaker.setVolume(100)
        except Exception:
            pass
    try:
        Speaker.playWavFile(CLIP)
        while Speaker.isPlaying():
            time.sleep_ms(10)
    except Exception as e:
        print("clip failed:", e)
    Speaker.end()
    time.sleep_ms(100)
    Mic.begin()
    send(sock, 0xFFFFFFFF, time.ticks_ms(), 0, 0.0, None)  # marker: gap is the clip
    print("clip done, mic back on")


def stream(sock, seconds, seq):
    # Keep two buffers queued in the mic driver while the third is processed.
    queued = []
    free = list(range(N_BUFS))
    for _ in range(2):
        i = free.pop(0)
        Mic.record(bufs[i], RATE, False)
        queued.append(i)
    t_end = time.ticks_add(time.ticks_ms(), seconds * 1000)
    t_heap = time.ticks_ms()
    worst_us = 0
    t_ignore = time.ticks_add(time.ticks_ms(), 1500)  # pop and echo after the clip
    while time.ticks_diff(t_end, time.ticks_ms()) > 0:
        n = Mic.isRecording()
        done = len(queued) - n
        if done <= 0:
            time.sleep_ms(2)
            continue
        for _ in range(done):
            idx = queued.pop(0)
            nxt = free.pop(0)
            Mic.record(bufs[nxt], RATE, False)  # requeue first: no gap
            queued.append(nxt)
            now = time.ticks_ms()
            t0 = time.ticks_us()
            emax = energies(bufs[idx])
            proc = time.ticks_diff(time.ticks_us(), t0)
            if proc > worst_us:
                worst_us = proc
            if time.ticks_diff(now, t_ignore) < 0:
                emax = 0.0
            send(sock, seq, now, min(proc, 65535), emax, bufs[idx])
            seq += 1
            free.append(idx)
        if time.ticks_diff(time.ticks_ms(), t_heap) >= HEAP_EVERY_MS:
            t_heap = time.ticks_ms()
            print("seq", seq, "heap", gc.mem_free(), "worst energy us", worst_us)
            worst_us = 0
    # Drain what is still queued so the next Mic.end() is clean.
    while Mic.isRecording():
        time.sleep_ms(5)
    return seq


def main():
    led(0x000010)
    wifi()
    sock = connect()
    gc.collect()
    print("heap at start", gc.mem_free())
    led(0x001000)
    mic_on()
    seq = stream(sock, RUN_S, 0)
    led(0x101000)
    play_clip_swap(sock)
    print("knock test: 20 double knocks now")
    led(0x100010)
    seq = stream(sock, KNOCK_TEST_S, seq)
    led(0)
    sock.close()
    Mic.end()
    print("spike done, last seq", seq, "heap", gc.mem_free())


main()
