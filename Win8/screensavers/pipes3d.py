#!/usr/bin/env python3
"""Classic Windows 95 3D Pipes Screensaver (Shaded 3D Cylinders, Ball Joints & Utah Teapot Easter Egg)."""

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

GRID_X, GRID_Y, GRID_Z = 11, 8, 9
HALF_X, HALF_Y, HALF_Z = (GRID_X - 1) * 0.5, (GRID_Y - 1) * 0.5, (GRID_Z - 1) * 0.5

DIRS = (
    (1, 0, 0), (-1, 0, 0),
    (0, 1, 0), (0, -1, 0),
    (0, 0, 1), (0, 0, -1),
)

PALETTES = {
    "classic": [
        (36, 118, 228),   # Win95 Cobalt Blue
        (216, 46, 52),    # Ruby Red
        (38, 184, 78),    # Emerald Green
        (232, 188, 34),   # Royal Gold
        (182, 192, 208),  # Brushed Chrome
        (164, 62, 214),   # Amethyst Violet
        (26, 186, 198),   # Teal Cyan
        (232, 116, 36),   # Copper Orange
    ],
    "candy": [
        (246, 58, 128),   # Hot Berry Pink
        (34, 224, 218),   # Electric Mint
        (252, 212, 42),   # Lemon Pop
        (158, 76, 252),   # Neon Violet
        (252, 92, 54),    # Tangerine
        (64, 232, 116),   # Acid Lime
        (238, 242, 250),  # Candy White
        (54, 152, 255),   # Sky Blue
    ],
    "chrome": [
        (216, 224, 236),  # Polished Silver
        (240, 196, 68),   # 24K Gold
        (156, 174, 196),  # Steel Blue
        (216, 138, 76),   # Burnished Bronze
        (188, 198, 212),  # Titanium
        (232, 168, 108),  # Rose Copper
        (134, 148, 168),  # Gunmetal
        (246, 224, 146),  # Champagne Gold
    ],
}


def _make_sphere_tex(rend, rgb: tuple[int, int, int], sz: int = 44):
    """Pre-render a Phong-shaded 3D metallic sphere texture with pure white specular glint."""
    buf = bytearray(sz * sz * 4)
    br, bg, bb = rgb
    cx = cy = sz * 0.5
    rad = sz * 0.46
    # Normalized key light direction (top-left-front)
    lx, ly, lz = -0.48, -0.58, 0.658
    # Halfway vector for Blinn-Phong specular (light + view(0,0,1))
    hx, hy, hz = lx, ly, lz + 1.0
    hl = math.sqrt(hx * hx + hy * hy + hz * hz)
    hx, hy, hz = hx / hl, hy / hl, hz / hl

    for y in range(sz):
        ny = (y + 0.5 - cy) / rad
        for x in range(sz):
            nx = (x + 0.5 - cx) / rad
            r2 = nx * nx + ny * ny
            if r2 > 1.0:
                continue
            nz = math.sqrt(max(0.0, 1.0 - r2))
            diff = max(0.0, nx * lx + ny * ly + nz * lz)
            ndh = max(0.0, nx * hx + ny * hy + nz * hz)
            spec = (ndh ** 18) * 0.95
            rim = ((1.0 - nz) ** 2.2) * 0.24
            shade = 0.22 + 0.84 * diff
            r = min(255, int(br * shade + 255 * spec + 120 * rim))
            g = min(255, int(bg * shade + 255 * spec + 135 * rim))
            b = min(255, int(bb * shade + 255 * spec + 165 * rim))
            # Soft anti-aliased edge
            a = 255 if r2 < 0.88 else int(clamp01((1.0 - r2) / 0.12) * 255)
            off = (y * sz + x) * 4
            buf[off], buf[off + 1], buf[off + 2], buf[off + 3] = r, g, b, a

    tex = sdl.SDL_CreateTexture(rend, SDL_PIXELFORMAT_ABGR8888, 0, sz, sz)
    if tex:
        raw = (ctypes.c_uint8 * len(buf)).from_buffer(buf)
        sdl.SDL_UpdateTexture(tex, None, ctypes.byref(raw), sz * 4)
        sdl.SDL_SetTextureBlendMode(tex, 1)
    return tex


