#!/usr/bin/env python3
"""Constants, RG35XX H button indices, and configuration presets for Sea Simulator."""

import os

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE_PATH = os.path.join(APP_DIR, "seasim_state.json")
LUT_CACHE_PATH = os.path.join(APP_DIR, "sea_noise_lut_v2.bin")
BATTERY_PATH = "/sys/class/power_supply/axp2202-battery/capacity"

SCREEN_W = 640
SCREEN_H = 480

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

# Crisp pixel simulation resolution modes (1 = Native 640x480 per-pixel, 2..4 = Stylized pixel-art)
PIXEL_SCALES = [
    (1.0, "1x Native (640x480)"),
    (2.0, "2x Pixel (320x240)"),
    (3.0, "3x Retro (213x160)"),
    (4.0, "4x Chunky (160x120)"),
]

MAX_RIPPLES = 6
MAX_EDDIES = 3
