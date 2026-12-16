#!/usr/bin/env python3
"""The Matrix Reloaded Digital Rain Screensaver (Parallax Layers, Katakana-Inspired GPU Glyph Atlas & Phosphor Glow)."""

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

# 32 iconic Matrix / mirrored half-width Katakana-inspired 5x7 crisp glyph bitmaps
MATRIX_GLYPHS = [
    ["11111", "00010", "00100", "01000", "01000", "00100", "00010"],  # ア-like
    ["00100", "01100", "10100", "00100", "00100", "00100", "00100"],  # イ-like
    ["00100", "11111", "10001", "00001", "00010", "00100", "01000"],  # ウ-like
    ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],  # エ-like
    ["00100", "11111", "00110", "01100", "10100", "00100", "01100"],  # オ-like
    ["01000", "11111", "01001", "01001", "01001", "10001", "00010"],  # カ-like
    ["00100", "11110", "00100", "11111", "00100", "00100", "00010"],  # キ-like
    ["01000", "01111", "10001", "00001", "00010", "00100", "01000"],  # ク-like
    ["01000", "01111", "10100", "00100", "00100", "01000", "10000"],  # ケ-like
    ["11111", "00001", "00001", "00001", "00001", "00001", "11111"],  # コ-like
    ["01010", "11111", "01010", "01010", "00010", "00100", "01000"],  # サ-like
    ["10000", "01001", "10001", "00010", "00100", "01000", "10000"],  # シ-like
    ["11111", "00010", "00100", "01000", "01100", "10010", "00001"],  # ス-like
    ["01000", "11111", "01001", "01010", "01000", "01000", "01111"],  # セ-like
    ["10001", "01001", "00001", "00010", "00100", "01000", "10000"],  # ソ-like
    ["01000", "01111", "10001", "00101", "00010", "00100", "01000"],  # タ-like
    ["00011", "01100", "11111", "00100", "00100", "01000", "10000"],  # チ-like
    ["10101", "10101", "00001", "00010", "00100", "01000", "10000"],  # ツ-like
    ["01110", "00000", "11111", "00100", "00100", "01000", "10000"],  # テ-like
    ["01000", "01000", "01100", "01010", "01001", "01000", "01000"],  # ト-like
    ["00100", "11111", "00100", "00100", "00100", "01000", "10000"],  # ナ-like
    ["01110", "00000", "00000", "00000", "00000", "11111", "00000"],  # ニ-like
    ["11111", "00001", "00110", "00110", "01001", "10000", "00000"],  # ヌ-like
    ["00100", "11110", "00010", "00100", "01110", "10101", "00100"],  # ネ-like
    ["00001", "00001", "00010", "00100", "01000", "10000", "00000"],  # ノ-like
    ["01010", "01010", "01010", "01001", "10001", "10001", "00001"],  # ハ-like
    ["01000", "01011", "01100", "01000", "01000", "01000", "01111"],  # ヒ-like
    ["11111", "00001", "00001", "00010", "00100", "01000", "10000"],  # フ-like
    ["01110", "10011", "10101", "10101", "11001", "10001", "01110"],  # 0
    ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],  # 1
    ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],  # 7
    ["01110", "10001", "00110", "01000", "10001", "01110", "00000"],  # Matrix sigil
]

THEMES = {
    "reloaded": {
        "bg":    (0, 6, 2),
        "head":  (232, 255, 240),
        "glow":  (32, 255, 110),
        "near":  (46, 255, 118),
        "mid":   (8, 210, 74),
        "tail":  (0, 74, 24),
        "far":   (4, 128, 46),
        "pulse": (170, 255, 200),
    },
    "zion": {
        "bg":    (0, 5, 10),
        "head":  (230, 252, 255),
        "glow":  (28, 226, 255),
        "near":  (44, 238, 255),
        "mid":   (10, 178, 232),
        "tail":  (0, 64, 96),
        "far":   (6, 108, 152),
        "pulse": (175, 245, 255),
    },
    "agent": {
        "bg":    (8, 6, 0),
        "head":  (255, 252, 224),
        "glow":  (255, 198, 42),
        "near":  (255, 216, 64),
        "mid":   (224, 158, 24),
        "tail":  (92, 56, 4),
        "far":   (138, 96, 16),
        "pulse": (255, 240, 160),
    },
}

