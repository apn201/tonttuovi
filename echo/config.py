# Atom Echo constants.

# --- Audio
RATE = 8000
BUF_SAMPLES = 480         # 60 ms, six 10 ms blocks
N_BUFS = 3
BLOCK_MS = 10
BLOCK = RATE * BLOCK_MS // 1000
CLIP_DIR = "/flash/res/audio/"
VOLUME_PCT = 40
IGNORE_AFTER_CLIP_MS = 250  # speaker pop and room echo. Longer eats a fast answer

# --- Rhythm check ("Elf sent me": three beats). Levels are RMS of 16-bit samples
FLOOR_START = 100.0
LEVEL_MIN = 150.0         # never react below this
START_RATIO = 3.0         # speech starts this far above the room noise
START_BLOCKS = 4
END_PART = 0.6            # hysteresis: speech ends below start level * this
HANG_MS = 500             # quiet this long ends the password
NO_SPEECH_MS = 6000
LISTEN_MAX_MS = 5000
SMOOTH = 9                # blocks averaged before counting beats, about half a syllable
DIP_DEPTH = 0.7           # a dip to this part of the hump separates two beats
BEAT_MIN_PART = 0.15      # humps quieter than this part of the loudest do not count
LOG_ENV = True            # print the loudness curve of every answer, for tuning
BEATS_MIN = 2             # "sent me" often melts together
BEATS_MAX = 4
DUR_MIN_MS = 450
DUR_MAX_MS = 1800

# --- Door
KNOCKS_MIN = 2
PING_EVERY_MS = 5000
DOOR_ALIVE_MS = 12000     # a line from the door within this = door is there
DOOR_HOLD_MS = 4000

# --- Servo on the Echo's Grove port, same driver as the door unit (door/motion.py).
# Every door move goes to both: G26 here and DOOR lines by radio. So the servo
# works on whichever unit it is plugged into. Keep the angles equal to
# door/config.py.
SERVO_PIN = 26
SERVO_MIN_US = 500
SERVO_MAX_US = 2500
SERVO_HOLD_MS = 150
SERVO_MIN_DEG = 5
SERVO_MAX_DEG = 175
DOOR_SHUT_DEG = 40
DOOR_OPEN_DEG = 110
DOOR_OPEN_MS_PER_DEG = 8
DOOR_CLOSE_MS_PER_DEG = 14

# --- Light show on an accepted password
LIGHT_PIN = 21            # external red LED
LIGHT_FADE_MS = 800