def _make_teapot_tex(rend, sz: int = 48):
    """Pre-render the classic Windows 95 3D Pipes Utah Teapot Easter-egg joint sprite!"""
    buf = bytearray(sz * sz * 4)
    br, bg, bb = 238, 198, 62  # Shiny golden teapot
    lx, ly, lz = -0.45, -0.58, 0.68
    cx, cy = sz * 0.48, sz * 0.56

    for y in range(sz):
        for x in range(sz):
            dx = (x + 0.5 - cx) / (sz * 0.27)
            dy = (y + 0.5 - cy) / (sz * 0.22)
            # Teapot body (squashed sphere), lid knob, spout (right), handle (left)
            in_body = (dx * dx + dy * dy <= 1.0) and (dy > -0.78)
            kx, ky = (x + 0.5 - cx) / (sz * 0.08), (y + 0.5 - (cy - sz * 0.22)) / (sz * 0.07)
            in_knob = (kx * kx + ky * ky <= 1.0)
            # Spout curve on right
            sx = (x + 0.5 - (cx + sz * 0.29)) / (sz * 0.17)
            sy = (y + 0.5 - (cy - sz * 0.04 - sx * sz * 0.10)) / (sz * 0.065)
            in_spout = (-0.45 <= sx <= 0.95) and (abs(sy) <= 1.0 - 0.35 * max(0.0, sx))
            # Handle ring on left
            hx_d = (x + 0.5 - (cx - sz * 0.28)) / (sz * 0.13)
            hy_d = (y + 0.5 - (cy - sz * 0.01)) / (sz * 0.14)
            hr = math.sqrt(hx_d * hx_d + hy_d * hy_d)
            in_handle = (0.55 <= hr <= 1.0) and (hx_d <= 0.4)

            if not (in_body or in_knob or in_spout or in_handle):
                continue

            if in_body:
                nx, ny = dx * 0.85, dy * 0.85
                nz = math.sqrt(max(0.05, 1.0 - min(0.95, nx * nx + ny * ny)))
            elif in_knob:
                nx, ny = kx * 0.7, ky * 0.7
                nz = math.sqrt(max(0.1, 1.0 - min(0.9, nx * nx + ny * ny)))
            else:
                nx, ny, nz = -0.2, -0.35, 0.91

            diff = max(0.0, nx * lx + ny * ly + nz * lz)
            spec = (max(0.0, diff) ** 12) * 0.85
            shade = 0.28 + 0.78 * diff
            r = min(255, int(br * shade + 255 * spec))
            g = min(255, int(bg * shade + 255 * spec))
            b = min(255, int(bb * shade + 255 * spec))
            off = (y * sz + x) * 4
            buf[off], buf[off + 1], buf[off + 2], buf[off + 3] = r, g, b, 255

    tex = sdl.SDL_CreateTexture(rend, SDL_PIXELFORMAT_ABGR8888, 0, sz, sz)
    if tex:
        raw = (ctypes.c_uint8 * len(buf)).from_buffer(buf)
        sdl.SDL_UpdateTexture(tex, None, ctypes.byref(raw), sz * 4)
        sdl.SDL_SetTextureBlendMode(tex, 1)
    return tex


