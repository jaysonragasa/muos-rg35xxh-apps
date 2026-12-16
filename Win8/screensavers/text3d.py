#!/usr/bin/env python3
"""Classic Windows 3D Text Screensaver (Perspective Extruded Shaded 3D Block Mesh)."""

import math

from metro_gfx import SCREEN_W, SCREEN_H
from screensavers.base import BaseScreenSaver, ScreenSaverRegistry, hsv_to_rgb

FONT_5X7 = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "G": ["01110", "10001", "10000", "10111", "10001", "10001", "01110"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    "J": ["00111", "00010", "00010", "00010", "10010", "10010", "01100"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "Q": ["01110", "10001", "10001", "10001", "10101", "10010", "01101"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    "X": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    "0": ["01110", "10011", "10101", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00110", "01000", "10000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["01110", "10000", "11110", "10001", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00001", "01110"],
    "!": ["00100", "00100", "00100", "00100", "00100", "00000", "00100"],
    "-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    ".": ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    ":": ["00000", "01100", "01100", "00000", "01100", "01100", "00000"],
    "?": ["01110", "10001", "00001", "00110", "00100", "00000", "00100"],
    "+": ["00000", "00100", "00100", "11111", "00100", "00100", "00000"],
    "&": ["01100", "10010", "10100", "01000", "10101", "10010", "01101"],
    "/": ["00001", "00010", "00010", "00100", "01000", "01000", "10000"],
    "'": ["00100", "00100", "01000", "00000", "00000", "00000", "00000"],
    "_": ["00000", "00000", "00000", "00000", "00000", "00000", "11111"],
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
}

_STATIC_TEXT3D_RGB = {
    "blue":    (46, 178, 245),
    "green":   (72, 232, 118),
    "gold":    (250, 206, 54),
    "crimson": (238, 66, 78),
    "chrome":  (214, 224, 238),
}


@ScreenSaverRegistry.register
class Text3DSaver(BaseScreenSaver):
    saver_id = "text3d"
    display_name = "3D Text"

    def __init__(self, gfx=None, cfg=None):
        super().__init__(gfx, cfg)
        c = cfg or {}
        self.text = (c.get("text3d") or "MuOS Live Tiles").strip()[:16]
        self.style = c.get("text3d_style", "Spin")
        self.color_mode = c.get("text3d_color", "rainbow")
        self.t = 0.0
        self.voxels = []
        self.mesh_w = 10.0
        self._build_mesh()

    def _build_mesh(self):
        grid = []
        for ch in self.text.upper():
            bm = FONT_5X7.get(ch, FONT_5X7[" "])
            if not grid:
                grid = [list(r) for r in bm]
            else:
                for ri in range(7):
                    grid[ri].append("0")
                    grid[ri].extend(list(bm[ri]))
        if not grid:
            self.voxels = []
            return
        w, h = len(grid[0]), 7
        cx, cy = w * 0.5, h * 0.5
        blocks = []
        for y in range(h):
            x = 0
            while x < w:
                if grid[y][x] == "1":
                    x0 = x
                    while x < w and grid[y][x] == "1":
                        x += 1
                    blocks.append((x0 - cx, x - cx, y - cy, y + 1 - cy))
                else:
                    x += 1
        self.voxels = blocks
        self.mesh_w = max(8.0, float(w))

    def update(self, dt: float, speed: float):
        self.t += dt * speed

    def render(self, g, draw_backdrop_fn=None):
        g.clear(0, 0, 0)
        if not self.voxels:
            return
        t = self.t
        if self.style == "See-Saw":
            ry, rx, rz = math.sin(t * 1.15) * 0.85, math.sin(t * 0.65) * 0.28, 0.0
        elif self.style == "Wobble":
            ry, rx, rz = math.sin(t * 1.0) * 0.55, math.cos(t * 1.3) * 0.45, math.sin(t * 0.8) * 0.25
        elif self.style == "Tumble":
            ry, rx, rz = t * 0.95, t * 0.62, t * 0.35
        else:
            ry, rx, rz = t * 1.05, math.sin(t * 0.7) * 0.32, 0.0

        cy_r, sy_r = math.cos(ry), math.sin(ry)
        cx_r, sx_r = math.cos(rx), math.sin(rx)
        cz_r, sz_r = math.cos(rz), math.sin(rz)

        ox = SCREEN_W * 0.5 + math.sin(t * 0.42) * 32.0
        oy = SCREEN_H * 0.5 + math.cos(t * 0.55) * 28.0
        cam_z = max(36.0, self.mesh_w * 1.32)
        focal = 520.0
        depth = 1.75
        if self.color_mode in _STATIC_TEXT3D_RGB:
            base_r, base_g, base_b = _STATIC_TEXT3D_RGB[self.color_mode]
        else:
            base_r, base_g, base_b = hsv_to_rgb((0.55 + t * 0.04) % 1.0, 0.78, 1.0)
        lx, ly, lz = -0.35, -0.52, -0.78

        def xform(x, y, z):
            x1 = x * cy_r + z * sy_r
            z1 = -x * sy_r + z * cy_r
            y2 = y * cx_r - z1 * sx_r
            z2 = y * sx_r + z1 * cx_r
            return x1 * cz_r - y2 * sz_r, x1 * sz_r + y2 * cz_r, z2 + cam_z

        faces = (
            (0, 1, 2, 3, 1.05), (5, 4, 7, 6, 0.85), (4, 5, 1, 0, 0.95),
            (3, 2, 6, 7, 0.70), (4, 0, 3, 7, 0.80), (1, 5, 6, 2, 0.80),
        )
        sqrt = math.sqrt
        quads = []
        for x0, x1, y0, y1 in self.voxels:
            p = (
                xform(x0, y0, -depth), xform(x1, y0, -depth),
                xform(x1, y1, -depth), xform(x0, y1, -depth),
                xform(x0, y0,  depth), xform(x1, y0,  depth),
                xform(x1, y1,  depth), xform(x0, y1,  depth),
            )
            for i0, i1, i2, i3, tint in faces:
                a, b, c, d = p[i0], p[i1], p[i2], p[i3]
                ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
                vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
                nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
                if nx * a[0] + ny * a[1] + nz * a[2] >= 0.0:
                    continue
                dot = (nx * lx + ny * ly + nz * lz) / (sqrt(nx * nx + ny * ny + nz * nz) + 1e-6)
                if dot < 0.0:
                    dot = 0.0
                lit = (0.28 + 0.72 * dot) * tint
                spec = (dot * dot * dot * dot * dot * dot) * 110.0
                col = (min(255, int(base_r * lit + spec)),
                       min(255, int(base_g * lit + spec)),
                       min(255, int(base_b * lit + spec)))
                ia, ib, ic, id_ = focal / a[2], focal / b[2], focal / c[2], focal / d[2]
                quads.append((
                    a[2] + b[2] + c[2] + d[2],
                    ox + a[0] * ia, oy + a[1] * ia,
                    ox + b[0] * ib, oy + b[1] * ib,
                    ox + c[0] * ic, oy + c[1] * ic,
                    ox + d[0] * id_, oy + d[1] * id_,
                    col,
                ))

        quads.sort(key=lambda q: q[0], reverse=True)
        fq = g.fill_quad
        for _, x0, y0, x1, y1, x2, y2, x3, y3, col in quads:
            fq(x0, y0, x1, y1, x2, y2, x3, y3, col, 255)