CELL_W = 14
CELL_H = 18


def _build_glyph_atlas(rend):
    """Build a crisp white + soft phosphor-halo glyph sprite strip (32 glyphs) on GPU."""
    n = len(MATRIX_GLYPHS)
    aw = n * CELL_W
    ah = CELL_H
    buf = bytearray(aw * ah * 4)

    for gi, bm in enumerate(MATRIX_GLYPHS):
        ox = gi * CELL_W
        # Rasterize 5x7 bitmap scaled 2x with 1px phosphor halo
        grid = [[0.0] * CELL_W for _ in range(CELL_H)]
        for r in range(7):
            row_s = bm[r]
            for c in range(5):
                if row_s[c] == "1":
                    px = 2 + c * 2
                    py = 2 + r * 2
                    for dy in range(2):
                        for dx in range(2):
                            grid[py + dy][px + dx] = 1.0
                    # Soft 1px phosphor bloom around lit pixels
                    for dy in range(-1, 3):
                        for dx in range(-1, 3):
                            nx, ny = px + dx, py + dy
                            if 0 <= nx < CELL_W and 0 <= ny < CELL_H and grid[ny][nx] < 0.38:
                                grid[ny][nx] = 0.34
        for y in range(CELL_H):
            for x in range(CELL_W):
                v = grid[y][x]
                if v > 0.0:
                    off = (y * aw + ox + x) * 4
                    buf[off] = 255
                    buf[off + 1] = 255
                    buf[off + 2] = 255
                    buf[off + 3] = int(v * 255)

    tex = sdl.SDL_CreateTexture(rend, SDL_PIXELFORMAT_ABGR8888, 0, aw, ah)
    if tex:
        raw = (ctypes.c_uint8 * len(buf)).from_buffer(buf)
        sdl.SDL_UpdateTexture(tex, None, ctypes.byref(raw), aw * 4)
        sdl.SDL_SetTextureBlendMode(tex, 1)
    return tex


def _build_glow_tex(rend, sz: int = 36):
    """Pre-render a soft additive radial bloom sprite for white-hot leading glyphs."""
    buf = bytearray(sz * sz * 4)
    c = sz * 0.5
    for y in range(sz):
        dy = (y + 0.5 - c) / c
        for x in range(sz):
            dx = (x + 0.5 - c) / c
            d = math.sqrt(dx * dx + dy * dy)
            if d >= 1.0:
                continue
            a = ((1.0 - d) ** 2.2) * 210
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


