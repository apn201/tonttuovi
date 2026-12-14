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
SERVO_HOLD_MS = 300
DOOR_SHUT_DEG = 20        # set after mounting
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
SLOT_Y0 = 44              # measure after the door is printed
SLOT_Y1 = 84
DOOR_RGB = 0x8B4513       # match the painted door
PLANK_RGB = 0x5E2E0C      # darker lines on the shutter
INSIDE_RGB = 0x0A0604     # dark room behind the slot
EYE_RGB = 0xF4F1E8
PUPIL_RGB = 0x1A1008
BROW_RGB = 0xB8B8B8
SKIN_RGB = 0xE9B48F
CHEEK_RGB = 0xE08A78
NOSE_RGB = 0xD9776A
HAT_RGB = 0xC8102E
HAT_DARK_RGB = 0x8E0B20
TRIM_RGB = 0xF2F2F2
BEARD_RGB = 0xF7F7F2
BEARD_SHADE_RGB = 0xD8D8D0
OUTLINE_RGB = 0x200C04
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
