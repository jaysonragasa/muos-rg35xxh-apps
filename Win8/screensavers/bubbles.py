#!/usr/bin/env python3
"""Windows Vista/7/8 Bubbles Screensaver (Cached Start Backdrop + Pre-Rendered Iridescent Sprites)."""

import ctypes
import math
import random

from metro_gfx import sdl, SDL_Rect, SDL_PIXELFORMAT_ABGR8888, SCREEN_W, SCREEN_H, clamp01
from screensavers.base import BaseScreenSaver, ScreenSaverRegistry, hsv_to_rgb


@ScreenSaverRegistry.register
class BubblesSaver(BaseScreenSaver):
    saver_id = "bubbles"
    display_name = "Bubbles"

    def __init__(self, gfx=None, cfg=None):
        super().__init__(gfx, cfg)
        self.sprites = []
        self.backdrop_tex = None
        self.bubbles = []
        self._dst = SDL_Rect(0, 0, SCREEN_W, SCREEN_H)
        if self.gfx:
            self._build_sprites()
        self.reset()

    def _build_sprites(self):
        sz = 80
        cx = cy = sz * 0.5
        rad = sz * 0.46
        hues = (0.55, 0.82, 0.42, 0.14, 0.66, 0.94)
        for hue in hues:
            buf = bytearray(sz * sz * 4)
            tr, tg, tb = hsv_to_rgb(hue, 0.72, 1.0)
            tr2, tg2, tb2 = hsv_to_rgb((hue + 0.36) % 1.0, 0.80, 1.0)
            for y in range(sz):
                dy = (y + 0.5 - cy) / rad
                for x in range(sz):
                    dx = (x + 0.5 - cx) / rad
                    d2 = dx * dx + dy * dy
                    if d2 > 1.0:
                        continue
                    d = math.sqrt(d2)
                    rim = d * d * math.sqrt(d)
                    mix = clamp01(0.5 + 0.35 * (dx - dy))
                    r = int(tr * mix + tr2 * (1.0 - mix))
                    g = int(tg * mix + tg2 * (1.0 - mix))
                    b = int(tb * mix + tb2 * (1.0 - mix))
                    a = int(clamp01(0.08 + rim * 0.72) * 255)
                    if d > 0.90:
                        edge = clamp01((d - 0.90) * 10.0)
                        r = min(255, int(r + (255 - r) * edge * 0.65))
                        g = min(255, int(g + (255 - g) * edge * 0.65))
                        b = min(255, int(b + (255 - b) * edge * 0.65))
                        a = min(255, int(a + 75 * (1.0 - abs(d - 0.95) * 18.0)))
                    hx, hy = dx + 0.36, dy + 0.36
                    hd2 = hx * hx * 1.4 + hy * hy * 2.1
                    if hd2 < 0.085:
                        sp = clamp01(1.0 - hd2 / 0.085)
                        sp2 = sp * sp
                        r = min(255, int(r + (255 - r) * sp2))
                        g = min(255, int(g + (255 - g) * sp2))
                        b = min(255, int(b + (255 - b) * sp2))
                        a = max(a, int(235 * sp2))
                    bx, by = dx - 0.34, dy - 0.38
                    bd2 = bx * bx + by * by
                    if bd2 < 0.032:
                        sp = clamp01(1.0 - bd2 / 0.032)
                        r = min(255, int(r + (255 - r) * sp * 0.7))
                        g = min(255, int(g + (255 - g) * sp * 0.7))
                        b = min(255, int(b + (255 - b) * sp * 0.7))
                        a = max(a, int(155 * sp))
                    off = (y * sz + x) * 4
                    buf[off], buf[off + 1], buf[off + 2], buf[off + 3] = r, g, b, max(0, min(255, a))
            tex = sdl.SDL_CreateTexture(self.gfx.rend, SDL_PIXELFORMAT_ABGR8888, 0, sz, sz)
            if tex:
                raw = (ctypes.c_uint8 * len(buf)).from_buffer(buf)
                sdl.SDL_UpdateTexture(tex, None, ctypes.byref(raw), sz * 4)
                sdl.SDL_SetTextureBlendMode(tex, 1)
                self.sprites.append(tex)

    def reset(self):
        self.bubbles = []
        n_sp = max(1, len(self.sprites))
        for i in range(18):
            r = random.uniform(22.0, 48.0)
            ang = random.uniform(0, math.tau)
            spd = random.uniform(34.0, 88.0)
            self.bubbles.append([
                random.uniform(r + 8, SCREEN_W - r - 8),
                random.uniform(r + 8, SCREEN_H - r - 8),
                math.cos(ang) * spd,
                math.sin(ang) * spd,
                r,
                i % n_sp,
                random.uniform(0, math.tau),
            ])

    def update(self, dt: float, speed: float):
        s_dt = dt * speed
        bl = self.bubbles
        for b in bl:
            b[6] += s_dt * 2.2
            b[0] += b[2] * s_dt
            b[1] += b[3] * s_dt
            r = b[4]
            if b[0] < r:
                b[0], b[2] = r, abs(b[2])
            elif b[0] > SCREEN_W - r:
                b[0], b[2] = SCREEN_W - r, -abs(b[2])
            if b[1] < r:
                b[1], b[3] = r, abs(b[3])
            elif b[1] > SCREEN_H - r:
                b[1], b[3] = SCREEN_H - r, -abs(b[3])

        n = len(bl)
        for i in range(n):
            bi = bl[i]
            for j in range(i + 1, n):
                bj = bl[j]
                dx = bj[0] - bi[0]
                dy = bj[1] - bi[1]
                min_d = bi[4] + bj[4]
                d2 = dx * dx + dy * dy
                if 0.01 < d2 < min_d * min_d:
                    d = math.sqrt(d2)
                    nx, ny = dx / d, dy / d
                    ov = (min_d - d) * 0.5
                    bi[0] -= nx * ov
                    bi[1] -= ny * ov
                    bj[0] += nx * ov
                    bj[1] += ny * ov
                    imp = (bi[2] - bj[2]) * nx + (bi[3] - bj[3]) * ny
                    if imp > 0.0:
                        bi[2] -= imp * nx
                        bi[3] -= imp * ny
                        bj[2] += imp * nx
                        bj[3] += imp * ny

    def render(self, g, draw_backdrop_fn=None):
        # Capture Start Screen ONCE into a GPU texture -> 1 single blit per frame (~1-2 ms!)
        if self.backdrop_tex is None and draw_backdrop_fn is not None:
            def _bg(mg):
                draw_backdrop_fn(mg)
                mg.fill_rect(0, 0, SCREEN_W, SCREEN_H, (6, 10, 20), 65)
            self.backdrop_tex = g.capture_to_texture(_bg)

        if self.backdrop_tex:
            sdl.SDL_RenderCopy(g.rend, self.backdrop_tex, None, None)
        else:
            g.clear(8, 16, 32)

        if not self.sprites:
            return
        dst = self._dst
        rcopy = sdl.SDL_RenderCopy
        rend = g.rend
        sprites = self.sprites
        n_sp = len(sprites)
        sin = math.sin
        for b in self.bubbles:
            wob = 1.0 + sin(b[6]) * 0.035
            dw = int(b[4] * 2.0 * wob)
            dh = int(b[4] * 2.0 / wob)
            dst.x = int(b[0] - dw * 0.5)
            dst.y = int(b[1] - dh * 0.5)
            dst.w, dst.h = dw, dh
            rcopy(rend, sprites[b[5] % n_sp], None, ctypes.byref(dst))

    def destroy(self):
        if self.backdrop_tex:
            sdl.SDL_DestroyTexture(self.backdrop_tex)
            self.backdrop_tex = None
        for tex in self.sprites:
            if tex:
                sdl.SDL_DestroyTexture(tex)
        self.sprites.clear()
