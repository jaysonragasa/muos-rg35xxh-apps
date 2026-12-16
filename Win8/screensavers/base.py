#!/usr/bin/env python3
"""
SOLID Foundation for Windows 8 Screensavers:
  - BaseScreenSaver (ABC): Liskov Substitution & Interface Segregation
  - ScreenSaverRegistry: Open/Closed Principle — register new savers without editing Host/UI
  - Shared fast utilities: precomputed 256-entry HSV LUT, lerp_rgb, VoxelSkyRenderer
"""

from abc import ABC, abstractmethod
import math
import random

from metro_gfx import SCREEN_W, SCREEN_H, clamp01

MAZE_STYLES = [
    ("brick_swirl", "Brick + Psychedelic Swirl"),
    ("all_swirl",   "All Psychedelic Swirl"),
    ("marble_wood", "Marble + Wood + Swirl"),
    ("classic",     "Classic Red Brick"),
]

PIPES_STYLES = [
    ("classic",  "Classic Win 95 Metallic"),
    ("candy",    "Candy Cane & Neon"),
    ("chrome",   "Chrome & Gold"),
]

MATRIX_THEMES = [
    ("reloaded", "Reloaded Emerald"),
    ("zion",     "Zion Cyber Cyan"),
    ("agent",    "Sentinel Gold"),
]

AQUARIUM_THEMES = [
    ("biolum",   "Bioluminescent Reef"),
    ("koi",      "Neon Koi Pond"),
    ("cyber",    "Cyberpunk Abyss"),
]

STARFIELD_MODES = [
    ("normal",   "Balanced Asteroids"),
    ("dense",    "Heavy Asteroid Belt"),
    ("warp",     "Hyper Warp + Meteors"),
]

TEXT3D_PRESETS = [
    "MuOS Live Tiles",
    "Anbernic",
    "RG35XX H",
    "MustardOS",
    "Metro UI",
    "Retro Gaming",
]

TEXT3D_STYLES = ["Spin", "See-Saw", "Wobble", "Tumble"]

TEXT3D_COLORS = [
    ("rainbow", "Rainbow Cycle"),
    ("blue",    "Metro Blue"),
    ("green",   "Neon Green"),
    ("gold",    "Royal Gold"),
    ("crimson", "Crimson Red"),
    ("chrome",  "Chrome Silver"),
]

TIMEOUT_OPTIONS = [
    (30,  "30 seconds"),
    (60,  "1 minute"),
    (120, "2 minutes"),
    (300, "5 minutes"),
    (600, "10 minutes"),
    (0,   "Never (Manual)"),
]

SPEED_OPTIONS = [
    (0.65, "Slow"),
    (1.0,  "Normal"),
    (1.55, "Fast"),
]


def hsv_to_rgb(h: float, s: float = 0.85, v: float = 1.0) -> tuple[int, int, int]:
    h = h % 1.0
    i = int(h * 6.0)
    f = h * 6.0 - i
    p = v * (1.0 - s)
    q = v * (1.0 - f * s)
    t = v * (1.0 - (1.0 - f) * s)
    r, g, b = (
        (v, t, p), (q, v, p), (p, v, t),
        (p, q, v), (t, p, v), (v, p, q),
    )[i % 6]
    return int(r * 255), int(g * 255), int(b * 255)


# Precomputed 256-entry vivid HSV table for O(1) zero-branch plasma/swirl lookups!
HSV_LUT_256 = [hsv_to_rgb(i / 256.0, 0.88, 0.96) for i in range(256)]


def lerp_rgb(c1: tuple, c2: tuple, f: float) -> tuple[int, int, int]:
    f = clamp01(f)
    return (
        int(c1[0] + (c2[0] - c1[0]) * f),
        int(c1[1] + (c2[1] - c1[1]) * f),
        int(c1[2] + (c2[2] - c1[2]) * f),
    )


class BaseScreenSaver(ABC):
    """Abstract contract for all Windows 8 Screensavers (LSP / ISP)."""

    saver_id: str = ""
    display_name: str = ""

    def __init__(self, gfx=None, cfg: dict | None = None):
        self.gfx = gfx
        self.cfg = cfg or {}

    @abstractmethod
    def update(self, dt: float, speed: float):
        """Advance animation by dt seconds scaled by speed."""

    @abstractmethod
    def render(self, g, draw_backdrop_fn=None):
        """Render one frame to MetroGFX g."""

    def destroy(self):
        """Release any allocated GPU textures cleanly."""