@ScreenSaverRegistry.register
class Pipes3DSaver(BaseScreenSaver):
    """Windows 95 OpenGL-inspired 3D Pipes screensaver."""

    saver_id = "pipes3d"
    display_name = "3D Pipes (Win 95)"

    def __init__(self, gfx=None, cfg=None):
        super().__init__(gfx, cfg)
        self.style = (cfg or {}).get("pipes_style", "classic")
        self.palette = PALETTES.get(self.style, PALETTES["classic"])
        self.sphere_texs = []
        self.teapot_tex = None
        self._dst = SDL_Rect(0, 0, 1, 1)
        if self.gfx and self.gfx.rend:
            for rgb in self.palette:
                self.sphere_texs.append(_make_sphere_tex(self.gfx.rend, rgb, sz=44))
            self.teapot_tex = _make_teapot_tex(self.gfx.rend, sz=48)
        self.t = 0.0
        self.reset_scene()

    def destroy(self):
        for tex in self.sphere_texs:
            if tex:
                sdl.SDL_DestroyTexture(tex)
        self.sphere_texs.clear()
        if self.teapot_tex:
            sdl.SDL_DestroyTexture(self.teapot_tex)
            self.teapot_tex = None

    def reset_scene(self):
        self.occupied = set()
        # Completed pipe segments: (p0, p1, col_idx)
        self.segments = []
        # Completed joints: (pos, col_idx, kind)  kind: "cap"|"ball"|"teapot"
        self.joints = []
        self.active = []  # Currently growing pipe builders
        self.color_cursor = random.randint(0, len(self.palette) - 1)
        self.pipes_spawned = 0
        self.hold_timer = 0.0
        self.fade_out = 0.0
        self.cam_yaw_off = random.uniform(-0.4, 0.4)
        self._spawn_pipe()
        self._spawn_pipe()
        self._spawn_pipe()

    def _free_cell(self):
        for _ in range(90):
            c = (
                random.randint(0, GRID_X - 1),
                random.randint(0, GRID_Y - 1),
                random.randint(0, GRID_Z - 1),
            )
            if c not in self.occupied:
                return c
        return None

    def _valid_neighbors(self, cell):
        cx, cy, cz = cell
        out = []
        for d in DIRS:
            nx, ny, nz = cx + d[0], cy + d[1], cz + d[2]
            if 0 <= nx < GRID_X and 0 <= ny < GRID_Y and 0 <= nz < GRID_Z:
                nc = (nx, ny, nz)
                if nc not in self.occupied:
                    out.append((d, nc))
        return out

    def _spawn_pipe(self):
        if len(self.segments) >= 132 or self.pipes_spawned >= 10:
            return False
        start = self._free_cell()
        if start is None:
            return False
        nbrs = self._valid_neighbors(start)
        if not nbrs:
            return False
        d, nxt = random.choice(nbrs)
        cidx = self.color_cursor % len(self.palette)
        self.color_cursor += 1
        self.pipes_spawned += 1
        self.occupied.add(start)
        self.occupied.add(nxt)
        self.joints.append((start, cidx, "cap"))
        self.active.append({
            "p0": start,
            "p1": nxt,
            "dir": d,
            "col": cidx,
            "prog": 0.0,
            "steps": 1,
            "max_steps": random.randint(26, 40),
        })
        return True

    def update(self, dt: float, speed: float):
        s_dt = min(dt, 0.05) * speed
        self.t += s_dt

        if self.hold_timer > 0.0:
            self.hold_timer -= s_dt
            if self.hold_timer <= 0.75:
                self.fade_out = clamp01(1.0 - self.hold_timer / 0.75)
            if self.hold_timer <= 0.0:
                self.reset_scene()
            return

        grow_rate = 5.4 * s_dt
        still_active = []
        for p in self.active:
            p["prog"] += grow_rate
            if p["prog"] >= 1.0:
                self.segments.append((p["p0"], p["p1"], p["col"]))
                cur = p["p1"]
                if p["steps"] >= p["max_steps"] or len(self.segments) >= 136:
                    self.joints.append((cur, p["col"], "cap"))
                    continue
                nbrs = self._valid_neighbors(cur)
                if not nbrs:
                    self.joints.append((cur, p["col"], "cap"))
                    continue

                # Classic Win95 bias: continue straight ~60% of the time if possible
                straight = None
                for d, nc in nbrs:
                    if d == p["dir"]:
                        straight = (d, nc)
                        break
                if straight and random.random() < 0.60:
                    nd, nxt = straight
                    # Occasional collar ring on long straight pipes
                    if p["steps"] % 4 == 0:
                        self.joints.append((cur, p["col"], "ring"))
                else:
                    turns = [x for x in nbrs if x[0] != p["dir"]]
                    nd, nxt = random.choice(turns if turns else nbrs)
                    jkind = "teapot" if (self.teapot_tex and random.random() < 0.045) else "ball"
                    self.joints.append((cur, p["col"], jkind))

                self.occupied.add(nxt)
                p["p0"] = cur
                p["p1"] = nxt
                p["dir"] = nd
                p["prog"] = 0.0
                p["steps"] += 1
                still_active.append(p)
            else:
                still_active.append(p)

        self.active = still_active
        while len(self.active) < 3 and len(self.segments) < 150 and self.pipes_spawned < 12:
            if not self._spawn_pipe():
                break

        if not self.active:
            self.hold_timer = 1.9

    def _project(self, gx: float, gy: float, gz: float, cy: float, sy: float, cp: float, sp: float):
        x = gx - HALF_X
        y = gy - HALF_Y
        z = gz - HALF_Z
        # Rotate around Y (yaw) then X (pitch)
        x1 = x * cy + z * sy
        z1 = -x * sy + z * cy
        y2 = y * cp - z1 * sp
        z2 = y * sp + z1 * cp + 10.6
        if z2 < 1.2:
            z2 = 1.2
        inv = 500.0 / z2
        return SCREEN_W * 0.5 + x1 * inv, SCREEN_H * 0.5 - y2 * inv, z2, inv

    def _draw_pipe_segment(self, g, x0: float, y0: float, r0: float, x1: float, y1: float, r1: float, rgb):
        dx = x1 - x0
        dy = y1 - y0
        length = math.hypot(dx, dy)
        if length < 0.8:
            return
        # Perpendicular unit normal pointing toward top-left key light (-0.6, -0.8)
        nx = -dy / length
        ny = dx / length
        if nx * (-0.6) + ny * (-0.8) < 0.0:
            nx, ny = -nx, -ny

        br, bg, bb = rgb
        c_dark = (int(br * 0.34), int(bg * 0.34), int(bb * 0.38))
        c_mid = (int(br * 0.78), int(bg * 0.78), int(bb * 0.80))
        c_lit = (min(255, int(br * 1.08 + 24)), min(255, int(bg * 1.08 + 24)), min(255, int(bb * 1.08 + 26)))
        c_spec = (min(255, int(br * 0.45 + 150)), min(255, int(bg * 0.45 + 150)), min(255, int(bb * 0.45 + 155)))

        # 4 layered tapered quads = smooth Phong-shaded cylinder in 4 fast calls!
        bands = (
            (-1.00, 1.00, c_dark),
            (-0.78, 0.88, c_mid),
            (-0.14, 0.76, c_lit),
            (0.22, 0.52, c_spec),
        )
        fq = g.fill_quad
        for s_lo, s_hi, col in bands:
            ax0 = x0 + nx * (r0 * s_lo)
            ay0 = y0 + ny * (r0 * s_lo)
            bx0 = x0 + nx * (r0 * s_hi)
            by0 = y0 + ny * (r0 * s_hi)
            bx1 = x1 + nx * (r1 * s_hi)
            by1 = y1 + ny * (r1 * s_hi)
            ax1 = x1 + nx * (r1 * s_lo)
            ay1 = y1 + ny * (r1 * s_lo)
            fq(ax0, ay0, bx0, by0, bx1, by1, ax1, ay1, col, 255)

    def render(self, g, draw_backdrop_fn=None):
        g.clear(0, 0, 0)

        yaw = self.cam_yaw_off + math.sin(self.t * 0.22) * 0.42
        pitch = 0.22 + math.cos(self.t * 0.17) * 0.14
        cy, sy = math.cos(yaw), math.sin(yaw)
        cp, sp = math.cos(pitch), math.sin(pitch)

        draw_list = []
        proj = self._project
        r_pipe = 0.24

        # Completed pipe segments
        for p0, p1, cidx in self.segments:
            sx0, sy0, z0, inv0 = proj(p0[0], p0[1], p0[2], cy, sy, cp, sp)
            sx1, sy1, z1, inv1 = proj(p1[0], p1[1], p1[2], cy, sy, cp, sp)
            draw_list.append((
                (z0 + z1) * 0.5, 0,
                sx0, sy0, r_pipe * inv0, sx1, sy1, r_pipe * inv1, cidx,
            ))

        # Currently extruding active pipe tips
        for p in self.active:
            p0, p1, pr = p["p0"], p["p1"], p["prog"]
            ex = p0[0] + (p1[0] - p0[0]) * pr
            ey = p0[1] + (p1[1] - p0[1]) * pr
            ez = p0[2] + (p1[2] - p0[2]) * pr
            sx0, sy0, z0, inv0 = proj(p0[0], p0[1], p0[2], cy, sy, cp, sp)
            sx1, sy1, z1, inv1 = proj(ex, ey, ez, cy, sy, cp, sp)
            draw_list.append((
                (z0 + z1) * 0.5, 0,
                sx0, sy0, r_pipe * inv0, sx1, sy1, r_pipe * inv1, p["col"],
            ))
            # Moving shiny cap on the growing head
            draw_list.append((z1 - 0.04, 1, sx1, sy1, r_pipe * inv1 * 1.06, p["col"], "cap"))

        # Elbow ball joints, caps, collars & occasional Utah Teapots
        for pos, cidx, jkind in self.joints:
            sx, sy_, z, inv = proj(pos[0], pos[1], pos[2], cy, sy, cp, sp)
            mult = 1.62 if jkind == "teapot" else (1.28 if jkind == "ball" else (1.16 if jkind == "ring" else 1.04))
            draw_list.append((z - 0.03, 1, sx, sy_, r_pipe * inv * mult, cidx, jkind))

        # Painter's algorithm (far -> near)
        draw_list.sort(key=lambda item: item[0], reverse=True)

        rend = g.rend
        dst = self._dst
        rc = sdl.SDL_RenderCopy
        pal = self.palette
        stexs = self.sphere_texs
        n_stex = len(stexs)

        for item in draw_list:
            if item[1] == 0:
                _, _, sx0, sy0, r0, sx1, sy1, r1, cidx = item
                self._draw_pipe_segment(g, sx0, sy0, r0, sx1, sy1, r1, pal[cidx])
            else:
                _, _, sx, sy_, rad, cidx, jkind = item
                ir = max(3, int(rad))
                tex = self.teapot_tex if (jkind == "teapot" and self.teapot_tex) else (stexs[cidx % n_stex] if n_stex else None)
                if tex:
                    d = ir * 2
                    dst.x, dst.y, dst.w, dst.h = int(sx - ir), int(sy_ - ir), d, d
                    rc(rend, tex, None, ctypes.byref(dst))
                else:
                    g.fill_circle(int(sx), int(sy_), ir, pal[cidx], 255)

        if self.fade_out > 0.01:
            g.fill_rect(0, 0, SCREEN_W, SCREEN_H, (0, 0, 0), int(self.fade_out * 255))
