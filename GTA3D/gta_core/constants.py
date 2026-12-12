#!/usr/bin/env python3
"""Constants, world layout, weapon specs, vehicle specs, and RG35XX H controls for GTA 3D."""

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

# Open-World City Grid Layout (in meters)
# 6x6 blocks with wide 2-lane roads + sidewalks + beach boardwalk on East side!
BLOCK_STRIDE = 44.0     # Distance between road centers
ROAD_WIDTH   = 13.0     # Total asphalt road width
SIDEWALK_W   = 3.0      # Sidewalk width on each side of road
GRID_MIN     = -3       # Roads at -3, -2, -1, 0, 1, 2, 3 -> 7x7 roads = 6x6 blocks!
GRID_MAX     = 3
WORLD_MIN    = GRID_MIN * BLOCK_STRIDE - 14.0
WORLD_MAX    = GRID_MAX * BLOCK_STRIDE + 14.0
BEACH_X      = GRID_MAX * BLOCK_STRIDE + 10.0

# Time-of-day atmospheric presets (sky_rgb, fog_rgb, sun_dir, sun_rgb, amb_rgb)
TIME_PRESETS = [
    {
        "name": "Vice Sunset",
        "sky": (0.95, 0.52, 0.42),
        "fog": (0.90, 0.54, 0.48),
        "sun_dir": (0.55, 0.62, -0.56),
        "sun_col": (1.05, 0.88, 0.72),
        "amb_col": (0.36, 0.30, 0.42),
    },
    {
        "name": "Sunny Day",
        "sky": (0.42, 0.72, 0.96),
        "fog": (0.58, 0.80, 0.96),
        "sun_dir": (0.42, 0.82, 0.38),
        "sun_col": (1.02, 0.98, 0.90),
        "amb_col": (0.38, 0.42, 0.48),
    },
    {
        "name": "Neon Night",
        "sky": (0.05, 0.07, 0.16),
        "fog": (0.07, 0.09, 0.20),
        "sun_dir": (-0.35, 0.75, 0.55),
        "sun_col": (0.48, 0.58, 0.82),
        "amb_col": (0.20, 0.22, 0.34),
    },
]

# Weapon definitions (OCP data-driven)
WEAPONS = [
    {
        "id": "fists",
        "name": "FISTS",
        "type": "melee",
        "damage": 24,
        "range": 2.4,
        "cooldown": 0.34,
        "ammo_max": -1,
        "spread": 0.0,
        "pellets": 1,
        "color": (240, 195, 145),
    },
    {
        "id": "pistol",
        "name": "9MM PISTOL",
        "type": "gun",
        "damage": 30,
        "range": 52.0,
        "cooldown": 0.30,
        "ammo_max": 999,
        "spread": 0.025,
        "pellets": 1,
        "color": (210, 220, 235),
    },
    {
        "id": "smg",
        "name": "UZI SMG",
        "type": "gun",
        "damage": 16,
        "range": 44.0,
        "cooldown": 0.11,
        "ammo_max": 999,
        "spread": 0.065,
        "pellets": 1,
        "color": (80, 210, 250),
    },
    {
        "id": "shotgun",
        "name": "SHOTGUN",
        "type": "gun",
        "damage": 18,
        "range": 28.0,
        "cooldown": 0.68,
        "ammo_max": 999,
        "spread": 0.13,
        "pellets": 6,
        "color": (255, 165, 65),
    },
]

# Vehicle archetypes
VEHICLE_TYPES = {
    "sedan": {
        "name": "VICE SEDAN",
        "max_speed": 26.0,
        "accel": 18.0,
        "turn_rate": 2.4,
        "hp": 140,
        "length": 4.2,
        "width": 1.9,
        "colors": [
            (0.84, 0.24, 0.26),
            (0.20, 0.56, 0.86),
            (0.88, 0.86, 0.82),
            (0.24, 0.72, 0.52),
            (0.56, 0.34, 0.78),
        ],
    },
    "sports": {
        "name": "CHEETAH GT",
        "max_speed": 36.0,
        "accel": 26.0,
        "turn_rate": 2.9,
        "hp": 120,
        "length": 4.4,
        "width": 2.0,
        "colors": [
            (0.98, 0.18, 0.42),
            (0.08, 0.84, 0.92),
            (0.98, 0.52, 0.12),
            (0.96, 0.92, 0.18),
        ],
    },
    "taxi": {
        "name": "VICE CAB",
        "max_speed": 25.0,
        "accel": 17.5,
        "turn_rate": 2.5,
        "hp": 150,
        "length": 4.3,
        "width": 1.9,
        "colors": [(0.96, 0.78, 0.12)],
    },
    "muscle": {
        "name": "SABRE V8",
        "max_speed": 32.0,
        "accel": 23.0,
        "turn_rate": 2.6,
        "hp": 170,
        "length": 4.6,
        "width": 2.05,
        "colors": [
            (0.90, 0.34, 0.14),
            (0.18, 0.22, 0.28),
            (0.16, 0.66, 0.34),
        ],
    },
    "police": {
        "name": "VCPD CRUISER",
        "max_speed": 34.0,
        "accel": 24.0,
        "turn_rate": 2.7,
        "hp": 180,
        "length": 4.5,
        "width": 1.98,
        "colors": [(0.14, 0.18, 0.28)],
    },
}

# Pedestrian outfits
PED_SHIRTS = [
    (0.95, 0.32, 0.56),  # Vice Pink
    (0.18, 0.82, 0.88),  # Miami Cyan
    (0.98, 0.80, 0.22),  # Sun Yellow
    (0.94, 0.94, 0.96),  # Crisp White
    (0.32, 0.80, 0.42),  # Palm Green
    (0.96, 0.46, 0.22),  # Coral Orange
    (0.58, 0.42, 0.92),  # Violet
]
PED_PANTS = [
    (0.18, 0.24, 0.38),
    (0.24, 0.22, 0.22),
    (0.76, 0.68, 0.54),
    (0.14, 0.36, 0.52),
]
PED_SKINS = [
    (0.92, 0.75, 0.62),
    (0.82, 0.62, 0.46),
    (0.64, 0.44, 0.30),
    (0.46, 0.31, 0.21),
]
