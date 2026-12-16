#!/usr/bin/env python3
"""Top-Down Neon Aquarium Screensaver (Articulated Swimming Neon Fish, Floor Shadows, Caustics & Bioluminescent Glow)."""

import ctypes
import math
import random

from metro_gfx import (
    SCREEN_H,
    SCREEN_W,
    SDL_PIXELFORMAT_ABGR8888,
    SDL_Rect,
    clamp01,
    sdl,
)
from screensavers.base import BaseScreenSaver, ScreenSaverRegistry

AQUA_THEMES = {
    "biolum": {
        "water_deep":   (3, 10, 26),
        "water_mid":    (6, 22, 48),
        "caustic":      (36, 230, 255),
        "ripple":       (64, 245, 255),
        "coral_cols":   [(0, 230, 215), (255, 52, 168), (132, 86, 255), (42, 246, 138)],
        "fish_pal": [
            ((16, 245, 255),  (200, 255, 255), (0, 145, 220)),   # Electric Cyan
            ((255, 56, 174),  (255, 200, 238), (180, 24, 128)),  # Neon Magenta
            ((64, 255, 134),  (215, 255, 230), (16, 168, 92)),   # Biolum Lime
            ((255, 156, 36),  (255, 238, 185), (218, 72, 18)),   # Neon Tang Orange
            ((168, 104, 255), (234, 214, 255), (96, 44, 214)),   # Ultraviolet
        ],
    },
    "koi": {
        "water_deep":   (4, 14, 22),
        "water_mid":    (8, 30, 42),
        "caustic":      (86, 236, 214),
        "ripple":       (128, 255, 232),
        "coral_cols":   [(22, 178, 106), (34, 216, 142), (255, 96, 158), (0, 210, 186)],
        "fish_pal": [
            ((255, 102, 24),  (255, 246, 224), (214, 42, 12)),   # Kohaku Neon Koi
            ((255, 210, 42),  (255, 252, 218), (222, 124, 14)),  # Yamabuki Gold Koi
            ((240, 250, 255), (255, 76, 118),  (120, 210, 255)), # Tancho Pearl Koi
            ((32, 240, 224),  (210, 255, 252), (14, 140, 182)),  # Ghost Cyan Koi
            ((255, 62, 104),  (255, 224, 232), (176, 18, 62)),   # Crimson Koi
        ],
    },
    "cyber": {
        "water_deep":   (6, 4, 22),
        "water_mid":    (16, 10, 44),
        "caustic":      (216, 68, 255),
        "ripple":       (34, 244, 255),
        "coral_cols":   [(255, 36, 168), (0, 246, 255), (174, 52, 255), (255, 224, 34)],
        "fish_pal": [
            ((0, 248, 255),   (220, 255, 255), (0, 118, 224)),
            ((255, 36, 162),  (255, 210, 240), (168, 12, 122)),
            ((255, 224, 36),  (255, 250, 200), (214, 126, 12)),
            ((176, 66, 255),  (238, 212, 255), (96, 22, 198)),
            ((48, 255, 186),  (220, 255, 244), (12, 164, 126)),
        ],
    },
}


def _build_radial_glow(rend, sz: int = 64):
    """Pre-render a soft additive radial glow texture for bioluminescence."""
    buf = bytearray(sz * sz * 4)
    c = sz * 0.5
    for y in range(sz):
        dy = (y + 0.5 - c) / c
        for x in range(sz):
            dx = (x + 0.5 - c) / c
            d = math.sqrt(dx * dx + dy * dy)
            if d >= 1.0:
                continue
            a = ((1.0 - d) ** 2.4) * 205
            off = (y * sz + x) * 4
            buf[off] = 255
            buf[off + 1] = 255
            buf[off + 2] = 255
            buf[off + 3] = int(a)
    tex = sdl.SDL_CreateTexture(rend, SDL_PIXELFORMAT_ABGR8888, 0, sz, sz)
    if tex:
        raw = (ctypes.c_uint8 * len(buf)).from_buffer(buf)
        sdl.SDL_UpdateTexture(tex, None, ctypes.byref(raw), sz * 4)
        sdl.SDL_SetTextureBlendMode(tex, 2)  # SDL_BLENDMODE_ADD
    return tex


