#!/usr/bin/env python3
"""
Windows 95/98 3D Maze Screensaver — Optimized Textured DDA Raycaster:
  - Precomputed ceiling/floor RGBA backdrop templates (1 slice copy per frame!)
  - Precomputed polar swirl geometry + 256-entry HSV LUT (zero sqrt/atan2 per frame!)
  - Fixed turn-then-move Right-Hand-Rule solver, floating Polyhedron & 180° ceiling flips!
"""

import ctypes
import math
import random

from metro_gfx import sdl, SDL_Rect, SDL_PIXELFORMAT_ABGR8888, SCREEN_W, SCREEN_H
from screensavers.base import BaseScreenSaver, ScreenSaverRegistry, HSV_LUT_256, hsv_to_rgb


@ScreenSaverRegistry.register
class Maze3DSaver(BaseScreenSaver):
    saver_id = "maze3d"
    display_name = "3D Maze (Win 98)"

    RW = 120
    RH = 90
    TEX = 32

    def __init__(self, gfx=None, cfg=None):
        super().__init__(gfx, cfg)
        self.style = (cfg or {}).get("maze_style", "brick_swirl")
        self.tex = sdl.SDL_CreateTexture(gfx.rend, SDL_PIXELFORMAT_ABGR8888, 1, self.RW, self.RH) if gfx else None
        self.fb = bytearray(self.RW * self.RH * 4)
        self._dst = SDL_Rect(0, 0, SCREEN_W, SCREEN_H)
        self._build_static_textures()
        self._build_bg_templates()
        self._build_swirl_lut()
        self.swirl_tex = [(0, 0, 0)] * (self.TEX * self.TEX)
        self.anim_t = 0.0
        self.flip_ang = 0.0
        self.flip_target = 0.0
        self._new_maze()

    def _build_bg_templates(self):
        """Pre-render normal & upside-down ceiling+floor RGBA buffers ONCE!"""
        RW, RH = self.RW, self.RH
        half_h = RH // 2
        norm = bytearray(RW * RH * 4)
        inv  = bytearray(RW * RH * 4)
        for y in range(RH):
            dist_f = abs(y - half_h) / float(half_h)
            shade = 0.35 + 0.65 * dist_f
            if y < half_h:
                gm = 0.88 if (y % 8 == 0) else 1.0
                row = bytes((int(172 * shade * gm), int(174 * shade * gm), int(166 * shade * gm), 255)) * RW
            else:
                pl = 0.90 if (y % 6 == 0) else 1.0
                row = bytes((int(152 * shade * pl), int(102 * shade * pl), int(58 * shade * pl), 255)) * RW
            off = y * RW * 4
            norm[off:off + RW * 4] = row
            inv_off = (RH - 1 - y) * RW * 4
            inv[inv_off:inv_off + RW * 4] = row
        self._bg_norm = bytes(norm)
        self._bg_inv  = bytes(inv)

    def _build_swirl_lut(self):
        """Precompute polar swirl terms so animating the psychedelic wall does zero sqrt/atan2."""
        T = self.TEX
        self._swirl_polar = []
        self._swirl_x = [x * 0.26 for x in range(T)]
        self._swirl_y = [y * 0.28 for y in range(T)]
        for y in range(T):
            fy = (y - 16.0) * 0.24
            for x in range(T):
                fx = (x - 16.0) * 0.24
                self._swirl_polar.append(math.hypot(fx, fy) * 2.6 + math.atan2(fy, fx) * 2.0)

    def _build_static_textures(self):
        T = self.TEX
        brick, wood, marble, glwall = [], [], [], []
        for y in range(T):
            row_id = y // 8
            mortar_y = (y % 8 == 0)
            off = 8 if (row_id & 1) else 0
            plank_seam = (y % 8 == 0)
            for x in range(T):
                # Red Brick
                if mortar_y or ((x + off) % 16 == 0):
                    brick.append((136, 130, 122))
                else:
                    n = ((x * 17 + y * 31) % 19) - 9
                    brick.append((max(0, min(255, 168 + n)), max(0, min(255, 58 + n // 2)), max(0, min(255, 42 + n // 2))))
                # Wood
                if plank_seam:
                    wood.append((82, 52, 28))
                else:
                    gr = int(math.sin(x * 0.45 + math.sin(y * 0.35) * 1.4) * 14)
                    wood.append((max(0, min(255, 148 + gr)), max(0, min(255, 98 + gr // 2)), max(0, min(255, 56 + gr // 3))))
                # Marble
                if x == 0 or y == 0:
                    marble.append((108, 114, 126))
                else:
                    v = int(172 + math.sin((x * 0.28 + y * 0.22) + math.sin(x * 0.18 - y * 0.25) * 2.2) * 42)
                    marble.append((max(0, min(255, v - 8)), max(0, min(255, v)), max(0, min(255, v + 14))))
                # OpenGL Diamond Emblem
                d = abs(x - 15.5) + abs(y - 15.5)
                if 5.5 < d < 9.5:
                    glwall.append((255, 220, 72))
                elif d <= 5.5:
                    glwall.append((27, 161, 226))
                elif x in (0, 31) or y in (0, 31):
                    glwall.append((42, 62, 96))
                else:
                    glwall.append((28, 72, 134))
        self.tex_brick, self.tex_wood, self.tex_marble, self.tex_gl = brick, wood, marble, glwall
        # Pre-shade static textures into 12 quantized distance-shade tables (bytes-ready RGBA!)
        # Eliminates 3 float multiplies + int() conversions per wall pixel during raycasting!
        self._shaded_cols = {}
        for tid, src in ((1, brick), (3, marble), (4, wood), (5, glwall)):
            levels = []
            for lv in range(12):
                sh = 0.28 + (lv / 11.0) * 0.72
                cols = []
                for tx in range(T):
                    cols.append([bytes((int(src[ty * T + tx][0] * sh),
                                        int(src[ty * T + tx][1] * sh),
                                        int(src[ty * T + tx][2] * sh), 255)) for ty in range(T)])
                levels.append(cols)
            self._shaded_cols[tid] = levels

    def _update_swirl_texture(self, t: float):
        T = self.TEX
        st = self.swirl_tex
        lut = HSV_LUT_256
        polar = self._swirl_polar
        sin = math.sin
        t1, t2, t3 = t * 1.9, t * 1.3, t * 2.4
        hue_shift = int((t * 0.12) * 256.0)
        sx_arr = [sin(xv + t1) for xv in self._swirl_x]
        sy_arr = [sin(yv - t2) for yv in self._swirl_y]
        idx = 0
        for y in range(T):
            sy = sy_arr[y]
            for x in range(T):
                v = sin(polar[idx] - t3) + sx_arr[x] + sy
                st[idx] = lut[(int(v * 46.0) + hue_shift) & 255]
                idx += 1

    def _new_maze(self):
        mw = mh = 13
        self.mw, self.mh = mw, mh
        grid = [[1] * mw for _ in range(mh)]

        def carve(cx, cy):
            grid[cy][cx] = 0
            dirs = [(2, 0), (-2, 0), (0, 2), (0, -2)]
            random.shuffle(dirs)
            for dx, dy in dirs:
                nx, ny = cx + dx, cy + dy
                if 1 <= nx < mw - 1 and 1 <= ny < mh - 1 and grid[ny][nx] == 1:
                    grid[cy + dy // 2][cx + dx // 2] = 0
                    carve(nx, ny)

        carve(1, 1)
        self.grid = grid
        self._assign_wall_types()

        self.cell = (1, 1)
        self.px, self.py = 1.5, 1.5
        self.DIRS = [(1, 0), (0, 1), (-1, 0), (0, -1)]
        self.dir_idx = 0
        for di, (dx, dy) in enumerate(self.DIRS):
            if grid[1 + dy][1 + dx] == 0:
                self.dir_idx = di
                break
        self.ang = self.dir_idx * (math.pi * 0.5)

        open_cells = [(x, y) for y in range(1, mh - 1) for x in range(1, mw - 1) if grid[y][x] == 0 and (x, y) != (1, 1)]
        open_cells.sort(key=lambda c: abs(c[0] - 1) + abs(c[1] - 1), reverse=True)
        self.trophy_cell = open_cells[0] if open_cells else (mw - 2, mh - 2)
        self.poly_cell = open_cells[len(open_cells) // 2] if len(open_cells) > 3 else None

        self.state = "idle"
        self.step_t = 0.0
        self.from_pos = (self.px, self.py)
        self.to_pos = (self.px, self.py)
        self.from_ang = self.ang
        self.to_ang = self.ang
        self.pending_move = None
        self.flip_ang = 0.0
        self.flip_target = 0.0
        self.steps_taken = 0

    def _assign_wall_types(self):
        for y in range(self.mh):
            for x in range(self.mw):
                if self.grid[y][x] != 0:
                    if self.style == "all_swirl":
                        self.grid[y][x] = 2
                    elif self.style == "classic":
                        self.grid[y][x] = 5 if ((x + y) % 9 == 0) else 1
                    elif self.style == "marble_wood":
                        self.grid[y][x] = 2 if ((x * 3 + y * 5) % 7 == 0) else (3 if (x + y) % 2 == 0 else 4)
                    else:
                        if (x * 7 + y * 11) % 5 == 0:
                            self.grid[y][x] = 2
                        elif (x * 3 + y * 5) % 13 == 0:
                            self.grid[y][x] = 5
                        else:
                            self.grid[y][x] = 1

    def _start_move_to(self, nx: int, ny: int):
        self.state = "move"
        self.step_t = 0.0
        self.from_pos = (self.px, self.py)
        self.to_pos = (nx + 0.5, ny + 0.5)
        self.cell = (nx, ny)
        self.steps_taken += 1

    def _choose_next_move(self):
        cx, cy = self.cell
        if (cx, cy) == self.trophy_cell and self.steps_taken > 6:
            self._new_maze()
            return
        if self.poly_cell and (cx, cy) == self.poly_cell:
            self.poly_cell = None
            self.flip_target = math.pi if self.flip_target < 1.0 else 0.0

        for turn in (1, 0, -1, 2):
            nd = (self.dir_idx + turn) % 4
            dx, dy = self.DIRS[nd]
            nx, ny = cx + dx, cy + dy
            if 0 <= nx < self.mw and 0 <= ny < self.mh and self.grid[ny][nx] == 0:
                if turn == 0:
                    self._start_move_to(nx, ny)
                else:
                    self.state = "turn"
                    self.step_t = 0.0
                    self.from_ang = self.ang
                    delta_a = (math.pi * 0.5) if turn == 1 else ((-math.pi * 0.5) if turn == -1 else math.pi)
                    self.to_ang = self.ang + delta_a
                    self.dir_idx = nd
                    self.pending_move = (nx, ny)
                return

    def update(self, dt: float, speed: float):
        s_dt = dt * speed
        self.anim_t += s_dt
        if abs(self.flip_target - self.flip_ang) > 0.005:
            step = min(abs(self.flip_target - self.flip_ang), s_dt * 3.8)
            self.flip_ang += step if self.flip_target > self.flip_ang else -step

        if self.state == "idle":
            self._choose_next_move()
        elif self.state == "move":
            self.step_t += s_dt / 0.48
            if self.step_t >= 1.0:
                self.px, self.py = self.to_pos
                self.state = "idle"
            else:
                p = self.step_t
                self.px = self.from_pos[0] + (self.to_pos[0] - self.from_pos[0]) * p
                self.py = self.from_pos[1] + (self.to_pos[1] - self.from_pos[1]) * p
        elif self.state == "turn":
            dur = 0.36 if abs(self.to_ang - self.from_ang) < 2.0 else 0.58
            self.step_t += s_dt / dur
            if self.step_t >= 1.0:
                self.ang = self.to_ang % math.tau
                if self.pending_move is not None:
                    nx, ny = self.pending_move
                    self.pending_move = None
                    self._start_move_to(nx, ny)
                else:
                    self.state = "idle"
            else:
                ep = self.step_t * self.step_t * (3.0 - 2.0 * self.step_t)
                self.ang = self.from_ang + (self.to_ang - self.from_ang) * ep

    def render(self, g, draw_backdrop_fn=None):
        self._update_swirl_texture(self.anim_t)
        RW, RH, T = self.RW, self.RH, self.TEX
        fb = self.fb
        half_h = RH >> 1
        upside_down = (self.flip_ang > 1.5708)

        # Single C-level slice copy for ceiling + floor!
        fb[:] = self._bg_inv if upside_down else self._bg_norm

        dir_x = math.cos(self.ang)
        dir_y = math.sin(self.ang)
        plane_x = -dir_y * 0.66
        plane_y = dir_x * 0.66
        px, py = self.px, self.py
        grid = self.grid
        mw, mh = self.mw, self.mh
        tex_map = (None, self.tex_brick, self.swirl_tex, self.tex_marble, self.tex_wood, self.tex_gl)
        stride = RW * 4
        inv_rw2 = 2.0 / RW
        z_buf = [99.0] * RW

        for col in range(RW):
            cam_x = col * inv_rw2 - 1.0
            if upside_down:
                cam_x = -cam_x
            rdx = dir_x + plane_x * cam_x
            rdy = dir_y + plane_y * cam_x
            mx = int(px)
            my = int(py)
            ddx = abs(1.0 / rdx) if (rdx > 1e-6 or rdx < -1e-6) else 1e9
            ddy = abs(1.0 / rdy) if (rdy > 1e-6 or rdy < -1e-6) else 1e9

            if rdx < 0.0:
                step_x = -1
                sdx = (px - mx) * ddx
            else:
                step_x = 1
                sdx = (mx + 1.0 - px) * ddx
            if rdy < 0.0:
                step_y = -1
                sdy = (py - my) * ddy
            else:
                step_y = 1
                sdy = (my + 1.0 - py) * ddy

            hit_val = 1
            side = 0
            for _ in range(24):
                if sdx < sdy:
                    sdx += ddx
                    mx += step_x
                    side = 0
                else:
                    sdy += ddy
                    my += step_y
                    side = 1
                if not (0 <= mx < mw and 0 <= my < mh):
                    break
                gv = grid[my][mx]
                if gv != 0:
                    hit_val = gv
                    break

            perp = (sdx - ddx) if side == 0 else (sdy - ddy)
            if perp < 0.08:
                perp = 0.08
            z_buf[col] = perp
            line_h = int(RH / perp)
            y0 = half_h - (line_h >> 1)
            y1 = half_h + (line_h >> 1)
            if y0 < 0:
                y0 = 0
            if y1 >= RH:
                y1 = RH - 1

            wall_x = (py + perp * rdy) if side == 0 else (px + perp * rdx)
            tx = int((wall_x - int(wall_x)) * T) & 31
            sh = (0.76 if side == 1 else 1.0) * min(1.0, 1.35 / (1.0 + perp * 0.22))
            if sh < 0.28:
                sh = 0.28

            step_fp = int((T * 65536) / (line_h if line_h > 0 else 1))
            tv_fp = (y0 - (half_h - (line_h >> 1))) * step_fp
            o = y0 * stride + col * 4
            if hit_val != 2:
                lv = int((sh - 0.28) * 15.277)
                if lv < 0:
                    lv = 0
                elif lv > 11:
                    lv = 11
                col_px = self._shaded_cols[hit_val][lv][tx]
                for _ in range(y1 - y0 + 1):
                    fb[o:o + 4] = col_px[(tv_fp >> 16) & 31]
                    tv_fp += step_fp
                    o += stride
            else:
                tex_arr = self.swirl_tex
                for _ in range(y1 - y0 + 1):
                    tr, tg, tb = tex_arr[(((tv_fp >> 16) & 31) << 5) + tx]
                    tv_fp += step_fp
                    fb[o] = int(tr * sh)
                    fb[o + 1] = int(tg * sh)
                    fb[o + 2] = int(tb * sh)
                    o += stride

        if self.tex:
            raw = (ctypes.c_uint8 * len(fb)).from_buffer(fb)
            sdl.SDL_UpdateTexture(self.tex, None, ctypes.byref(raw), stride)
            sdl.SDL_RenderCopy(g.rend, self.tex, None, ctypes.byref(self._dst))

        # Floating Trophy & Polyhedron sprites
        inv_det = 1.0 / (plane_x * dir_y - dir_x * plane_y)
        for sp_cell, kind in ((self.trophy_cell, "trophy"), (self.poly_cell, "poly")):
            if not sp_cell:
                continue
            sx, sy = (sp_cell[0] + 0.5) - px, (sp_cell[1] + 0.5) - py
            tx_c = inv_det * (dir_y * sx - dir_x * sy)
            ty_c = inv_det * (-plane_y * sx + plane_x * sy)
            if ty_c <= 0.25:
                continue
            scx = int((SCREEN_W * 0.5) * (1.0 + (tx_c / ty_c) * (-1.0 if upside_down else 1.0)))
            z_col = int(scx * RW / SCREEN_W)
            if not (0 <= z_col < RW) or ty_c > z_buf[z_col]:
                continue
            rad = max(8, min(95, int(110.0 / ty_c)))
            scy = SCREEN_H // 2 + int(math.sin(self.anim_t * 3.2) * (rad * 0.16))
            if kind == "trophy":
                g.fill_circle(scx, scy, rad, (255, 212, 54), 245)
                g.draw_circle(scx, scy, rad, (255, 250, 180), 255)
                g.fill_circle(scx - rad // 3, scy - rad // 4, max(2, rad // 7), (40, 28, 10))
                g.fill_circle(scx + rad // 3, scy - rad // 4, max(2, rad // 7), (40, 28, 10))
                g.draw_line(scx - rad // 3, scy + rad // 4, scx + rad // 3, scy + rad // 4, (40, 28, 10), 255, thick=2)
            else:
                pts = [(scx + int(math.cos(self.anim_t * 2.1 + k * 1.0472) * rad),
                        scy + int(math.sin(self.anim_t * 2.1 + k * 1.0472) * rad * 0.72)) for k in range(6)]
                for k in range(6):
                    x1, y1 = pts[k]
                    x2, y2 = pts[(k + 1) % 6]
                    g.fill_tri(scx, scy, x1, y1, x2, y2, hsv_to_rgb((k * 0.16 + self.anim_t * 0.2) % 1.0, 0.55, 0.95), 220)
                    g.draw_line(x1, y1, x2, y2, (255, 255, 255), 240, thick=2)

    def destroy(self):
        if self.tex:
            sdl.SDL_DestroyTexture(self.tex)
            self.tex = None