@ScreenSaverRegistry.register
class MatrixReloadedSaver(BaseScreenSaver):
    """The Matrix Reloaded 3-layer parallax cascading digital rain screensaver."""

    saver_id = "matrix"
    display_name = "Matrix Reloaded"

    def __init__(self, gfx=None, cfg=None):
        super().__init__(gfx, cfg)
        theme_id = (cfg or {}).get("matrix_theme", "reloaded")
        self.theme = THEMES.get(theme_id, THEMES["reloaded"])
        self.atlas = None
        self.glow_tex = None
        self._src = SDL_Rect(0, 0, CELL_W, CELL_H)
        self._dst = SDL_Rect(0, 0, CELL_W, CELL_H)
        if self.gfx and self.gfx.rend:
            self.atlas = _build_glyph_atlas(self.gfx.rend)
            self.glow_tex = _build_glow_tex(self.gfx.rend, sz=36)
        self.t = 0.0
        self.n_glyphs = len(MATRIX_GLYPHS)
        self.streams = []
        self._init_streams()

    def destroy(self):
        if self.atlas:
            sdl.SDL_DestroyTexture(self.atlas)
            self.atlas = None
        if self.glow_tex:
            sdl.SDL_DestroyTexture(self.glow_tex)
            self.glow_tex = None

    def _make_stream(self, x: int, layer: int, prewarm: bool = False):
        # layer 0 = far dim small, 1 = mid standard, 2 = near bright large
        if layer == 0:
            cw, ch = 9, 12
            spd = random.uniform(4.5, 9.0)
            length = random.randint(10, 22)
        elif layer == 1:
            cw, ch = 13, 16
            spd = random.uniform(8.5, 16.5)
            length = random.randint(12, 24)
        else:
            cw, ch = 17, 21
            spd = random.uniform(13.0, 22.0)
            length = random.randint(9, 18)

        rows = (SCREEN_H // ch) + 4
        head = random.uniform(-rows * 0.4, rows + length) if prewarm else random.uniform(-length * 0.8, -1.0)
        glyphs = [random.randrange(self.n_glyphs) for _ in range(rows + 8)]
        return {
            "x": x,
            "layer": layer,
            "cw": cw,
            "ch": ch,
            "rows": rows,
            "head": head,
            "spd": spd,
            "len": length,
            "glyphs": glyphs,
            "mut_timer": random.uniform(0.03, 0.14),
            "pulse_pos": -10.0,
            "pulse_cd": random.uniform(1.8, 6.5),
        }

    def _init_streams(self):
        self.streams = []
        # Layer 0: far background columns
        for x in range(4, SCREEN_W, 14):
            if random.random() < 0.72:
                self.streams.append(self._make_stream(x, 0, prewarm=True))
        # Layer 1: main Matrix Reloaded mid columns
        for x in range(2, SCREEN_W, 15):
            self.streams.append(self._make_stream(x, 1, prewarm=True))
        # Layer 2: sparse foreground close-up hero streams
        for x in range(10, SCREEN_W, 38):
            if random.random() < 0.65:
                self.streams.append(self._make_stream(x, 2, prewarm=True))

    def update(self, dt: float, speed: float):
        s_dt = min(dt, 0.05) * speed
        self.t += s_dt
        ng = self.n_glyphs

        for st in self.streams:
            st["head"] += st["spd"] * s_dt
            if st["head"] - st["len"] > st["rows"] + 2:
                # Respawn stream cleanly above the top edge
                st["head"] = random.uniform(-st["len"] * 0.7, -1.0)
                st["len"] = random.randint(10, 23) if st["layer"] < 2 else random.randint(9, 17)
                st["spd"] = (
                    random.uniform(4.5, 9.0) if st["layer"] == 0 else
                    (random.uniform(8.5, 16.5) if st["layer"] == 1 else random.uniform(13.0, 22.0))
                )

            # Live in-place Matrix character flicker/mutation
            st["mut_timer"] -= s_dt
            if st["mut_timer"] <= 0.0:
                st["mut_timer"] = random.uniform(0.035, 0.12)
                gl = st["glyphs"]
                hi = int(st["head"])
                if 0 <= hi < len(gl):
                    gl[hi] = random.randrange(ng)
                # Mutate 1-2 random trail glyphs
                idx = random.randrange(len(gl))
                gl[idx] = random.randrange(ng)

            # Matrix Reloaded vertical energy pulse sweeping down trail
            if st["layer"] >= 1:
                if st["pulse_pos"] > -5.0:
                    st["pulse_pos"] += st["spd"] * 2.1 * s_dt
                    if st["pulse_pos"] > st["len"] + 2:
                        st["pulse_pos"] = -10.0
                        st["pulse_cd"] = random.uniform(2.5, 7.5)
                else:
                    st["pulse_cd"] -= s_dt
                    if st["pulse_cd"] <= 0.0:
                        st["pulse_pos"] = 0.0

    def render(self, g, draw_backdrop_fn=None):
        th = self.theme
        bg = th["bg"]
        g.clear(bg[0], bg[1], bg[2])
        if not self.atlas:
            return

        rend = g.rend
        atlas = self.atlas
        glow = self.glow_tex
        src = self._src
        dst = self._dst
        rc = sdl.SDL_RenderCopy
        set_col = sdl.SDL_SetTextureColorMod
        set_alp = sdl.SDL_SetTextureAlphaMod

        head_c = th["head"]
        glow_c = th["glow"]
        near_c = th["near"]
        mid_c = th["mid"]
        tail_c = th["tail"]
        far_c = th["far"]
        pulse_c = th["pulse"]

        # Subtle Reloaded background code shimmer wave
        wave_y = (self.t * 54.0) % (SCREEN_H + 120) - 60

        for st in self.streams:
            layer = st["layer"]
            x = st["x"]
            cw, ch = st["cw"], st["ch"]
            head_f = st["head"]
            head_i = int(head_f)
            slen = st["len"]
            gl = st["glyphs"]
            n_gl = len(gl)
            p_pos = st["pulse_pos"]

            # Draw glow bloom under the white-hot leading glyph (mid & near layers)
            if glow and layer >= 1 and 0 <= head_i < st["rows"]:
                hy = head_i * ch
                gsz = int(ch * 2.35)
                set_col(glow, glow_c[0], glow_c[1], glow_c[2])
                set_alp(glow, 130 if layer == 1 else 185)
                dst.x = x + cw // 2 - gsz // 2
                dst.y = hy + ch // 2 - gsz // 2
                dst.w = gsz
                dst.h = gsz
                rc(rend, glow, None, ctypes.byref(dst))

            r_start = max(0, head_i - slen)
            r_end = min(st["rows"] - 1, head_i)
            for row in range(r_start, r_end + 1):
                age = head_i - row  # 0 = leading head, slen = tail end
                py = row * ch
                if py + ch < 0 or py > SCREEN_H:
                    continue

                gi = gl[row % n_gl]
                src.x = gi * CELL_W
                src.y = 0
                src.w = CELL_W
                src.h = CELL_H
                dst.x, dst.y, dst.w, dst.h = x, py, cw, ch

                frac = 1.0 - (age / float(slen + 1))
                if layer == 0:
                    # Far parallax layer: crisp muted emerald
                    alp = int(35 + 115 * frac * frac)
                    set_col(atlas, far_c[0], far_c[1], far_c[2])
                    set_alp(atlas, alp)
                elif age == 0:
                    # Blinding white-hot phosphor leading character
                    set_col(atlas, head_c[0], head_c[1], head_c[2])
                    set_alp(atlas, 255)
                elif age == 1:
                    set_col(atlas, near_c[0], near_c[1], near_c[2])
                    set_alp(atlas, 245)
                else:
                    # Check if Matrix Reloaded vertical pulse or global scan wave hits this glyph
                    p_hit = (p_pos >= 0.0 and abs(age - p_pos) < 1.6)
                    w_boost = max(0.0, 1.0 - abs(py - wave_y) / 48.0) * 0.25
                    f2 = clamp01(frac * frac + w_boost)
                    if p_hit:
                        set_col(atlas, pulse_c[0], pulse_c[1], pulse_c[2])
                        set_alp(atlas, min(255, int(170 + 85 * frac)))
                    else:
                        r_c = int(tail_c[0] + (mid_c[0] - tail_c[0]) * f2)
                        g_c = int(tail_c[1] + (mid_c[1] - tail_c[1]) * f2)
                        b_c = int(tail_c[2] + (mid_c[2] - tail_c[2]) * f2)
                        if layer == 2:
                            r_c = min(255, int(r_c * 1.15))
                            g_c = min(255, int(g_c * 1.15))
                            b_c = min(255, int(b_c * 1.15))
                        set_col(atlas, r_c, g_c, b_c)
                        set_alp(atlas, int((48 + 205 * f2) * (0.92 if layer == 1 else 1.0)))

                rc(rend, atlas, ctypes.byref(src), ctypes.byref(dst))

        # Restore default texture modulation cleanly
        set_col(atlas, 255, 255, 255)
        set_alp(atlas, 255)
