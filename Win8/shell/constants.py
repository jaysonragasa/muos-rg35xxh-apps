#!/usr/bin/env python3
"""Constants, paths, button indices, and Metro tile grid geometry for Windows 8 Shell."""

import os

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE_PATH = os.path.join(APP_DIR, "win8_state.json")
BOOT_FLAG_PATH = os.path.join(APP_DIR, "boot_manager.enabled")
WIN8_NEXT_ACT_PATH = "/tmp/win8_next_act"
WIN8_RETURN_FLAG = "/tmp/win8_return_on_launcher"
WIN8_FROM_BOOT_FLAG = "/tmp/win8_from_boot"
BATTERY_PATH = "/sys/class/power_supply/axp2202-battery/capacity"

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

# Metro Start Screen Tile Grid Layout
UNIT      = 46
GAP       = 6
GROUP_GAP = 42
GRID_ROWS = 6
GRID_TOP  = 98
GRID_LEFT = 34

SIZE_DIMS = {
    "small":  (1, 1),
    "medium": (2, 2),
    "wide":   (4, 2),
    "large":  (4, 4),
}


def tile_px_size(sz: str) -> tuple[int, int]:
    gw, gh = SIZE_DIMS.get(sz, (2, 2))
    return gw * UNIT + (gw - 1) * GAP, gh * UNIT + (gh - 1) * GAP
