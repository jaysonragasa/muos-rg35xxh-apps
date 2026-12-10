#!/usr/bin/env python3
"""WiFi Manager Paths & On-Screen Keyboard Layouts."""

import os

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROFILES_PATH = "/mnt/mmc/MUOS/config/wifi_profiles.json"
APP_PROFILES_PATH = os.path.join(APP_DIR, "wifi_profiles.json")
BACKUP_PROFILES_PATH = "/opt/muos/config/network/saved_profiles.json"
MUOS_NET_CONFIG_DIR = "/opt/muos/config/network"
MUOS_NET_SCRIPT = "/opt/muos/script/system/network.sh"

OSK_ROWS_LOWER = [
    ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "DEL"],
    ["q", "w", "e", "r", "t", "y", "u", "i", "o", "p", "-"],
    ["a", "s", "d", "f", "g", "h", "j", "k", "l", "_", "@"],
    ["SHIFT", "z", "x", "c", "v", "b", "n", "m", ".", "!#"],
    ["SPACE", "CLEAR", "SHOW", "CANCEL", "CONNECT"]
]

OSK_ROWS_UPPER = [
    ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "DEL"],
    ["Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P", "-"],
    ["A", "S", "D", "F", "G", "H", "J", "K", "L", "_", "@"],
    ["shift", "Z", "X", "C", "V", "B", "N", "M", ".", "!#"],
    ["SPACE", "CLEAR", "SHOW", "CANCEL", "CONNECT"]
]

OSK_ROWS_SYMS = [
    ["!", "@", "#", "$", "%", "^", "&", "*", "(", ")", "DEL"],
    ["~", "`", "+", "=", "{", "}", "[", "]", "|", "\\", "/"],
    [":", ";", "\"", "'", "<", ">", "?", ",", ".", "_", "-"],
    ["ABC", "=", "*", "/", "+", "#", "&", "$", "%", "ABC"],
    ["SPACE", "CLEAR", "SHOW", "CANCEL", "CONNECT"]
]

