# Copy to secrets.py (gitignored) and fill in. Copy secrets.py to the Echo:
#   mpremote connect COMx fs cp echo/secrets.py :secrets.py
# The ESP32 only does 2.4 GHz: use the 2.4 GHz SSID.

WIFI_SSID = "your-2g4-ssid"
WIFI_PASS = "your-password"

BACKEND_HOST = "192.168.1.10"   # PC (faster-whisper) or Pi 3 (Vosk)
BACKEND_PORT = 8765
BACKEND_TOKEN = "change-me"     # must match backend/config.toml [server] token

PC_IP = "192.168.1.10"          # where spike_rx.py runs (phase 0)
SPIKE_PORT = 20005              # spike_rx.py listens here
