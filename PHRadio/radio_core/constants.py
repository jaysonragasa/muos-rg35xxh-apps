#!/usr/bin/env python3
"""PH Radio constants, Midnight Studio palette, and RG35XX H button mappings."""

import os

# ---------------------------------------------------------------------------
# Paths & Environment
# ---------------------------------------------------------------------------
APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIONS_PATH = os.path.join(APP_DIR, "stations.json")
PODCASTS_PATH = os.path.join(APP_DIR, "podcasts.json")
TOP_SONGS_PATH = os.path.join(APP_DIR, "top_songs.json")
STATE_PATH = os.path.join(APP_DIR, "user_state.json")
LOGO_CACHE_DIR = os.path.join(APP_DIR, "logos")
ONLINERADIO_BASE = "https://onlineradio.ph"
MPV_SOCK_PATH = "/tmp/ph_radio_mpv.sock"
PH_NOW_PATH = "/tmp/ph_radio_now.json"
PH_BG_FLAG = "/tmp/ph_radio_bg_keep"
PH_SESSION_PATH = "/tmp/alttab/session_ph_radio.json"
PH_THUMB_PATH = "/tmp/alttab/thumb_ph_radio.bmp"
BRIGHT_SCRIPT = "/opt/muos/script/device/bright.sh"
BRIGHT_CONF = "/opt/muos/config/settings/general/brightness"
BATTERY_PATH = "/sys/class/power_supply/axp2202-battery/capacity"

SCREEN_W = 640
SCREEN_H = 480

# Ensure PipeWire / ALSA environment is always present even when launched via SSH
os.environ.setdefault("XDG_RUNTIME_DIR", "/var/run")
os.environ.setdefault("PIPEWIRE_RUNTIME_DIR", "/var/run")

# ---------------------------------------------------------------------------
# Color Palette (Midnight Studio + PH Sun Gold + Electric Cyan)
# ---------------------------------------------------------------------------
C_BG          = (11, 16, 27)
C_HEADER      = (16, 24, 42)
C_SURFACE     = (20, 29, 48)
C_SURFACE_ALT = (25, 36, 58)
C_CARD_SEL    = (30, 46, 78)
C_CARD_PLAY   = (22, 46, 54)
C_BORDER      = (44, 60, 92)
C_BORDER_SEL  = (56, 189, 248)
C_GOLD        = (255, 213, 79)
C_CYAN        = (56, 189, 248)
C_BLUE        = (37, 99, 235)
C_GREEN       = (46, 213, 115)
C_RED         = (255, 71, 87)
C_AMBER       = (255, 165, 2)
C_TEXT        = (241, 245, 249)
C_TEXT_SUB    = (148, 163, 184)
C_TEXT_DIM    = (94, 110, 136)
C_FOOTER      = (13, 19, 33)

# RG35XX H muOS-Keys button indices (confirmed on device)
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

TABS = ["ALL", "PODCAST", "TOP 40", "FAV", "RECENT", "REGION", "GENRE", "BAND"]
BANDS = [
    ("FM Radio", "FM"),
    ("AM Radio", "AM"),
    ("Online Streams", "Online"),
]
SORT_MODES = [
    ("name_asc", "Name A-Z"),
    ("name_desc", "Name Z-A"),
    ("popular", "Popular"),
    ("freq", "Frequency"),
    ("city", "City A-Z"),
]
GROUP_MODES = [
    ("none", "None"),
    ("region", "Region"),
    ("genre", "Genre"),
    ("band", "Band"),
    ("city", "City"),
    ("letter", "A-Z"),
]

OSK_QUICK = ["Manila", "Cebu", "Davao", "OPM", "Love", "News", "Rock"]
OSK_ROWS = [
    list("1234567890"),
    list("QWERTYUIOP"),
    list("ASDFGHJKL."),
    list("ZXCVBNM- /"),
    ["SPACE", "BKSP", "CLEAR", "SEARCH"],
]

SLEEP_PRESETS = [0, 15, 30, 45, 60]
VIS_MODES = [
    ("winamp", "Winamp"),
    ("bars", "Bars"),
    ("wave", "Sine-Wave"),
    ("mirror", "Mirror"),
]

