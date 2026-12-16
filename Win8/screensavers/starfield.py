#!/usr/bin/env python3
"""3D Warp Starfield with Tumbling Faceted 3D Asteroids & Streaking Meteors."""

import ctypes
import math
import random

from metro_gfx import SCREEN_H, SCREEN_W, SDL_Rect, clamp01, sdl
from screensavers.base import BaseScreenSaver, ScreenSaverRegistry

# Base unit icosahedron (12 vertices, 20 triangular faces) for rocky 3D asteroids
_PHI = (1.0 + math.sqrt(5.0)) * 0.5
_INV = 1.0 / math.sqrt(1.0 + _PHI * _PHI)
_ICO_VERTS = [
    (-1 * _INV,  _PHI * _INV, 0.0), ( 1 * _INV,  _PHI * _INV, 0.0),
    (-1 * _INV, -_PHI * _INV, 0.0), ( 1 * _INV, -_PHI * _INV, 0.0),
    (0.0, -1 * _INV,  _PHI * _INV), (0.0,  1 * _INV,  _PHI * _INV),
    (0.0, -1 * _INV, -_PHI * _INV), (0.0,  1 * _INV, -_PHI * _INV),
    ( _PHI * _INV, 0.0, -1 * _INV), ( _PHI * _INV, 0.0,  1 * _INV),
    (-_PHI * _INV, 0.0, -1 * _INV), (-_PHI * _INV, 0.0,  1 * _INV),
]
_ICO_FACES = (
    (0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11),
    (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8),
    (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9),
    (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1),
)

STAR_COLORS = (
    (255, 255, 255),
    (200, 226, 255),
    (176, 242, 255),
    (255, 240, 200),
    (255, 204, 162),
)

ROCK_PALETTE = (
    (148, 142, 136),  # Lunar Slate
    (156, 132, 112),  # Ochre Basalt
    (124, 130, 142),  # Iron-Nickel Asteroid
    (168, 148, 126),  # Dusty Sandstone Rock
    (120, 146, 166),  # Icy Comet Core
)


class _Asteroid:
    """Unique perturbed 3D faceted rocky asteroid."""

    __slots__ = (
        "x", "y", "z", "vx", "vy", "vz",
        "rx", "ry", "rz", "vrx", "vry", "vrz",
        "radius", "color", "verts", "crater_faces",
    )

    def __init__(self, prewarm: bool = False, speed_mult: float = 1.0):
        # Generate a unique jagged 3D rock silhouette by radially perturbing the icosahedron
        sx = random.uniform(0.82, 1.24)
        sy = random.uniform(0.78, 1.22)
        sz = random.uniform(0.80, 1.24)
        self.verts = [
            (
                vx * sx * random.uniform(0.74, 1.26),
                vy * sy * random.uniform(0.74, 1.26),
                vz * sz * random.uniform(0.74, 1.26),
            )
            for vx, vy, vz in _ICO_VERTS
        ]
        # Pick 3-5 faces to be slightly darker crater depressions
        self.crater_faces = set(random.sample(range(len(_ICO_FACES)), random.randint(3, 5)))
        self.color = random.choice(ROCK_PALETTE)
        self.respawn(prewarm=prewarm, speed_mult=speed_mult)

    def respawn(self, prewarm: bool = False, speed_mult: float = 1.0):
        # Keep a small safe corridor right at dead center (0,0) so rocks fly past dramatically
        ang = random.uniform(0.0, math.tau)
        dist = random.uniform(1.6, 11.5)
        self.x = math.cos(ang) * dist
        self.y = math.sin(ang) * dist * 0.78
        self.z = random.uniform(4.5, 44.0) if prewarm else random.uniform(34.0, 48.0)
        self.vx = random.uniform(-0.45, 0.45)
        self.vy = random.uniform(-0.35, 0.35)
        self.vz = random.uniform(7.5, 14.5) * speed_mult
        self.rx = random.uniform(0.0, math.tau)
        self.ry = random.uniform(0.0, math.tau)
        self.rz = random.uniform(0.0, math.tau)
        self.vrx = random.uniform(-1.5, 1.5)
        self.vry = random.uniform(-1.6, 1.6)
        self.vrz = random.uniform(-1.2, 1.2)
        self.radius = random.uniform(0.48, 1.25)