class ScreenSaverRegistry:
    """Open/Closed registry: plug in new screensavers without modifying Host or Settings."""

    _order: list[str] = []
    _classes: dict[str, type[BaseScreenSaver]] = {}

    @classmethod
    def register(cls, saver_cls: type[BaseScreenSaver]):
        sid = saver_cls.saver_id
        if sid and sid not in cls._classes:
            cls._order.append(sid)
        cls._classes[sid] = saver_cls
        return saver_cls

    @classmethod
    def list_options(cls) -> list[tuple[str, str]]:
        opts = [("off", "None (Off)")]
        for sid in cls._order:
            opts.append((sid, cls._classes[sid].display_name))
        return opts

    @classmethod
    def create(cls, saver_id: str, gfx, cfg: dict) -> BaseScreenSaver | None:
        sc = cls._classes.get(saver_id)
        return sc(gfx=gfx, cfg=cfg) if sc else None


class VoxelSkyRenderer:
    """Single-Responsibility sky renderer shared by Minecraft screensavers:
    Day -> Golden Sunset -> Starry Night -> Sunrise cycle, square Sun/Moon, Clouds & Stars."""

    def __init__(self, n_clouds: int = 6, n_stars: int = 44):
        self.clouds = [
            {"x": random.uniform(-120, SCREEN_W + 60), "y": random.uniform(18, 102),
             "w": random.randint(68, 126), "h": random.randint(14, 20), "spd": random.uniform(8.0, 18.0)}
            for _ in range(n_clouds)
        ]
        self.stars = [
            (random.randint(8, SCREEN_W - 8), random.randint(8, 190), random.uniform(0, math.tau))
            for _ in range(n_stars)
        ]

    def update(self, s_dt: float):
        for cl in self.clouds:
            cl["x"] += cl["spd"] * s_dt
            if cl["x"] > SCREEN_W + 40:
                cl["x"] = -cl["w"] - 30

    def render(self, g, day_ang: float, t: float) -> tuple[float, float]:
        """Draws sky, stars, square sun/moon, clouds. Returns (day_f, night_f)."""
        sun_elev = math.sin(day_ang)
        day_f = clamp01((sun_elev + 0.15) / 0.65)
        sunset_f = clamp01(1.0 - abs(sun_elev) * 2.8)
        night_f = clamp01((-sun_elev + 0.05) / 0.55)

        sky_top = lerp_rgb((10, 14, 34), (92, 164, 252), day_f)
        sky_bot = lerp_rgb((22, 28, 56), (178, 216, 255), day_f)
        if sunset_f > 0.02:
            sky_top = lerp_rgb(sky_top, (86, 52, 108), sunset_f * 0.55)
            sky_bot = lerp_rgb(sky_bot, (246, 128, 62), sunset_f * 0.85)
        g.fill_vgrad(0, 0, SCREEN_W, SCREEN_H, sky_top, sky_bot, steps=14)

        if night_f > 0.1:
            for sx, sy, ph in self.stars:
                tw = 0.55 + 0.45 * math.sin(t * 2.6 + ph)
                g.fill_rect(sx, sy, 2, 2, (235, 244, 255), int(230 * night_f * tw))

        sun_x = int(SCREEN_W * 0.5 + math.cos(day_ang) * 260)
        sun_y = int(196 - sun_elev * 148)
        if -36 < sun_y < 290:
            g.fill_rect(sun_x - 20, sun_y - 20, 40, 40, (255, 232, 130), 65)
            g.fill_rect(sun_x - 14, sun_y - 14, 28, 28, (255, 246, 178), 255)
        moon_x = int(SCREEN_W * 0.5 - math.cos(day_ang) * 260)
        moon_y = int(196 + sun_elev * 148)
        if -36 < moon_y < 290:
            g.fill_rect(moon_x - 12, moon_y - 12, 24, 24, (226, 236, 252), 245)
            g.fill_rect(moon_x - 6, moon_y - 6, 5, 5, (182, 196, 218), 245)

        cl_col = lerp_rgb((46, 54, 82), (248, 250, 255), day_f)
        if sunset_f > 0.1:
            cl_col = lerp_rgb(cl_col, (255, 178, 128), sunset_f * 0.6)
        cl_sh = (max(0, cl_col[0] - 30), max(0, cl_col[1] - 30), max(0, cl_col[2] - 24))
        for cl in self.clouds:
            cx, cy, cw, ch = int(cl["x"]), int(cl["y"]), cl["w"], cl["h"]
            g.fill_rect(cx, cy + ch - 4, cw, 4, cl_sh, 215)
            g.fill_rect(cx, cy, cw, ch - 3, cl_col, 225)
        return day_f, night_f
