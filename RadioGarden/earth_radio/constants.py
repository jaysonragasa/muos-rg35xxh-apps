#!/usr/bin/env python3
"""Earth Radio constants, palette, globe style options, and world-tour presets."""

import os

# ---------------------------------------------------------------------------
# Paths & Environment
# ---------------------------------------------------------------------------
APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLACES_PATH = os.path.join(APP_DIR, "places.json")
EARTH_TEX_PATH = os.path.join(APP_DIR, "earth_2048.jpg")
COASTLINES_PATH = os.path.join(APP_DIR, "coastlines.bin")
STATE_PATH = os.path.join(APP_DIR, "garden_state.json")
MPV_SOCK_PATH = "/tmp/radio_garden_mpv.sock"
EARTH_NOW_PATH = "/tmp/earth_radio_now.json"
EARTH_BG_FLAG = "/tmp/earth_radio_bg_keep"
BRIGHT_SCRIPT = "/opt/muos/script/device/bright.sh"
BRIGHT_CONF = "/opt/muos/config/settings/general/brightness"
BATTERY_PATH = "/sys/class/power_supply/axp2202-battery/capacity"

RG_API = "https://radio.garden/api/ara/content"
UA = "AnbernicRadioGlobe/1.0"

SCREEN_W = 640
SCREEN_H = 480

os.environ.setdefault("XDG_RUNTIME_DIR", "/var/run")
os.environ.setdefault("PIPEWIRE_RUNTIME_DIR", "/var/run")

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

# Radio Garden Aesthetic Palette
C_EMERALD   = (34, 255, 136)
C_EMERALD_D = (18, 176, 94)
C_CYAN      = (64, 214, 255)
C_GOLD      = (255, 213, 79)
C_AMBER     = (255, 170, 32)
C_RED       = (255, 75, 92)
C_TEXT      = (244, 248, 252)
C_TEXT_SUB  = (164, 184, 204)
C_TEXT_DIM  = (104, 124, 146)

OSK_QUICK = ["Manila", "Tokyo", "London", "Paris", "New York", "Seoul", "Rio", "Sydney"]
OSK_ROWS = [
    list("QWERTYUIOP"),
    list("ASDFGHJKL-"),
    list("ZXCVBNM ,."),
    ["SPACE", "BKSP", "CLEAR", "GO"],
]
SLEEP_PRESETS = [0, 15, 30, 45, 60]
GLOBE_STYLES = [
    ("outline", "Vector Outline"),
    ("satellite", "Satellite"),
    ("dusk", "Satellite Dusk"),
]
TOUR_PRESETS = [
    (0, "OFF"),
    (5, "5 sec"),
    (10, "10 sec"),
    (15, "15 sec"),
    (30, "30 sec"),
    (60, "1 min"),
    (120, "2 min"),
    (300, "5 min"),
]

