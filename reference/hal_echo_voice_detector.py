import M5
from M5 import *
from hardware import RGB
import time
import random
import gc
import math
from machine import Pin, PWM
rgb = RGB()
SAMPLE_RATE = 8000
CHUNK_SIZE = 2048
SOUND_THRESHOLD = 700
MAX_WAV = 20
listening = True
btn_last = False
ignore_until = 0
# external LED
LED_PIN = 21
led_pin = Pin(LED_PIN, Pin.OUT)
led_pin.value(0)
led_pwm = PWM(led_pin)
led_pwm.freq(1000)
led_pwm.duty(0)
# breathing phase
phase = 0
def setup():
    global phase
    M5.begin()
    # ensure PWM starts working after reboot
    led_pwm.freq(1000)
    led_pwm.duty(500)
    Mic.begin()
    Speaker.begin()
    Speaker.setVolumePercentage(80)
    phase = 0
    set_led_listening()
    print("Voice detector ready")
# ---------------- LED STATES ----------------
def set_led_listening():
    rgb.set_color(0, 0x00aa00)
def set_led_paused():
    rgb.set_color(0, 0x0000aa)
    led_pwm.duty(0)
def set_led_speaking():
    rgb.set_color(0, 0xaa0000)
# ---------------- AUDIO LEVEL ----------------
def rms(buf):
    s = 0
    for i in range(0, len(buf), 2):
        sample = buf[i] | (buf[i+1] << 8)
        if sample >= 32768:
            sample -= 65536
        s += sample * sample
    return (s // (len(buf)//2)) ** 0.5
def listen_once():
    buf = bytearray(CHUNK_SIZE)
    Mic.record(buf, SAMPLE_RATE, False)
    while Mic.isRecording():
        time.sleep_ms(5)
    level = rms(buf)
    print("level:", int(level))
    return level > SOUND_THRESHOLD
# ---------------- SLOW IDLE BREATH ----------------
def idle_breathe():
    global phase
    v = (math.sin(phase) + 1) / 2
    pwm_val = int((0.25 + v * 0.6) * 1023)
    led_pwm.duty(pwm_val)
    phase += 0.02
    if phase > 6.28:
        phase = 0
# ---------------- HAL BREATH ----------------
def breathe(duration_ms):
    global phase
    end = time.ticks_add(time.ticks_ms(), duration_ms)
    while time.ticks_diff(end, time.ticks_ms()) > 0:
        v = (math.sin(phase) + 1) / 2
        pwm_val = int((0.15 + v * 0.85) * 1023)
        led_pwm.duty(pwm_val)
        phase += 0.12
        if phase > 6.28:
            phase = 0
        time.sleep_ms(25)
# ---------------- PLAYBACK ----------------
def play_random():
    global ignore_until
    n = random.randint(1, MAX_WAV)
    if n in (4, 13, 14, 17, 19): n = 1
    filename = "/flash/res/audio/" + str(n) + ".wav"
    print("playing", filename)
    set_led_speaking()
    try:
        Mic.end()
        time.sleep_ms(100)
        Speaker.end()
        time.sleep_ms(50)
        Speaker.begin()
        Speaker.setVolumePercentage(40)
        Speaker.playWavFile(filename)
        while Speaker.isPlaying():
            time.sleep_ms(20)
        Speaker.end()
    except Exception as e:
        print("play error", e)
    breathe(600)
    time.sleep_ms(100)
    Mic.begin()
    set_led_listening()
    ignore_until = time.ticks_ms() + 1500
# ---------------- BUTTON ----------------
def toggle_listening():
    global listening, ignore_until
    listening = not listening
    ignore_until = time.ticks_ms() + 1000
    if listening:
        print("Listening ON")
        set_led_listening()
    else:
        print("Listening OFF")
        set_led_paused()
# ---------------- MAIN LOOP ----------------
def loop():
    global btn_last
    M5.update()
    btn = BtnA.isPressed()
    if btn and not btn_last:
        toggle_listening()
        time.sleep_ms(300)
    btn_last = btn
    if not listening:
        time.sleep_ms(100)
        return
    if time.ticks_ms() < ignore_until:
        idle_breathe()
        return
    if listen_once():
        print("voice detected")
        set_led_speaking()
        breathe(1000)
        play_random()
    else:
        idle_breathe()
    gc.collect()
if __name__ == "__main__":
    setup()
    while True:
        loop()