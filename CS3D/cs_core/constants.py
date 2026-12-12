#!/usr/bin/env python3
"""Constants, CS:GO weapons catalog, Buy Menu specs, team colors, and RG35XX H controls."""

import os

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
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

TEAM_CT = "CT"
TEAM_T  = "T"

CT_COLOR = (0.20, 0.42, 0.72)
CT_ACCENT = (0.36, 0.72, 0.98)
T_COLOR  = (0.76, 0.48, 0.22)
T_ACCENT = (0.98, 0.76, 0.28)

BOT_NAMES_CT = ["Bot Goose", "Bot Maverick", "Bot Steel", "Bot Viper", "Bot Hawk"]
BOT_NAMES_T  = ["Bot Phoenix", "Bot Cobra", "Bot Raven", "Bot Blaze", "Bot Rogue"]

# Weapon Definitions (Data-driven OCP catalog)
WEAPONS = {
    "knife": {
        "id": "knife", "name": "KNIFE", "slot": 2, "price": 0, "auto": False,
        "damage": 55, "head_mult": 1.6, "range": 2.4, "rpm": 95,
        "mag": 0, "reserve": 0, "reload": 0.0, "spread": 0.0, "recoil": 0.0,
        "pellets": 1, "speed_mult": 1.15, "scope": False,
        "col": (0.72, 0.76, 0.82), "sfx": "knife",
    },
    "pistol": {
        "id": "pistol", "name": "USP-S", "slot": 1, "price": 0, "auto": False,
        "damage": 28, "head_mult": 3.4, "range": 55.0, "rpm": 320,
        "mag": 12, "reserve": 60, "reload": 1.5, "spread": 0.014, "recoil": 0.018,
        "pellets": 1, "speed_mult": 1.04, "scope": False,
        "col": (0.20, 0.22, 0.26), "sfx": "pistol",
    },
    "glock": {
        "id": "glock", "name": "GLOCK-18", "slot": 1, "price": 0, "auto": False,
        "damage": 24, "head_mult": 3.2, "range": 50.0, "rpm": 380,
        "mag": 20, "reserve": 100, "reload": 1.5, "spread": 0.018, "recoil": 0.015,
        "pellets": 1, "speed_mult": 1.04, "scope": False,
        "col": (0.24, 0.25, 0.28), "sfx": "pistol",
    },
    "mp9": {
        "id": "mp9", "name": "MP9 SMG", "slot": 0, "price": 1250, "auto": True,
        "damage": 21, "head_mult": 2.6, "range": 42.0, "rpm": 720,
        "mag": 30, "reserve": 120, "reload": 1.7, "spread": 0.032, "recoil": 0.014,
        "pellets": 1, "speed_mult": 1.02, "scope": False,
        "col": (0.30, 0.34, 0.40), "sfx": "smg",
    },
    "nova": {
        "id": "nova", "name": "NOVA SHOTGUN", "slot": 0, "price": 1050, "auto": False,
        "damage": 19, "head_mult": 2.2, "range": 26.0, "rpm": 78,
        "mag": 8, "reserve": 32, "reload": 2.1, "spread": 0.085, "recoil": 0.055,
        "pellets": 7, "speed_mult": 0.96, "scope": False,
        "col": (0.48, 0.32, 0.20), "sfx": "shotgun",
    },
    "ak47": {
        "id": "ak47", "name": "AK-47", "slot": 0, "price": 2700, "auto": True,
        "damage": 36, "head_mult": 3.6, "range": 75.0, "rpm": 560,
        "mag": 30, "reserve": 90, "reload": 2.0, "spread": 0.018, "recoil": 0.028,
        "pellets": 1, "speed_mult": 0.94, "scope": False,
        "col": (0.52, 0.30, 0.16), "sfx": "ak47",
    },
    "m4a4": {
        "id": "m4a4", "name": "M4A4", "slot": 0, "price": 3100, "auto": True,
        "damage": 32, "head_mult": 3.1, "range": 75.0, "rpm": 630,
        "mag": 30, "reserve": 90, "reload": 1.9, "spread": 0.014, "recoil": 0.021,
        "pellets": 1, "speed_mult": 0.95, "scope": False,
        "col": (0.22, 0.24, 0.28), "sfx": "m4a4",
    },
    "awp": {
        "id": "awp", "name": "AWP SNIPER", "slot": 0, "price": 4750, "auto": False,
        "damage": 115, "head_mult": 3.5, "range": 100.0, "rpm": 46,
        "mag": 10, "reserve": 30, "reload": 2.4, "spread": 0.003, "recoil": 0.085,
        "pellets": 1, "speed_mult": 0.86, "scope": True,
        "col": (0.20, 0.34, 0.22), "sfx": "awp",
    },
    "hegrenade": {
        "id": "hegrenade", "name": "HE GRENADE", "slot": 3, "price": 300, "auto": False,
        "damage": 95, "head_mult": 1.0, "range": 8.0, "rpm": 60,
        "mag": 1, "reserve": 0, "reload": 0.0, "spread": 0.0, "recoil": 0.0,
        "pellets": 1, "speed_mult": 1.08, "scope": False,
        "col": (0.28, 0.42, 0.24), "sfx": "explosion",
    },
}

BUY_ITEMS = [
    ("ak47",      "AK-47 Rifle",       2700, "1-tap headshot powerhouse (30/90)"),
    ("m4a4",      "M4A4 Rifle",        3100, "High-RPM accurate tactical rifle (30/90)"),
    ("awp",       "AWP Sniper",        4750, "1-shot lethal bolt-action + L2 Scope"),
    ("mp9",       "MP9 SMG",           1250, "Fast run-and-gun eco SMG (30/120)"),
    ("nova",      "Nova Shotgun",      1050, "7-pellet close quarters blaster (8/32)"),
    ("armor",     "Kevlar + Helmet",   1000, "100 Armor + headshot reduction"),
    ("hegrenade", "HE Frag Grenade",    300, "Throw bouncing explosive grenade"),
    ("defuse",    "Defuse Kit (CT)",    400, "Cuts C4 defuse time in half (2.5s)"),
]

DIFFICULTIES = [
    {"name": "Easy",   "aim_err": 0.14, "react": 0.65, "fire_rate": 0.55},
    {"name": "Normal", "aim_err": 0.075, "react": 0.38, "fire_rate": 0.80},
    {"name": "Hard",   "aim_err": 0.036, "react": 0.20, "fire_rate": 1.00},
]
