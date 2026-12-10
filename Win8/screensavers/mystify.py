#!/usr/bin/env python3
"""Classic Windows Mystify Screensaver (Glowing Bouncing Polygon Trails)."""

import collections
import math
import random

from metro_gfx import SCREEN_W, SCREEN_H
from screensavers.base import BaseScreenSaver, ScreenSaverRegistry, hsv_to_rgb


@ScreenSaverRegistry.register
class MystifySaver(BaseScreenSaver):
    saver_id = "mystify"
    display_name = "Mystify"

    def __init__(self, gfx=None, cfg=None):
        super().__init__(gfx, cfg)
        self.polys = []
        self.reset()

    def reset(self):
        self.polys = []
        for idx, hue in enumerate((0.55, 0.88)):
            pts = []
            for _ in range(4):
                ang = random.uniform(0, math.tau)
                spd = random.uniform(95.0, 185.0)
                pts.append([
                    random.uniform(30, SCREEN_W - 30),
                    random.uniform(30, SCREEN_H - 30),
                    math.cos(ang) * spd,
                    math.sin(ang) * spd,
                ])
            self.polys.append({
                "pts": pts,
                "trail": collections.deque(maxlen=15),
                "hue": hue,
                "hue_spd": 0.055 + idx * 0.028,
                "acc": 0.0,
            })

    def update(self, dt: float, speed: float):
        s_dt = dt * speed
        for p in self.polys:
            p["hue"] = (p["hue"] + s_dt * p["hue_spd"]) % 1.0
            for v in p["pts"]:
                v[0] += v[2] * s_dt
                v[1] += v[3] * s_dt
                if v[0] < 4:
                    v[0], v[2] = 4, abs(v[2])
                elif v[0] > SCREEN_W - 4:
                    v[0], v[2] = SCREEN_W - 4, -abs(v[2])
                if v[1] < 4:
                    v[1], v[3] = 4, abs(v[3])
                elif v[1] > SCREEN_H - 4:
                    v[1], v[3] = SCREEN_H - 4, -abs(v[3])
            p["acc"] += s_dt
            if p["acc"] >= 0.026:
                p["acc"] = 0.0
                p["trail"].append(([(v[0], v[1]) for v in p["pts"]], hsv_to_rgb(p["hue"], 0.92, 1.0)))

    def render(self, g, draw_backdrop_fn=None):
        g.clear(0, 0, 0)
        dline = g.draw_line
        for p in self.polys:
            n = len(p["trail"])
            for ti, (verts, col) in enumerate(p["trail"]):
                frac = (ti + 1) / float(max(1, n))
                a = int(35 + 220 * frac * frac)
                th = 2 if ti == n - 1 else 1
                x0, y0 = verts[0]
                x1, y1 = verts[1]
                x2, y2 = verts[2]
                x3, y3 = verts[3]
                dline(x0, y0, x1, y1, col, a, thick=th)
                dline(x1, y1, x2, y2, col, a, thick=th)
                dline(x2, y2, x3, y3, col, a, thick=th)
                dline(x3, y3, x0, y0, col, a, thick=th)
