#!/usr/bin/env python3
"""Constants, palette, paths, and RG35XX H button mappings for Bluetooth Audio Receiver."""

import os

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE_PATH = os.path.join(APP_DIR, "bt_receiver_state.json")
BT_MAIN_CONF = "/etc/bluetooth/main.conf"
BT_HCI_BIN = "/usr/bin/rtk_hciattach"
BT_DAEMON_BIN = "/usr/libexec/bluetooth/bluetoothd"
BT_UART_DEV = "/dev/ttyS1"
BRIGHT_SCRIPT = "/opt/muos/script/device/bright.sh"
BRIGHT_CONF = "/opt/muos/config/settings/general/brightness"
IDLE_INHIBIT_PATH = "/opt/muos/config/system/idle_inhibit"
IS_IDLE_PATH = "/tmp/is_idle"
BATTERY_PATH = "/sys/class/power_supply/axp2202-battery/capacity"

SCREEN_W = 640
SCREEN_H = 480

os.environ.setdefault("XDG_RUNTIME_DIR", "/var/run")
os.environ.setdefault("PIPEWIRE_RUNTIME_DIR", "/var/run")

# Hi-Fi Midnight Studio + Spotify Emerald + Bluetooth Cyan Palette
C_BG          = (10, 14, 24)
C_BG_BOTTOM   = (15, 22, 36)
C_HEADER      = (16, 23, 38)
C_SURFACE     = (20, 29, 46)
C_SURFACE_ALT = (26, 38, 60)
C_CARD_SEL    = (32, 48, 76)
C_BORDER      = (44, 62, 94)
C_BORDER_HI   = (56, 189, 248)
C_BT_BLUE     = (56, 189, 248)
C_BT_DEEP     = (29, 114, 232)
C_SPOTIFY     = (29, 185, 84)
C_SPOTIFY_HI  = (62, 224, 118)
C_AMBER       = (251, 191, 36)
C_RED         = (248, 81, 73)
C_PURPLE      = (167, 139, 250)
C_TEXT        = (241, 245, 249)
C_TEXT_SUB    = (148, 163, 184)
C_TEXT_DIM    = (94, 112, 138)
C_FOOTER      = (12, 18, 30)

# RG35XX H muOS-Keys button indices
BTN_VOL_DOWN = 1
BTN_VOL_UP   = 2
BTN_A        = 3
BTN_B        = 4
BTN_Y        = 5
BTN_X        = 6
BTN_L1       = 7
BTN_R1       = 8
BTN_SELECT   = 9
BTN_START    = 10
BTN_F        = 11
BTN_L3       = 12
BTN_L2       = 13
BTN_R2       = 14
BTN_R3       = 15

SPEAKER_PRESETS = [
    "Anbernic Speaker",
    "RG35XX H Speaker",
    "muOS Hi-Fi",
    "Retro Boombox",
]

# Linear software preamp gains applied directly to the PipeWire bluez_input stream
AMP_PRESETS = [
    (1.0, "1.0x", "0 dB"),
    (1.3, "1.3x", "+2 dB"),
    (1.6, "1.6x", "+4 dB"),
    (2.0, "2.0x", "+6 dB"),
    (2.5, "2.5x", "+8 dB"),
    (3.2, "3.2x", "+10 dB"),
]

# Auto screen-off (Pocket Mode) idle timeouts in seconds (0 = manual [START] only)
AUTO_SCREEN_OFF_PRESETS = [
    (30,  "30 sec"),
    (60,  "1 min"),
    (120, "2 min"),
    (300, "5 min"),
    (0,   "Off (Manual)"),
]

A2DP_SINK_UUID = "0000110b-0000-1000-8000-00805f9b34fb"
AVRCP_UUID = "0000110e-0000-1000-8000-00805f9b34fb"

CODEC_NAMES = {
    0: "SBC",
    1: "MP3",
    2: "AAC",
    4: "ATRAC",
    255: "HD/Opus",
}
