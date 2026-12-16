# Door unit (AtomS3R) constants. Spec sections 5.1-5.4.

# --- Pins
SERVO_PIN = 2          # Grove G2, proven in Nobody Home
UART_ID = 1
UART_TX = 6            # header G6 -> Echo G32
UART_RX = 5            # header G5 <- Echo G26
UART_BAUD = 115200

# --- Servo (port of Nobody Home motion.cpp)
SERVO_MIN_US = 500
SERVO_MAX_US = 2500
SERVO_HOLD_MS = 150
DOOR_SHUT_DEG = 40        # set after mounting
DOOR_OPEN_DEG = 110       # set after mounting
DOOR_OPEN_MS_PER_DEG = 8  # ~0.7 s open
DOOR_CLOSE_MS_PER_DEG = 14
RATTLE_DEG = 4
RATTLE_MS_PER_DEG = 10    # each jerk ~40 ms
SERVO_MIN_DEG = 5
SERVO_MAX_DEG = 175

# --- Screen
W = 128
H = 128
ROTATION = 2              # upside down: the USB cable would hit the door servo otherwise
SLOT_Y0 = 44              # measure after the door is printed
SLOT_Y1 = 84
# Shutter: brushed steel hatch, against the red leather and brass of the door
STEEL_HI_RGB = 0xC4CACF   # where the light hits, upper third
STEEL_RGB = 0x868D94
STEEL_LO_RGB = 0x444A50   # bottom edge
STEEL_DARK_RGB = 0x23272B # grooves, rivet shadows
INSIDE_RGB = 0x0A0604     # dark room behind the slot
EYE_RGB = 0xF4F1E8
PUPIL_RGB = 0x1A1008
BROW_RGB = 0xB8B8B8
BRIGHTNESS = 200          # 0-255 backlight

EYE_CY = (SLOT_Y0 + SLOT_Y1) // 2
EYE_DX = 21               # eye centre distance from screen centre
EYE_RX = 11
EYE_RY = 9
PUPIL_R = 5

FPS = 30
SLOT_OPEN_MS = 250
SLOT_CLOSE_MS = 800
SLOT_SLAM_MS = 60
SHAKE_MS = 180
SHAKE_PX = 2
FADE_MS = 300
BLINK_MS = 140
BLINK_MIN_MS = 3000
BLINK_MAX_MS = 7000
MSG_MS = 2000

# --- Link and watchdogs
LINE_MAX = 64
READY_EVERY_MS = 5000
LINK_TIMEOUT_MS = 60000   # no line while slot or door open: close both slowly
DOOR_MAX_OPEN_MS = 30000
BTN_LONG_MS = 3000
TICK_MS = 33              # ~30 Hz main loop
RADIO = True              # ESP-NOW link to the Echo (radio.py)
ECHO_ALIVE_MS = 15000     # Echo pings every 5 s; silent this long = run the demo instead

# --- IMU knock + standalone demo (only while no Echo is talking)
# The IMU is polled every ~2 ms between ticks (one read is 36 us). A knock is a
# jump in summed |delta accel| between two reads. Rest noise measured on the
# bench: max 0.011 g. Tune KNOCK_THRESH_G with KNOCK_LOG on.
KNOCK_THRESH_G = 0.3     # real knocks on the S3R: 0.8-3.3 g; their ringing and handling: 0.06-0.18 g
KNOCK_LOG = True          # print every hit over the threshold, with its size
KNOCK_DEBOUNCE_MS = 120   # one knock rings for a while: count it once
KNOCK_END_MS = 700        # quiet this long ends a knock group
KNOCKS_MIN = 2            # knocks in a group to wake the elf
KNOCK_MUTE_MS = 600       # ignore the IMU after servo moves and button presses
DEMO = True               # knock -> slot opens; button = correct password
DEMO_LISTEN_MS = 6000     # button within this = accepted, otherwise slam
DEMO_HOLD_MS = 4000       # door stays open this long
