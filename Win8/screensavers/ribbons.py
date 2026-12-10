#!/usr/bin/env python3
"""Windows Vista/7/8 Ribbons Screensaver (Optimized 60 FPS Multi-Strand Silk Splines)."""

import collections
import math

from metro_gfx import sdl, SCREEN_W, SCREEN_H
from screensavers.base import BaseScreenSaver, ScreenSaverRegistry, hsv_to_rgb


@ScreenSaverRegistry.register
class RibbonsSaver(BaseScreenSaver):
    saver_id = "ribbons"
    display_name = "Ribbons"

    def __init__(self, gfx=None, cfg=None):
        super().__init__(gfx, cfg)
        self.ribbons = []
        self.t = 0.0
        self.reset()

    def reset(self):
        self.t = 0.0
        self.ribbons = []
        base_hues = (0.54, 0.85, 0.34, 0.08, 0.68)
        for i, h in enumerate(base_hues):
            self.ribbons.append({
                "hue": h,
                "trail": collections.deque(maxlen=34),
                "acc": 0.0,
                "fx1": 0.62 + i * 0.14,
                "fx2": 0.95 + i * 0.11,
                "fy1": 0.74 + i * 0.13,
                "fy2": 1.12 + i * 0.09,
                "ph":  i * 1.25,
                "w_ph": i * 0.85,
            })

    def update(self, dt: float, speed: float):
        s_dt = dt * speed
        self.t += s_dt
        t = self.t
        sin, cos = math.sin, math.cos
        for rb in self.ribbons:
            rb["hue"] = (rb["hue"] + s_dt * 0.035) % 1.0
            rb["acc"] += s_dt
            if rb["acc"] >= 0.034 or len(rb["trail"]) < 2:
                rb["acc"] = 0.0
                cx = SCREEN_W * 0.5 + sin(t * rb["fx1"] + rb["ph"]) * 210.0 + cos(t * rb["fx2"] * 0.65) * 90.0
                cy = SCREEN_H * 0.5 + cos(t * rb["fy1"] + rb["ph"]) * 155.0 + sin(t * rb["fy2"] * 0.72) * 70.0
                ang = sin(t * 0.95 + rb["w_ph"]) * math.pi
                w = 24.0 + sin(t * 1.45 + rb["ph"]) * 12.0
                nx, ny = cos(ang) * w, sin(ang) * w
                rb["trail"].append((cx, cy, nx, ny, hsv_to_rgb(rb["hue"], 0.92, 1.0)))

    def render(self, g, draw_backdrop_fn=None):
        g.clear(3, 5, 12)
        # Set blend mode ONCE for all ribbon line draws (huge speedup on ARM64!)
        g._set_blend(1)
        rend = g.rend
        set_col = sdl.SDL_SetRenderDrawColor
        draw_ln = sdl.SDL_RenderDrawLine
        strands = ((-1.0, 0.72), (-0.35, 0.88), (0.0, 1.0), (0.35, 0.88), (1.0, 0.72))
        for rb in self.ribbons:
            tr = rb["trail"]
            n = len(tr)
            if n < 2:
                continue
            inv_n = 1.0 / n
            for i in range(n - 1):
                x1, y1, nx1, ny1, col = tr[i]
                x2, y2, nx2, ny2, _   = tr[i + 1]
                frac = (i + 1) * inv_n
                a = int(20 + 232 * frac * frac)
                r0, g0, b0 = col
                rc, gc, bc = min(255, r0 + 80), min(255, g0 + 80), min(255, b0 + 80)
                for s_off, sa_mul in strands:
                    aa = int(a * sa_mul)
                    if s_off == 0.0:
                        set_col(rend, rc, gc, bc, aa)
                    else:
                        set_col(rend, r0, g0, b0, aa)
                    draw_ln(
                        rend,
                        int(x1 + nx1 * s_off), int(y1 + ny1 * s_off),
                        int(x2 + nx2 * s_off), int(y2 + ny2 * s_off),
                    )