@ScreenSaverRegistry.register
class StarfieldAsteroidsSaver(BaseScreenSaver):
    """3D Warp Starfield with Tumbling Shaded 3D Asteroids & Meteors."""

    saver_id = "starfield"
    display_name = "Starfield + Asteroids"

    def __init__(self, gfx=None, cfg=None):
        super().__init__(gfx, cfg)
        self.mode = (cfg or {}).get("starfield_mode", "normal")
        self.t = 0.0
        self.bg_tex = None
        self._dst = SDL_Rect(0, 0, SCREEN_W, SCREEN_H)

        if self.mode == "dense":
            self.n_stars = 165
            self.n_asteroids = 22
            self.warp_mult = 1.05
        elif self.mode == "warp":
            self.n_stars = 215
            self.n_asteroids = 11
            self.warp_mult = 1.85
        else:
            self.n_stars = 185
            self.n_asteroids = 15
            self.warp_mult = 1.18

        if self.gfx and self.gfx.rend:
            self.bg_tex = self.gfx.capture_to_texture(self._draw_nebula_bg)

        # Stars: [x, y, z, prev_z, col_idx, spd_factor]
        self.stars = [self._new_star(prewarm=True) for _ in range(self.n_stars)]
        self.asteroids = [_Asteroid(prewarm=True, speed_mult=self.warp_mult) for _ in range(self.n_asteroids)]

        # Occasional streaking comets / meteors: [x, y, vx, vy, life, max_life, rgb]
        self.meteors = []
        self.meteor_cd = 1.6 if self.mode == "warp" else 3.2

    def destroy(self):
        if self.bg_tex:
            sdl.SDL_DestroyTexture(self.bg_tex)
            self.bg_tex = None

    def _draw_nebula_bg(self, g):
        """Render a silky smooth deep-space nebula backdrop once into a GPU texture."""
        g.clear(2, 3, 9)
        nebulae = [
            (150, 125, 195, (28, 46, 118), 4),
            (485, 345, 215, (72, 26, 112), 4),
            (325, 240, 230, (14, 38, 76),  3),
            (515, 110, 155, (20, 74, 102), 3),
        ]
        # 18 soft concentric layers per nebula cloud -> zero circular step banding!
        for cx, cy, max_r, col, step_a in nebulae:
            for i in range(18, 0, -1):
                rad = int(max_r * i / 18)
                g.fill_circle(cx, cy, rad, col, step_a)

        # Faint static distant galaxy dust pinpoints
        rng = random.Random(101)
        for _ in range(85):
            sx = rng.randint(4, SCREEN_W - 4)
            sy = rng.randint(4, SCREEN_H - 4)
            a = rng.randint(35, 105)
            g.fill_rect(sx, sy, 1, 1, (195, 218, 255), a)

    def _new_star(self, prewarm: bool = False):
        x = random.uniform(-22.0, 22.0)
        y = random.uniform(-16.5, 16.5)
        if abs(x) < 0.8 and abs(y) < 0.8:
            x += 1.6 if x >= 0 else -1.6
        z = random.uniform(1.5, 42.0) if prewarm else random.uniform(34.0, 44.0)
        return [x, y, z, z, random.randrange(len(STAR_COLORS)), random.uniform(0.85, 1.35)]

    def update(self, dt: float, speed: float):
        s_dt = min(dt, 0.05) * speed
        self.t += s_dt
        star_vz = 18.5 * self.warp_mult * s_dt

        for st in self.stars:
            st[3] = st[2]
            st[2] -= star_vz * st[5]
            if st[2] <= 0.45:
                ns = self._new_star(prewarm=False)
                st[0], st[1], st[2], st[3], st[4], st[5] = ns

        for ast in self.asteroids:
            ast.x += ast.vx * s_dt
            ast.y += ast.vy * s_dt
            ast.z -= ast.vz * s_dt
            ast.rx += ast.vrx * s_dt
            ast.ry += ast.vry * s_dt
            ast.rz += ast.vrz * s_dt
            if ast.z <= 1.55 or abs(ast.x) > 26.0 or abs(ast.y) > 20.0:
                ast.respawn(prewarm=False, speed_mult=self.warp_mult)

        # Spawn & advance streaking meteors
        self.meteor_cd -= s_dt
        if self.meteor_cd <= 0.0:
            self.meteor_cd = random.uniform(1.1, 2.8) if self.mode == "warp" else random.uniform(3.2, 6.8)
            from_left = random.random() < 0.5
            mx = -20.0 if from_left else SCREEN_W + 20.0
            my = random.uniform(30.0, SCREEN_H * 0.65)
            vx = random.uniform(420.0, 680.0) * (1.0 if from_left else -1.0)
            vy = random.uniform(90.0, 240.0)
            col = random.choice(((140, 240, 255), (255, 232, 168), (195, 220, 255)))
            self.meteors.append([mx, my, vx, vy, 0.0, random.uniform(0.7, 1.25), col])

        alive_m = []
        for m in self.meteors:
            m[0] += m[2] * s_dt
            m[1] += m[3] * s_dt
            m[4] += s_dt
            if m[4] < m[5]:
                alive_m.append(m)
        self.meteors = alive_m

    def _render_asteroid(self, g, ast: _Asteroid, van_x: float, van_y: float):
        # Compute 3x3 rotation matrix from (rx, ry, rz)
        cx, sx = math.cos(ast.rx), math.sin(ast.rx)
        cy, sy = math.cos(ast.ry), math.sin(ast.ry)
        cz, sz = math.cos(ast.rz), math.sin(ast.rz)

        r00 = cy * cz
        r01 = sx * sy * cz - cx * sz
        r02 = cx * sy * cz + sx * sz
        r10 = cy * sz
        r11 = sx * sy * sz + cx * cz
        r12 = cx * sy * sz - sx * cz
        r20 = -sy
        r21 = sx * cy
        r22 = cx * cy

        ax, ay, az = ast.x, ast.y, ast.z
        rad = ast.radius
        fov = 385.0

        # Transform & project all 12 rock vertices once
        world_v = []
        proj_v = []
        for vx, vy, vz in ast.verts:
            wx = (r00 * vx + r01 * vy + r02 * vz) * rad + ax
            wy = (r10 * vx + r11 * vy + r12 * vz) * rad + ay
            wz = (r20 * vx + r21 * vy + r22 * vz) * rad + az
            if wz < 0.6:
                return
            inv = fov / wz
            world_v.append((wx, wy, wz))
            proj_v.append((van_x + wx * inv, van_y + wy * inv, wz))

        # Quick viewport reject
        xs = [p[0] for p in proj_v]
        ys = [p[1] for p in proj_v]
        if max(xs) < -24 or min(xs) > SCREEN_W + 24 or max(ys) < -24 or min(ys) > SCREEN_H + 24:
            return

        # Distance atmospheric fade-in from deep space
        dist_f = clamp01(1.0 - (az - 3.0) / 44.0)
        br, bg, bb = ast.color
        craters = ast.crater_faces
        # Key sunlight direction (top-left-front)
        lx, ly, lz = -0.52, -0.58, -0.627

        vis_faces = []
        for fi, (i0, i1, i2) in enumerate(_ICO_FACES):
            p0, p1, p2 = proj_v[i0], proj_v[i1], proj_v[i2]
            # 2D screen-space back-face culling (outward faces have nz < 0 => cross2d < 0)
            cross2d = (p1[0] - p0[0]) * (p2[1] - p0[1]) - (p1[1] - p0[1]) * (p2[0] - p0[0])
            if cross2d >= 0.0:
                continue

            # 3D face normal for directional sunlight diffuse shading
            w0, w1, w2 = world_v[i0], world_v[i1], world_v[i2]
            ux, uy, uz = w1[0] - w0[0], w1[1] - w0[1], w1[2] - w0[2]
            vx_, vy_, vz_ = w2[0] - w0[0], w2[1] - w0[1], w2[2] - w0[2]
            nx = uy * vz_ - uz * vy_
            ny = uz * vx_ - ux * vz_
            nz = ux * vy_ - uy * vx_
            nl = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
            nx, ny, nz = nx / nl, ny / nl, nz / nl

            diff = max(0.0, nx * lx + ny * ly + nz * lz)
            rim = max(0.0, -nx * 0.45 + ny * 0.35 - nz * 0.35) * 0.28
            shade = (0.16 + 0.88 * diff) * (0.76 if fi in craters else 1.0)
            fade = 0.25 + 0.75 * dist_f
            fr = min(255, int((br * shade + 30 * rim) * fade))
            fg = min(255, int((bg * shade + 52 * rim) * fade))
            fb = min(255, int((bb * shade + 88 * rim) * fade))

            z_avg = (p0[2] + p1[2] + p2[2]) * 0.3333
            vis_faces.append((z_avg, p0[0], p0[1], p1[0], p1[1], p2[0], p2[1], (fr, fg, fb), diff > 0.62))

        vis_faces.sort(key=lambda f: f[0], reverse=True)
        ft = g.fill_tri
        dl = g.draw_line
        for _, x0, y0, x1, y1, x2, y2, col, is_lit in vis_faces:
            ft(x0, y0, x1, y1, x2, y2, col, 255)
            # Subtle crisp facet highlight edge on sunlit ridges
            if is_lit and az < 22.0:
                ec = (min(255, col[0] + 28), min(255, col[1] + 28), min(255, col[2] + 32))
                dl(x0, y0, x1, y1, ec, 120, 1)

    def render(self, g, draw_backdrop_fn=None):
        # 1. Blit cached deep-space nebula backdrop in 1 GPU call
        if self.bg_tex:
            d = self._dst
            d.x, d.y, d.w, d.h = 0, 0, SCREEN_W, SCREEN_H
            sdl.SDL_RenderCopy(g.rend, self.bg_tex, None, ctypes.byref(d))
        else:
            g.clear(2, 3, 9)

        # Gentle banking flight vanishing point
        van_x = SCREEN_W * 0.5 + math.sin(self.t * 0.31) * 56.0
        van_y = SCREEN_H * 0.5 + math.cos(self.t * 0.23) * 34.0
        fov = 385.0

        # 2. 3D Warp Stars with velocity streaks
        dl = g.draw_line
        fr = g.fill_rect
        scols = STAR_COLORS
        streak_boost = 1.65 if self.mode == "warp" else 1.0
        for sx3, sy3, z, pz, ci, _ in self.stars:
            inv = fov / z
            x = van_x + sx3 * inv
            y = van_y + sy3 * inv
            if x < -10 or x > SCREEN_W + 10 or y < -10 or y > SCREEN_H + 10:
                continue
            # Slightly extend previous position for crisp warp streak trails
            z_tail = z + (pz - z) * (1.8 * streak_boost) + 0.15
            inv_p = fov / z_tail
            px = van_x + sx3 * inv_p
            py = van_y + sy3 * inv_p

            bright = clamp01(1.0 - (z - 1.0) / 42.0)
            col = scols[ci]
            alp = int(65 + 190 * bright * bright)
            if abs(x - px) + abs(y - py) > 1.8:
                dl(px, py, x, y, col, alp, 1)
            sz = 3 if z < 7.5 else (2 if z < 19.0 else 1)
            fr(int(x) - sz // 2, int(y) - sz // 2, sz, sz, col, min(255, alp + 35))

        # 3. Streaking Comets / Meteors
        for mx, my, vx, vy, life, max_life, mcol in self.meteors:
            af = clamp01(1.0 - life / max_life)
            tx = mx - vx * 0.085
            ty = my - vy * 0.085
            dl(tx, ty, mx, my, mcol, int(190 * af), 2)
            g.fill_circle(int(mx), int(my), 2, (255, 255, 255), int(245 * af))

        # 4. 3D Tumbling Faceted Asteroids sorted far -> near (Painter's Algorithm)
        for ast in sorted(self.asteroids, key=lambda a: a.z, reverse=True):
            self._render_asteroid(g, ast, van_x, van_y)
