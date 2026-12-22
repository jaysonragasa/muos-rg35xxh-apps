#!/usr/bin/env python3
"""Constants, paths, RG35XX H input codes, hotkey presets, and palette for Task Switcher."""

import os

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APPS_ROOT = "/mnt/mmc/MUOS/application"

# Persistent config on SD card
CONFIG_PATH = os.path.join(APP_DIR, "switcher_config.json")
DAEMON_ENABLED_FLAG = os.path.join(APP_DIR, "daemon.enabled")

# Runtime ephemeral IPC directory (/tmp/alttab)
RUNTIME_DIR = "/tmp/alttab"
TASKS_PATH = os.path.join(RUNTIME_DIR, "tasks.json")
CURRENT_APP_PATH = os.path.join(RUNTIME_DIR, "current_app.json")
TRIGGER_PATH = os.path.join(RUNTIME_DIR, "trigger")
NEXT_ACT_PATH = os.path.join(RUNTIME_DIR, "next_act")
NEXT_APP_PATH = os.path.join(RUNTIME_DIR, "next_app")
DAEMON_PID_PATH = os.path.join(RUNTIME_DIR, "daemon.pid")
DAEMON_LOG_PATH = os.path.join(RUNTIME_DIR, "daemon.log")

# Live audio IPC paths for background services
PH_RADIO_SOCK = "/tmp/ph_radio_mpv.sock"
PH_RADIO_NOW = "/tmp/ph_radio_now.json"
PH_RADIO_BG_FLAG = "/tmp/ph_radio_bg_keep"

EARTH_RADIO_SOCK = "/tmp/radio_garden_mpv.sock"
EARTH_RADIO_NOW = "/tmp/earth_radio_now.json"
EARTH_RADIO_BG_FLAG = "/tmp/earth_radio_bg_keep"

BT_AUDIO_NOW = "/tmp/bt_audio_now.json"

SCREEN_W = 640
SCREEN_H = 480

# RG35XX H SDL2 muOS-Keys button indices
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

# Verified RG35XX H Linux evdev keycodes (EV_KEY)
EV_A      = 304
EV_B      = 305
EV_Y      = 306
EV_X      = 307
EV_L1     = 308
EV_R1     = 309
EV_SELECT = 310
EV_START  = 311
EV_MENU   = 312
EV_L2     = 314
EV_R2     = 315

# Configurable global ALT+TAB hotkey combos (evdev keycode tuples)
HOTKEY_PRESETS = [
    ("menu_r1",    "MENU + R1",         (EV_MENU, EV_R1)),
    ("menu_l1",    "MENU + L1",         (EV_MENU, EV_L1)),
    ("menu_sel",   "MENU + SELECT",     (EV_MENU, EV_SELECT)),
    ("select_r1",  "SELECT + R1",       (EV_SELECT, EV_R1)),
]

# Quick background media control hotkey (MENU + Y = Play/Pause without leaving current app)
MEDIA_PAUSE_COMBO = (EV_MENU, EV_Y)

# Dark Fluent / Switch-OS Glass Palette
C_BG          = (9, 13, 24)
C_BG_GRAD     = (15, 24, 44)
C_CARD        = (20, 30, 50)
C_CARD_SEL    = (28, 44, 74)
C_CARD_BORDER = (52, 74, 112)
C_ACCENT      = (56, 189, 248)
C_ACCENT_DIM  = (24, 102, 152)
C_GREEN       = (46, 213, 115)
C_GOLD        = (255, 213, 79)
C_RED         = (244, 63, 94)
C_PURPLE      = (168, 85, 247)
C_TEXT        = (244, 248, 255)
C_TEXT_SUB    = (154, 174, 202)
C_TEXT_DIM    = (92, 112, 142)
C_BAR         = (12, 19, 34)
C_PILL        = (24, 38, 64)

# Metadata for known apps (script matcher, accent color, category badge, supports SIGUSR1 yield)
KNOWN_APPS = {
    "PH Radio": {
        "slug": "ph_radio",
        "script": "ph_radio.py",
        "color": (37, 99, 235),
        "badge": "RADIO",
        "sigusr1": True,
        "audio_probe": "ph_radio",
    },
    "Earth Radio": {
        "slug": "earth_radio",
        "script": "radio_garden.py",
        "color": (16, 185, 129),
        "badge": "3D GLOBE",
        "sigusr1": True,
        "audio_probe": "earth_radio",
    },
    "Bluetooth Audio Receiver": {
        "slug": "bt_audio",
        "script": "bt_receiver.py",
        "color": (59, 130, 246),
        "badge": "BT AUDIO",
        "sigusr1": True,
        "audio_probe": "bt_audio",
    },
    "Sea Simulator": {
        "slug": "sea_sim",
        "script": "sea_sim.py",
        "color": (6, 182, 212),
        "badge": "GLES2",
        "sigusr1": False,
    },
    "MuOS Live Tiles": {
        "slug": "muos_live_tiles",
        "script": "win8.py",
        "color": (0, 120, 215),
        "badge": "SHELL",
        "sigusr1": False,
    },
    "Win3.1.Clone": {
        "slug": "win31_clone",
        "script": "win31.py",
        "color": (0, 128, 128),
        "badge": "DESKTOP",
        "sigusr1": False,
    },
    "File Explorer": {
        "slug": "file_explorer",
        "script": "file_explorer.py",
        "color": (245, 158, 11),
        "badge": "FILES",
        "sigusr1": False,
    },
    "Boxart Scraper": {
        "slug": "boxart_scraper",
        "script": "boxart_scraper.py",
        "color": (139, 92, 246),
        "badge": "TOOLS",
        "sigusr1": False,
    },
    "WiFi Manager": {
        "slug": "wifi_manager",
        "script": "wifi_manager.py",
        "color": (14, 165, 233),
        "badge": "NETWORK",
        "sigusr1": False,
    },
    "Modern Web Browser": {
        "slug": "web_browser",
        "script": "browser.py",
        "color": (99, 102, 241),
        "badge": "WEB",
        "sigusr1": False,
    },
    "GTA 3D": {
        "slug": "gta3d",
        "script": "gta3d.py",
        "color": (236, 72, 153),
        "badge": "3D GAME",
        "sigusr1": False,
    },
    "CS 3D": {
        "slug": "cs3d",
        "script": "cs3d.py",
        "color": (234, 88, 12),
        "badge": "3D FPS",
        "sigusr1": False,
    },
    "Pocket AI": {
        "slug": "pocket_ai",
        "script": "pocket_ai.py",
        "color": (45, 212, 191),
        "badge": "OFFLINE AI",
        "sigusr1": False,
    },
}

# System virtual destinations always available in Quick Launch / Switcher
SYSTEM_DESTINATIONS = [
    {
        "id": "sys::launcher",
        "name": "MustardOS Home",
        "kind": "system",
        "act": "launcher",
        "color": (245, 194, 17),
        "badge": "SYSTEM",
        "subtitle": "Stock muOS Main Menu",
    },
    {
        "id": "sys::explore",
        "name": "muOS Games",
        "kind": "system",
        "act": "explore",
        "color": (16, 185, 129),
        "badge": "GAMES",
        "subtitle": "Explore Content & ROMs",
    },
    {
        "id": "sys::config",
        "name": "muOS Settings",
        "kind": "system",
        "act": "config",
        "color": (100, 116, 139),
        "badge": "CONFIG",
        "subtitle": "System Configuration",
    },
]