class _TopDownFish:
    """Articulated top-down swimming neon fish with smooth S-wave spine kinematics."""

    def __init__(self, pal_entry, scale: float):
        self.body_col, self.stripe_col, self.fin_col = pal_entry
        self.scale = scale
        self.seg_len = 7.2 * scale
        self.n_segs = 8
        self.x = random.uniform(70, SCREEN_W - 70)
        self.y = random.uniform(70, SCREEN_H - 70)
        self.ang = random.uniform(0.0, math.tau)
        self.base_spd = random.uniform(46.0, 74.0) / math.sqrt(scale)
        self.spd = self.base_spd
        self.turn_rate = random.uniform(-0.4, 0.4)
        self.wander_cd = random.uniform(0.6, 2.4)
        self.burst_t = 0.0
        self.phase = random.uniform(0.0, math.tau)
        # Spine nodes from head (0) to tail tip (n_segs - 1)
        ca, sa = math.cos(self.ang), math.sin(self.ang)
        self.pts = [
            [self.x - ca * i * self.seg_len, self.y - sa * i * self.seg_len]
            for i in range(self.n_segs)
        ]

    def update(self, s_dt: float, ripples: list):
        self.wander_cd -= s_dt
        if self.wander_cd <= 0.0:
            self.wander_cd = random.uniform(1.0, 3.2)
            self.turn_rate = random.uniform(-1.15, 1.15)
            # Occasional playful burst that sends out a top-down water surface ripple
            if random.random() < 0.24:
                self.burst_t = random.uniform(0.5, 1.1)
                if len(ripples) < 12:
                    ripples.append([self.x, self.y, 6.0, 56.0 + 26.0 * self.scale, 1.0, self.body_col])

        if self.burst_t > 0.0:
            self.burst_t = max(0.0, self.burst_t - s_dt)
            target_spd = self.base_spd * 1.85
        else:
            target_spd = self.base_spd
        self.spd += (target_spd - self.spd) * min(1.0, s_dt * 3.5)

        # Gentle curved steering away from aquarium glass walls
        margin = 66.0
        steer = self.turn_rate
        if self.x < margin or self.x > SCREEN_W - margin or self.y < margin or self.y > SCREEN_H - margin:
            to_cx = math.atan2(SCREEN_H * 0.5 - self.y, SCREEN_W * 0.5 - self.x)
            diff = (to_cx - self.ang + math.pi) % math.tau - math.pi
            steer += diff * 2.4

        self.ang += steer * s_dt
        self.phase += s_dt * (5.8 + self.spd * 0.065)

        # Head glides forward with subtle side-to-side yaw oscillation
        head_ang = self.ang + math.sin(self.phase) * 0.09
        self.x += math.cos(head_ang) * self.spd * s_dt
        self.y += math.sin(head_ang) * self.spd * s_dt
        self.x = max(20.0, min(SCREEN_W - 20.0, self.x))
        self.y = max(20.0, min(SCREEN_H - 20.0, self.y))

        # Kinematic chain follow with progressive sinusoidal tail wag!
        pts = self.pts
        pts[0][0] = self.x
        pts[0][1] = self.y
        sl = self.seg_len
        for i in range(1, self.n_segs):
            px, py = pts[i - 1]
            cx, cy = pts[i]
            dx = cx - px
            dy = cy - py
            d = math.hypot(dx, dy)
            if d < 0.001:
                dx, dy, d = -math.cos(self.ang), -math.sin(self.ang), 1.0
            ux, uy = dx / d, dy / d
            # Gentle sinusoidal tail undulation perpendicular to segment
            wag = math.sin(self.phase - i * 0.72) * (0.045 * i) * s_dt * 12.0
            nx, ny = -uy, ux
            ux += nx * wag
            uy += ny * wag
            nl = math.hypot(ux, uy) or 1.0
            pts[i][0] = px + (ux / nl) * sl
            pts[i][1] = py + (uy / nl) * sl


@ScreenSaverRegistry.register
class NeonAquariumSaver(BaseScreenSaver):
    """Top-Down Bioluminescent Neon Aquarium Screensaver."""

    saver_id = "neon_aquarium"
    display_name = "Neon Aquarium (Top-Down)"

    def __init__(self, gfx=None, cfg=None):
        super().__init__(gfx, cfg)
        self.theme_id = (cfg or {}).get("aquarium_theme", "biolum")
        self.theme = AQUA_THEMES.get(self.theme_id, AQUA_THEMES["biolum"])
        self.bed_tex = None
        self.glow_tex = None
        self._dst = SDL_Rect(0, 0, SCREEN_W, SCREEN_H)
        self.t = 0.0

        # Static reef/anemone positions around aquarium perimeter (top-down view)
        self.corals = []
        self._init_corals()

        if self.gfx and self.gfx.rend:
            self.glow_tex = _build_radial_glow(self.gfx.rend, sz=64)
            self.bed_tex = self.gfx.capture_to_texture(self._draw_static_bed)

        # Articulated top-down neon fish
        pal = self.theme["fish_pal"]
        self.fish = [
            _TopDownFish(pal[i % len(pal)], random.uniform(0.76, 1.24))
            for i in range(9)
        ]

        # 3 top-down bioluminescent jellyfish drifting gracefully
        self.jellies = []
        ccols = self.theme["coral_cols"]
        for i in range(3):
            self.jellies.append({
                "x": random.uniform(90, SCREEN_W - 90),
                "y": random.uniform(80, SCREEN_H - 80),
                "ang": random.uniform(0.0, math.tau),
                "rad": random.uniform(14.0, 21.0),
                "ph": random.uniform(0.0, math.tau),
                "col": ccols[i % len(ccols)],
            })

        # Expanding top-down surface ripples: [x, y, r, max_r, alpha_f, rgb]
        self.ripples = []
        self.drop_cd = 1.1

        # Floating bioluminescent plankton motes
        self.plankton = [
            [random.uniform(0, SCREEN_W), random.uniform(0, SCREEN_H),
             random.uniform(6.0, 18.0), random.uniform(0.0, math.tau),
             ccols[i % len(ccols)]]
            for i in range(28)
        ]

    def destroy(self):
        if self.bed_tex:
            sdl.SDL_DestroyTexture(self.bed_tex)
            self.bed_tex = None
        if self.glow_tex:
            sdl.SDL_DestroyTexture(self.glow_tex)
            self.glow_tex = None

    def _init_corals(self):
        # Arrange top-down glowing coral / anemone clusters near the corners and edges
        ccols = self.theme["coral_cols"]
        spots = [
            (54, 58, 30), (112, 42, 20), (46, 118, 22),
            (586, 62, 32), (528, 44, 21), (596, 124, 22),
            (62, 422, 34), (124, 438, 22), (44, 356, 20),
            (582, 418, 32), (522, 436, 24), (596, 350, 19),
            (318, 34, 18), (326, 446, 20),
        ]
        for idx, (cx, cy, rad) in enumerate(spots):
            self.corals.append((
                cx + random.randint(-8, 8),
                cy + random.randint(-8, 8),
                rad,
                ccols[idx % len(ccols)],
                random.uniform(0.0, math.tau),
            ))

    def _draw_static_bed(self, g):
        """Render the top-down dark aquarium floor once into a cached GPU texture."""
        deep = self.theme["water_deep"]
        mid = self.theme["water_mid"]
        g.fill_vgrad(0, 0, SCREEN_W, SCREEN_H, deep, mid, steps=18)

        # Smooth radial depth pool (no concentric ring banding!)
        cx, cy = SCREEN_W // 2, SCREEN_H // 2
        for i in range(18, 0, -1):
            rad = int(340 * i / 18)
            g.fill_circle(cx, cy, rad, self.theme["caustic"], 5)

        # Top-down smooth dark river stones & subtle glowing sand contours
        rng = random.Random(42)
        for _ in range(34):
            sx = rng.randint(18, SCREEN_W - 18)
            sy = rng.randint(18, SCREEN_H - 18)
            sr = rng.randint(8, 22)
            g.fill_circle(sx + 2, sy + 3, sr, (0, 0, 0), 48)
            g.fill_circle(sx, sy, sr, (deep[0] + 8, deep[1] + 14, deep[2] + 22), 115)

        # Static organic shadows & bases for corner corals / lily pads
        for px, py, rad, col, ph in self.corals:
            g.fill_circle(px + 4, py + 5, rad + 2, (0, 0, 0), 75)
            if self.theme_id == "koi":
                # Top-down jade lily pads with classic V-notch & subtle neon rim
                g.fill_circle(px, py, rad, (8, 56, 44), 210)
                g.draw_circle(px, py, rad, col, 130)
                nx_v = px + int(math.cos(ph) * rad)
                ny_v = py + int(math.sin(ph) * rad)
                g.fill_tri(px, py, nx_v + int(math.cos(ph + 0.25) * rad), ny_v + int(math.sin(ph + 0.25) * rad),
                           nx_v + int(math.cos(ph - 0.25) * rad), ny_v + int(math.sin(ph - 0.25) * rad), deep, 220)
            else:
                # Organic layered top-down reef polyp mound (no rigid spoked wheel ring)
                g.fill_circle(px, py, int(rad * 0.72), (col[0] // 5, col[1] // 5, col[2] // 5), 185)
                g.fill_circle(px, py, int(rad * 0.36), (col[0] // 2, col[1] // 2, col[2] // 2), 185)

    def update(self, dt: float, speed: float):
        s_dt = min(dt, 0.05) * speed
        self.t += s_dt

        for f in self.fish:
            f.update(s_dt, self.ripples)

        # Drift top-down jellyfish with smooth pulsing propulsion
        for j in self.jellies:
            j["ph"] += s_dt * 2.4
            pulse = 0.45 + 0.55 * max(0.0, math.sin(j["ph"]))
            spd = (11.0 + 18.0 * pulse)
            j["ang"] += math.sin(self.t * 0.5 + j["ph"] * 0.2) * 0.45 * s_dt
            j["x"] += math.cos(j["ang"]) * spd * s_dt
            j["y"] += math.sin(j["ang"]) * spd * s_dt
            if j["x"] < 44:
                j["ang"] = random.uniform(-0.7, 0.7)
            elif j["x"] > SCREEN_W - 44:
                j["ang"] = math.pi + random.uniform(-0.7, 0.7)
            if j["y"] < 44:
                j["ang"] = math.pi * 0.5 + random.uniform(-0.7, 0.7)
            elif j["y"] > SCREEN_H - 44:
                j["ang"] = -math.pi * 0.5 + random.uniform(-0.7, 0.7)

        # Periodic top-down water drop ripple
        self.drop_cd -= s_dt
        if self.drop_cd <= 0.0:
            self.drop_cd = random.uniform(1.6, 3.4)
            if len(self.ripples) < 12:
                self.ripples.append([
                    random.uniform(70, SCREEN_W - 70),
                    random.uniform(60, SCREEN_H - 60),
                    4.0, random.uniform(44.0, 88.0), 1.0, self.theme["ripple"],
                ])

        # Expand & fade surface ripples
        alive_ripples = []
        for rp in self.ripples:
            rp[2] += 38.0 * s_dt
            rp[4] = clamp01(1.0 - rp[2] / rp[3])
            if rp[4] > 0.02:
                alive_ripples.append(rp)
        self.ripples = alive_ripples

        # Gently drift glowing plankton
        for pl in self.plankton:
            pl[0] += math.cos(self.t * 0.35 + pl[3]) * pl[2] * s_dt
            pl[1] += math.sin(self.t * 0.28 + pl[3]) * pl[2] * 0.7 * s_dt
            if pl[0] < 0:
                pl[0] += SCREEN_W
            elif pl[0] >= SCREEN_W:
                pl[0] -= SCREEN_W
            if pl[1] < 0:
                pl[1] += SCREEN_H
            elif pl[1] >= SCREEN_H:
                pl[1] -= SCREEN_H

    def _blit_glow(self, rend, x: float, y: float, size: int, rgb, alpha: int):
        if not self.glow_tex or alpha <= 2:
            return
        sdl.SDL_SetTextureColorMod(self.glow_tex, rgb[0], rgb[1], rgb[2])
        sdl.SDL_SetTextureAlphaMod(self.glow_tex, min(255, alpha))
        d = self._dst
        d.x = int(x - size * 0.5)
        d.y = int(y - size * 0.5)
        d.w = size
        d.h = size
        sdl.SDL_RenderCopy(rend, self.glow_tex, None, ctypes.byref(d))

    def _draw_fish_topdown(self, g, f: _TopDownFish):
        pts = f.pts
        sc = f.scale
        bc = f.body_col
        stc = f.stripe_col
        fc = f.fin_col
        # Tapered half-widths from nose (0) to tail (7) seen from directly overhead
        widths = (5.2, 8.6, 8.2, 6.4, 4.5, 2.9, 1.7, 0.8)

        # 1. Soft dark floor shadow offset below the fish (instant 3D top-down depth!)
        sx_off, sy_off = 11.0, 13.0
        for i in range(0, len(pts) - 1, 2):
            r = max(2, int(widths[i] * sc * 0.85))
            g.fill_circle(int(pts[i][0] + sx_off), int(pts[i][1] + sy_off), r, (0, 0, 0), 58)

        # 2. Additive bioluminescent water glow under the fish
        self._blit_glow(g.rend, pts[1][0], pts[1][1], int(68 * sc), bc, 118)

        # 3. Flowing translucent pectoral fins (left & right swept triangles)
        hx, hy = pts[1]
        tx, ty = pts[2]
        dx, dy = hx - tx, hy - ty
        dl = math.hypot(dx, dy) or 1.0
        fx, fy = dx / dl, dy / dl       # Forward unit vector
        nx, ny = -fy, fx                # Right perpendicular unit vector
        fin_flap = math.sin(f.phase * 0.9) * 3.2 * sc
        fin_span = 17.5 * sc
        fin_back = 12.5 * sc
        for side in (-1.0, 1.0):
            ax = hx + nx * (4.0 * sc * side)
            ay = hy + ny * (4.0 * sc * side)
            bx = hx - fx * (fin_back + fin_flap * side) + nx * (fin_span * side)
            by = hy - fy * (fin_back + fin_flap * side) + ny * (fin_span * side)
            cx = tx - fx * (5.5 * sc) + nx * (5.0 * sc * side)
            cy = ty - fy * (5.5 * sc) + ny * (5.0 * sc * side)
            g.fill_tri(ax, ay, bx, by, cx, cy, fc, 145)
            g.draw_line(ax, ay, bx, by, stc, 185, 1)

        # 4. Flowing neon ribbon caudal tail fin behind the last spine segments
        t_prev = pts[-2]
        t_tip = pts[-1]
        tdx, tdy = t_tip[0] - t_prev[0], t_tip[1] - t_prev[1]
        tdl = math.hypot(tdx, tdy) or 1.0
        tux, tuy = tdx / tdl, tdy / tdl
        tnx, tny = -tuy, tux
        tail_wag = math.sin(f.phase - 4.2) * 5.2 * sc
        fl = 15.0 * sc
        fw = 9.5 * sc
        tip_l = (t_tip[0] + tux * fl + tnx * (fw + tail_wag), t_tip[1] + tuy * fl + tny * (fw + tail_wag))
        tip_r = (t_tip[0] + tux * fl + tnx * (-fw + tail_wag), t_tip[1] + tuy * fl + tny * (-fw + tail_wag))
        notch = (t_tip[0] + tux * (fl * 0.55) + tnx * (tail_wag * 0.5), t_tip[1] + tuy * (fl * 0.55) + tny * (tail_wag * 0.5))
        g.fill_tri(t_tip[0], t_tip[1], tip_l[0], tip_l[1], notch[0], notch[1], fc, 175)
        g.fill_tri(t_tip[0], t_tip[1], tip_r[0], tip_r[1], notch[0], notch[1], fc, 175)
        g.draw_line(t_tip[0], t_tip[1], tip_l[0], tip_l[1], bc, 210, 1)
        g.draw_line(t_tip[0], t_tip[1], tip_r[0], tip_r[1], bc, 210, 1)

        # 5. Sleek articulated top-down body quads along the spine
        left_edge = []
        right_edge = []
        n = len(pts)
        for i in range(n):
            if i == 0:
                sdx, sdy = pts[0][0] - pts[1][0], pts[0][1] - pts[1][1]
            else:
                sdx, sdy = pts[i - 1][0] - pts[i][0], pts[i - 1][1] - pts[i][1]
            sdl_l = math.hypot(sdx, sdy) or 1.0
            snx, sny = -sdy / sdl_l, sdx / sdl_l
            w = widths[i] * sc
            left_edge.append((pts[i][0] + snx * w, pts[i][1] + sny * w))
            right_edge.append((pts[i][0] - snx * w, pts[i][1] - sny * w))

        fq = g.fill_quad
        for i in range(n - 1):
            fq(
                left_edge[i][0], left_edge[i][1],
                right_edge[i][0], right_edge[i][1],
                right_edge[i + 1][0], right_edge[i + 1][1],
                left_edge[i + 1][0], left_edge[i + 1][1],
                bc, 235,
            )

        # Rounded head cap + bright glowing neon dorsal ridge + twin eyes
        g.fill_circle(int(pts[0][0]), int(pts[0][1]), max(3, int(5.4 * sc)), bc, 245)
        for i in range(n - 2):
            g.draw_line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], stc, 225, max(1, int(2.6 * sc)))
        # Twin glowing eyes seen from above
        ex_off = 3.2 * sc
        e_back = 1.0 * sc
        for side in (-1.0, 1.0):
            ex = int(pts[0][0] - fx * e_back + nx * ex_off * side)
            ey = int(pts[0][1] - fy * e_back + ny * ex_off * side)
            g.fill_circle(ex, ey, max(1, int(1.6 * sc)), (10, 16, 28), 255)
            g.fill_circle(ex, ey, 1, (240, 255, 255), 230)

    def render(self, g, draw_backdrop_fn=None):
        rend = g.rend
        # 1. Blit cached top-down deep aquarium floor texture in 1 GPU call
        if self.bed_tex:
            d = self._dst
            d.x, d.y, d.w, d.h = 0, 0, SCREEN_W, SCREEN_H
            sdl.SDL_RenderCopy(rend, self.bed_tex, None, ctypes.byref(d))
        else:
            deep = self.theme["water_deep"]
            g.clear(deep[0], deep[1], deep[2])

        t = self.t

        # 2. Animated swaying organic neon anemone fronds (curved 2-joint tentacles + glowing tips)
        for cx, cy, rad, col, ph in self.corals:
            pulse = 0.72 + 0.28 * math.sin(t * 2.2 + ph)
            self._blit_glow(rend, cx, cy, int(rad * 3.2), col, int(80 * pulse))
            if self.theme_id != "koi":
                for k in range(10):
                    base_a = ph + k * (math.tau / 10.0)
                    sway = math.sin(t * 2.1 + k * 0.9 + ph) * 0.34
                    r_len = rad * (0.74 + 0.28 * math.sin(k * 2.3 + ph))
                    mx = cx + math.cos(base_a + sway * 0.45) * (r_len * 0.55)
                    my = cy + math.sin(base_a + sway * 0.45) * (r_len * 0.55)
                    tx = cx + math.cos(base_a + sway) * r_len
                    ty = cy + math.sin(base_a + sway) * r_len
                    g.draw_line(cx, cy, mx, my, col, 165, 2)
                    g.draw_line(mx, my, tx, ty, col, 200, 1)
                    g.fill_circle(int(tx), int(ty), 2, (235, 255, 255), 210)
                g.fill_circle(cx, cy, max(3, int(rad * 0.22)), col, 215)

        # 3. Gentle animated underwater caustic shimmer ribbons
        cc = self.theme["caustic"]
        for i in range(6):
            rx = (i * 118 + math.sin(t * 0.7 + i * 1.3) * 45) % (SCREEN_W + 80) - 40
            ry = (i * 86 + math.cos(t * 0.55 + i * 1.7) * 40) % (SCREEN_H + 60) - 30
            rr = int(38 + 18 * math.sin(t * 1.4 + i))
            g.draw_circle(int(rx), int(ry), rr, cc, 22)

        # 4. Articulated Top-Down Neon Fish (with floor shadows + bioluminescent aura)
        for f in self.fish:
            self._draw_fish_topdown(g, f)

        # 5. Top-Down Pulsing Neon Jellyfish (translucent dome + trailing neon tentacles)
        for j in self.jellies:
            jx, jy, jcol = j["x"], j["y"], j["col"]
            pulse = math.sin(j["ph"])
            rad = j["rad"] * (0.86 + 0.16 * pulse)
            self._blit_glow(rend, jx, jy, int(rad * 4.4), jcol, 115)
            # Trailing translucent tentacles behind movement vector
            ba = j["ang"] + math.pi
            for k in (-2, -1, 0, 1, 2):
                ta = ba + k * 0.22 + math.sin(t * 3.2 + k + j["ph"]) * 0.18
                tl = rad * (1.85 - abs(k) * 0.2)
                mx = jx + math.cos(ta + 0.14) * (tl * 0.55)
                my = jy + math.sin(ta + 0.14) * (tl * 0.55)
                ex = jx + math.cos(ta) * tl
                ey = jy + math.sin(ta) * tl
                g.draw_line(jx, jy, mx, my, jcol, 150, 1)
                g.draw_line(mx, my, ex, ey, (220, 250, 255), 110, 1)
            # Top-down concentric translucent dome rings
            g.fill_circle(int(jx), int(jy), int(rad), jcol, 72)
            g.draw_circle(int(jx), int(jy), int(rad), jcol, 220)
            g.draw_circle(int(jx), int(jy), max(3, int(rad * 0.58)), (235, 252, 255), 165)
            g.fill_circle(int(jx), int(jy), max(2, int(rad * 0.24)), (245, 255, 255), 195)

        # 6. Top-Down Water Surface Expanding Neon Ripples & Floating Bioluminescent Plankton
        for rp in self.ripples:
            rx, ry, r, _, af, rcol = rp
            a1 = int(af * 175)
            g.draw_circle(int(rx), int(ry), int(r), rcol, a1)
            if r > 10:
                g.draw_circle(int(rx), int(ry), int(r * 0.72), rcol, int(a1 * 0.52))

        for px, py, _, ph, pcol in self.plankton:
            tw = 0.4 + 0.6 * math.sin(t * 3.1 + ph)
            g.fill_rect(int(px), int(py), 2, 2, pcol, int(200 * tw))
