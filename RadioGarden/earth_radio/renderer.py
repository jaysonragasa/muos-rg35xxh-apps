#!/usr/bin/env python3
"""OpenGL ES2 3D Earth Globe, Vector Coastlines, City Beacons & HUD Renderer."""

import ctypes
import math
import os
import struct
import time

from earth_radio.constants import *  # noqa: F401,F403
from earth_radio.gl_bindings import (
    sdl, ttf, img, gles, SDL_Color,
    compile_program, upload_sdl_surface_to_gl, get_battery_percent,
    EARTH_VS, EARTH_FS, LINES_VS, LINES_FS, DOTS_VS, DOTS_FS, UI_VS, UI_FS,
    GL_COLOR_BUFFER_BIT, GL_LINES, GL_TRIANGLE_STRIP, GL_POINTS,
    GL_ARRAY_BUFFER, GL_STATIC_DRAW, GL_DYNAMIC_DRAW, GL_FLOAT,
    GL_TEXTURE_2D, GL_TEXTURE0, GL_CLAMP_TO_EDGE, GL_REPEAT,
    GL_BLEND, GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA, GL_ONE,
)
from earth_radio.geo import local_time_at_lon, fmt_coords


class GlobeRendererMixin:
    """Single-responsibility OpenGL ES2 Globe + Coastlines + Beacons + HUD renderer."""

    def _find_font(self, bold: bool = False, mono: bool = False) -> bytes:
        cands = [
            "/usr/share/fonts/liberation/LiberationMono-Bold.ttf" if mono else (
                "/usr/share/fonts/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/liberation/LiberationSans-Regular.ttf"
            ),
            "/opt/muos/share/emulator/mreader/resources/fonts/DejaVuSans.ttf",
        ]
        for p in cands:
            if os.path.exists(p):
                return p.encode("utf-8")
        return b"/usr/share/fonts/liberation/LiberationSans-Regular.ttf"

    def _init_gl(self):
        sdl.SDL_Init(0x00000220)  # VIDEO | JOYSTICK
        ttf.TTF_Init()
        img.IMG_Init(1 | 2 | 8)

        sdl.SDL_GL_SetAttribute(21, 0x0004)  # SDL_GL_CONTEXT_PROFILE_ES
        sdl.SDL_GL_SetAttribute(17, 2)       # MAJOR_VERSION = 2
        sdl.SDL_GL_SetAttribute(18, 0)       # MINOR_VERSION = 0
        self.win = sdl.SDL_CreateWindow(
            b"Earth Radio", 0, 0, SCREEN_W, SCREEN_H, 0x00000003  # FULLSCREEN | OPENGL
        )
        self.gl_ctx = sdl.SDL_GL_CreateContext(self.win)
        sdl.SDL_GL_SetSwapInterval(1)
        sdl.SDL_ShowCursor(0)
        self.joy = sdl.SDL_JoystickOpen(0) if sdl.SDL_NumJoysticks() > 0 else None

        gles.glViewport(0, 0, SCREEN_W, SCREEN_H)
        gles.glEnable(GL_BLEND)
        gles.glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)

        # Fonts
        f_reg = self._find_font(bold=False)
        f_bold = self._find_font(bold=True)
        f_mono = self._find_font(bold=True, mono=True)
        self.font_brand = ttf.TTF_OpenFont(f_bold, 16)
        self.font_h1    = ttf.TTF_OpenFont(f_bold, 18)
        self.font_title = ttf.TTF_OpenFont(f_bold, 14)
        self.font_body  = ttf.TTF_OpenFont(f_reg, 12)
        self.font_bold  = ttf.TTF_OpenFont(f_bold, 12)
        self.font_small = ttf.TTF_OpenFont(f_reg, 11)
        self.font_sbold = ttf.TTF_OpenFont(f_bold, 11)
        self.font_mono  = ttf.TTF_OpenFont(f_mono, 11)
        # Optional CJK fallback font for Japanese / Korean / Chinese station names
        cjk_path = "/usr/share/fonts/truetype/noto/NotoSansJP-VF.ttf"
        self.font_cjk = ttf.TTF_OpenFont(cjk_path.encode("utf-8"), 13) if os.path.exists(cjk_path) else None

        # Compile Shaders
        self.earth_prog = compile_program(EARTH_VS, EARTH_FS)
        self.lines_prog = compile_program(LINES_VS, LINES_FS)
        self.dots_prog = compile_program(DOTS_VS, DOTS_FS)
        self.ui_prog = compile_program(UI_VS, UI_FS)

        # Cache uniform & attribute locations
        self.eu_tex = gles.glGetUniformLocation(self.earth_prog, b"uEarthTex")
        self.eu_cam_pos = gles.glGetUniformLocation(self.earth_prog, b"uCamPos")
        self.eu_cam_r = gles.glGetUniformLocation(self.earth_prog, b"uCamR")
        self.eu_cam_u = gles.glGetUniformLocation(self.earth_prog, b"uCamU")
        self.eu_cam_f = gles.glGetUniformLocation(self.earth_prog, b"uCamF")
        self.eu_aspect = gles.glGetUniformLocation(self.earth_prog, b"uAspect")
        self.eu_tanfov = gles.glGetUniformLocation(self.earth_prog, b"uTanFov")
        self.eu_cam_dist = gles.glGetUniformLocation(self.earth_prog, b"uCamDist")
        self.eu_time = gles.glGetUniformLocation(self.earth_prog, b"uTime")
        self.eu_style = gles.glGetUniformLocation(self.earth_prog, b"uStyle")
        self.ea_pos = gles.glGetAttribLocation(self.earth_prog, b"aPos")

        self.lu_cam_pos = gles.glGetUniformLocation(self.lines_prog, b"uCamPos")
        self.lu_cam_r = gles.glGetUniformLocation(self.lines_prog, b"uCamR")
        self.lu_cam_u = gles.glGetUniformLocation(self.lines_prog, b"uCamU")
        self.lu_cam_f = gles.glGetUniformLocation(self.lines_prog, b"uCamF")
        self.lu_aspect = gles.glGetUniformLocation(self.lines_prog, b"uAspect")
        self.lu_tanfov = gles.glGetUniformLocation(self.lines_prog, b"uTanFov")
        self.lu_cam_dist = gles.glGetUniformLocation(self.lines_prog, b"uCamDist")
        self.la_vert = gles.glGetAttribLocation(self.lines_prog, b"aVert")

        self.du_cam_pos = gles.glGetUniformLocation(self.dots_prog, b"uCamPos")
        self.du_cam_r = gles.glGetUniformLocation(self.dots_prog, b"uCamR")
        self.du_cam_u = gles.glGetUniformLocation(self.dots_prog, b"uCamU")
        self.du_cam_f = gles.glGetUniformLocation(self.dots_prog, b"uCamF")
        self.du_aspect = gles.glGetUniformLocation(self.dots_prog, b"uAspect")
        self.du_tanfov = gles.glGetUniformLocation(self.dots_prog, b"uTanFov")
        self.du_cam_dist = gles.glGetUniformLocation(self.dots_prog, b"uCamDist")
        self.du_pscale = gles.glGetUniformLocation(self.dots_prog, b"uPointScale")
        self.da_city = gles.glGetAttribLocation(self.dots_prog, b"aCity")

        self.uu_tex = gles.glGetUniformLocation(self.ui_prog, b"uTex")
        self.uu_color = gles.glGetUniformLocation(self.ui_prog, b"uColor")
        self.uu_mode = gles.glGetUniformLocation(self.ui_prog, b"uMode")
        self.uu_ring = gles.glGetUniformLocation(self.ui_prog, b"uRingInner")
        self.ua_pos = gles.glGetAttribLocation(self.ui_prog, b"aPos")
        self.ua_uv = gles.glGetAttribLocation(self.ui_prog, b"aUv")

        # Fullscreen quad VBO for Earth shader
        quad_data = (ctypes.c_float * 8)(-1.0, -1.0, 1.0, -1.0, -1.0, 1.0, 1.0, 1.0)
        self.quad_vbo = ctypes.c_uint(0)
        gles.glGenBuffers(1, ctypes.byref(self.quad_vbo))
        gles.glBindBuffer(GL_ARRAY_BUFFER, self.quad_vbo.value)
        gles.glBufferData(GL_ARRAY_BUFFER, ctypes.sizeof(quad_data), quad_data, GL_STATIC_DRAW)

        # Dynamic UI quad VBO (4 vertices * (x, y, u, v))
        self.ui_vbo = ctypes.c_uint(0)
        gles.glGenBuffers(1, ctypes.byref(self.ui_vbo))
        self._ui_verts = (ctypes.c_float * 16)(
            0.0, 0.0, 0.0, 1.0,  0.0, 0.0, 1.0, 1.0,
            0.0, 0.0, 0.0, 0.0,  0.0, 0.0, 1.0, 0.0,
        )
        gles.glBindBuffer(GL_ARRAY_BUFFER, self.ui_vbo.value)
        gles.glBufferData(GL_ARRAY_BUFFER, 64, self._ui_verts, GL_DYNAMIC_DRAW)
        self._measure_cache = {}

        # Static VBO with ALL 12,845 Radio Garden city beacons (drawn in 1 GPU call!)
        self.dots_count = len(self.places)
        self.dots_vbo = ctypes.c_uint(0)
        gles.glGenBuffers(1, ctypes.byref(self.dots_vbo))
        if self.dots_count > 0:
            # Order smaller cities first so larger cities draw on top
            ordered = list(reversed(self.places))
            arr = (ctypes.c_float * (self.dots_count * 4))()
            idx = 0
            for p in ordered:
                arr[idx]     = p["x"]
                arr[idx + 1] = p["y"]
                arr[idx + 2] = p["z"]
                arr[idx + 3] = min(1.0, math.log1p(p["size"]) / math.log1p(120.0))
                idx += 4
            gles.glBindBuffer(GL_ARRAY_BUFFER, self.dots_vbo.value)
            gles.glBufferData(GL_ARRAY_BUFFER, ctypes.sizeof(arr), arr, GL_STATIC_DRAW)

        # Static VBO with 78,453 Natural Earth 50m vector coastline & border segments
        self.lines_count = 0
        self.lines_vbo = ctypes.c_uint(0)
        gles.glGenBuffers(1, ctypes.byref(self.lines_vbo))
        if os.path.exists(COASTLINES_PATH):
            try:
                with open(COASTLINES_PATH, "rb") as f:
                    hdr = f.read(4)
                    if len(hdr) == 4:
                        nverts = struct.unpack("<I", hdr)[0]
                        raw_v = f.read(nverts * 16)
                        if len(raw_v) == nverts * 16:
                            self.lines_count = nverts
                            gles.glBindBuffer(GL_ARRAY_BUFFER, self.lines_vbo.value)
                            gles.glBufferData(GL_ARRAY_BUFFER, len(raw_v), raw_v, GL_STATIC_DRAW)
            except Exception:
                self.lines_count = 0

        # Upload NASA Blue Marble Earth Texture
        self.earth_tex = 0
        if os.path.exists(EARTH_TEX_PATH):
            surf = img.IMG_Load(EARTH_TEX_PATH.encode("utf-8"))
            if surf:
                self.earth_tex, _, _ = upload_sdl_surface_to_gl(
                    surf, wrap_s=GL_REPEAT, wrap_t=GL_CLAMP_TO_EDGE
                )
                sdl.SDL_FreeSurface(surf)

    # -----------------------------------------------------------------------
    # 2D OpenGL ES HUD Drawing Helpers
    # -----------------------------------------------------------------------
    def _draw_ui_quad(self, x, y, w, h, rgba, mode=0, tex=0, ring_inner=0.82):
        x0 = (x / SCREEN_W) * 2.0 - 1.0
        x1 = ((x + w) / SCREEN_W) * 2.0 - 1.0
        y0 = 1.0 - (y / SCREEN_H) * 2.0
        y1 = 1.0 - ((y + h) / SCREEN_H) * 2.0
        v = self._ui_verts
        v[0] = x0; v[1] = y1; v[4] = x1; v[5] = y1
        v[8] = x0; v[9] = y0; v[12] = x1; v[13] = y0
        gles.glUseProgram(self.ui_prog)
        gles.glUniform1i(self.uu_mode, mode)
        gles.glUniform1f(self.uu_ring, ring_inner)
        gles.glUniform4f(
            self.uu_color,
            rgba[0] / 255.0, rgba[1] / 255.0, rgba[2] / 255.0,
            (rgba[3] if len(rgba) > 3 else 255) / 255.0,
        )
        if mode == 1 and tex:
            gles.glActiveTexture(GL_TEXTURE0)
            gles.glBindTexture(GL_TEXTURE_2D, tex)
            gles.glUniform1i(self.uu_tex, 0)
        gles.glBindBuffer(GL_ARRAY_BUFFER, self.ui_vbo.value)
        gles.glBufferSubData(GL_ARRAY_BUFFER, 0, 64, v)
        gles.glEnableVertexAttribArray(self.ua_pos)
        gles.glEnableVertexAttribArray(self.ua_uv)
        gles.glVertexAttribPointer(self.ua_pos, 2, GL_FLOAT, 0, 16, ctypes.c_void_p(0))
        gles.glVertexAttribPointer(self.ua_uv, 2, GL_FLOAT, 0, 16, ctypes.c_void_p(8))
        gles.glDrawArrays(GL_TRIANGLE_STRIP, 0, 4)
        gles.glDisableVertexAttribArray(self.ua_pos)
        gles.glDisableVertexAttribArray(self.ua_uv)

    def fill_rect(self, x, y, w, h, rgb, a=255):
        if w <= 0 or h <= 0:
            return
        self._draw_ui_quad(x, y, w, h, (rgb[0], rgb[1], rgb[2], a), mode=0)

    def draw_border(self, x, y, w, h, rgb, a=255, t=1):
        self.fill_rect(x, y, w, t, rgb, a)
        self.fill_rect(x, y + h - t, w, t, rgb, a)
        self.fill_rect(x, y, t, h, rgb, a)
        self.fill_rect(x + w - t, y, t, h, rgb, a)

    def draw_ring(self, cx, cy, rad, rgb, a=255, inner=0.84):
        self._draw_ui_quad(
            cx - rad, cy - rad, rad * 2, rad * 2,
            (rgb[0], rgb[1], rgb[2], a), mode=2, ring_inner=inner,
        )

    def draw_disc(self, cx, cy, rad, rgb, a=255):
        self._draw_ui_quad(
            cx - rad, cy - rad, rad * 2, rad * 2,
            (rgb[0], rgb[1], rgb[2], a), mode=3,
        )

    def measure_text(self, text: str, font) -> tuple[int, int]:
        if not text:
            return 0, 0
        key = (font, text)
        mc = self._measure_cache
        hit = mc.get(key)
        if hit is not None:
            return hit
        w = ctypes.c_int(0)
        h = ctypes.c_int(0)
        ttf.TTF_SizeUTF8(font, text.encode("utf-8", "ignore"), ctypes.byref(w), ctypes.byref(h))
        res = (w.value, h.value)
        if len(mc) >= 1024:
            mc.clear()
        mc[key] = res
        return res

    def truncate_text(self, text: str, font, max_w: int) -> str:
        if not text or max_w <= 0:
            return text
        w, _ = self.measure_text(text, font)
        if w <= max_w:
            return text
        lo, hi = 0, len(text)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            mw, _ = self.measure_text(text[:mid] + "...", font)
            if mw <= max_w:
                lo = mid
            else:
                hi = mid - 1
        return text[:max(1, lo)].rstrip() + "..."

    def _get_text_tex(self, text: str, font, rgb):
        key = (text, font, rgb)
        if key in self.text_cache:
            self.text_cache.move_to_end(key)
            return self.text_cache[key]
        surf = ttf.TTF_RenderUTF8_Blended(
            font, text.encode("utf-8", "ignore"), SDL_Color(rgb[0], rgb[1], rgb[2], 255)
        )
        if not surf:
            return None
        tex, w, h = upload_sdl_surface_to_gl(surf)
        sdl.SDL_FreeSurface(surf)
        if not tex:
            return None
        val = (tex, w, h)
        self.text_cache[key] = val
        while len(self.text_cache) > self.max_text_cache:
            _, (old_tex, _, _) = self.text_cache.popitem(last=False)
            t_arr = (ctypes.c_uint * 1)(old_tex)
            gles.glDeleteTextures(1, t_arr)
        return val

    def draw_text(self, text: str, x: int, y: int, font, rgb, align: str = "left", max_w: int = 0) -> int:
        if not text:
            return 0
        if self.font_cjk and any(ord(ch) > 0x2E80 for ch in text):
            font = self.font_cjk
        if max_w > 0:
            text = self.truncate_text(text, font, max_w)
        res = self._get_text_tex(text, font, rgb)
        if not res:
            return 0
        tex, w, h = res
        dx, dy = int(x), int(y)
        if align == "center":
            dx -= w // 2
        elif align == "right":
            dx -= w
        elif align == "center_both":
            dx -= w // 2
            dy -= h // 2
        elif align == "vcenter":
            dy -= h // 2
        self._draw_ui_quad(dx, dy, w, h, (255, 255, 255, 255), mode=1, tex=tex)
        return w

    # -----------------------------------------------------------------------
    # Fly-To Animation, Tuning, Favorites & Teleport
    # -----------------------------------------------------------------------
    def show_toast(self, msg: str, dur: float = 2.0):
        self.toast_msg = msg
        self.toast_until = time.time() + dur


    # 3D Earth + City Beacons + Radio Garden HUD Rendering
    # -----------------------------------------------------------------------
    def _camera_basis(self):
        lat = math.radians(self.cam_lat)
        lon = math.radians(self.cam_lon)
        cl, sl = math.cos(lat), math.sin(lat)
        cn, sn = math.cos(lon), math.sin(lon)
        cdir = (cl * sn, sl, cl * cn)
        cam_pos = (cdir[0] * self.cam_dist, cdir[1] * self.cam_dist, cdir[2] * self.cam_dist)
        cam_f = (-cdir[0], -cdir[1], -cdir[2])
        cam_r = (cn, 0.0, -sn)
        cam_u = (-sl * sn, cl, -sl * cn)
        return cam_pos, cam_r, cam_u, cam_f

    def render_globe(self):
        cam_pos, cam_r, cam_u, cam_f = self._camera_basis()
        aspect = SCREEN_W / float(SCREEN_H)
        tan_fov = 0.48

        # 1. Ray-Cast 3D Satellite Earth Sphere + Starfield + Atmospheric Halo
        gles.glDisable(GL_BLEND)
        gles.glUseProgram(self.earth_prog)
        gles.glActiveTexture(GL_TEXTURE0)
        gles.glBindTexture(GL_TEXTURE_2D, self.earth_tex)
        gles.glUniform1i(self.eu_tex, 0)
        gles.glUniform3f(self.eu_cam_pos, *cam_pos)
        gles.glUniform3f(self.eu_cam_r, *cam_r)
        gles.glUniform3f(self.eu_cam_u, *cam_u)
        gles.glUniform3f(self.eu_cam_f, *cam_f)
        gles.glUniform1f(self.eu_aspect, aspect)
        gles.glUniform1f(self.eu_tanfov, tan_fov)
        gles.glUniform1f(self.eu_cam_dist, self.cam_dist)
        gles.glUniform1f(self.eu_time, time.time() - self.t_start)
        gles.glUniform1i(self.eu_style, self.style_idx)

        gles.glBindBuffer(GL_ARRAY_BUFFER, self.quad_vbo.value)
        gles.glEnableVertexAttribArray(self.ea_pos)
        gles.glVertexAttribPointer(self.ea_pos, 2, GL_FLOAT, 0, 0, ctypes.c_void_p(0))
        gles.glDrawArrays(GL_TRIANGLE_STRIP, 0, 4)
        gles.glDisableVertexAttribArray(self.ea_pos)

        # 1b. Crisp 3D Vector Continent Coastlines & Borders (Vector Outline default style!)
        gles.glEnable(GL_BLEND)
        gles.glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        if self.style_idx == 0 and self.lines_count > 0:
            gles.glLineWidth(1.25)
            gles.glUseProgram(self.lines_prog)
            gles.glUniform3f(self.lu_cam_pos, *cam_pos)
            gles.glUniform3f(self.lu_cam_r, *cam_r)
            gles.glUniform3f(self.lu_cam_u, *cam_u)
            gles.glUniform3f(self.lu_cam_f, *cam_f)
            gles.glUniform1f(self.lu_aspect, aspect)
            gles.glUniform1f(self.lu_tanfov, tan_fov)
            gles.glUniform1f(self.lu_cam_dist, self.cam_dist)
            gles.glBindBuffer(GL_ARRAY_BUFFER, self.lines_vbo.value)
            gles.glEnableVertexAttribArray(self.la_vert)
            gles.glVertexAttribPointer(self.la_vert, 4, GL_FLOAT, 0, 0, ctypes.c_void_p(0))
            gles.glDrawArrays(GL_LINES, 0, self.lines_count)
            gles.glDisableVertexAttribArray(self.la_vert)

        # 2. All 12,845 Glowing Emerald-Green Radio City Beacons (1 GPU draw call!)
        if self.dots_count > 0:
            gles.glUseProgram(self.dots_prog)
            gles.glUniform3f(self.du_cam_pos, *cam_pos)
            gles.glUniform3f(self.du_cam_r, *cam_r)
            gles.glUniform3f(self.du_cam_u, *cam_u)
            gles.glUniform3f(self.du_cam_f, *cam_f)
            gles.glUniform1f(self.du_aspect, aspect)
            gles.glUniform1f(self.du_tanfov, tan_fov)
            gles.glUniform1f(self.du_cam_dist, self.cam_dist)
            # Keep city beacons crisp and bright at deep zoom
            alt = max(0.006, self.cam_dist - 1.0)
            pscale = 1.90 if alt < 0.04 else (1.55 if alt < 0.14 else (1.20 if alt < 0.30 else max(0.75, min(1.15, 2.0 / self.cam_dist))))
            gles.glUniform1f(self.du_pscale, pscale)
            gles.glBindBuffer(GL_ARRAY_BUFFER, self.dots_vbo.value)
            gles.glEnableVertexAttribArray(self.da_city)
            gles.glVertexAttribPointer(self.da_city, 4, GL_FLOAT, 0, 0, ctypes.c_void_p(0))
            gles.glDrawArrays(GL_POINTS, 0, self.dots_count)
            gles.glDisableVertexAttribArray(self.da_city)

        gles.glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)

    def render_nearby_labels(self):
        """When zoomed close (alt < 0.22 / ~1400km), show crisp city labels next to dots."""
        alt = self.cam_dist - 1.0
        if alt >= 0.22:
            return
        cam_pos, cam_r, cam_u, cam_f = self._camera_basis()
        blat = int(math.floor(self.cam_lat / 8.0))
        blon = int(math.floor(self.cam_lon / 8.0))
        cands = []
        locked_id = self.locked_place["id"] if self.locked_place else None
        for dlat in (-1, 0, 1):
            for dlon in (-1, 0, 1):
                nb_lon = blon + dlon
                if nb_lon < -23:
                    nb_lon += 45
                elif nb_lon > 22:
                    nb_lon -= 45
                for p in self.grid.get((blat + dlat, nb_lon), ()):
                    if p["id"] == locked_id:
                        continue
                    pt = self._project_point(p, cam_pos, cam_r, cam_u, cam_f)
                    if pt:
                        sx, sy = pt
                        # Keep clear of top bar & bottom Now Playing cards
                        if 44 < sy < 352 and 14 < sx < SCREEN_W - 14:
                            cands.append((p["size"], sx, sy, p))
        # Prioritize biggest cities first, avoid overlapping labels
        cands.sort(key=lambda x: -x[0])
        placed = [(SCREEN_W // 2 - 90, SCREEN_H // 2 - 60, SCREEN_W // 2 + 90, SCREEN_H // 2 + 32)]
        shown = 0
        for _, sx, sy, p in cands:
            if shown >= 14:
                break
            lbl = p["title"]
            lw, lh = self.measure_text(lbl, self.font_small)
            bx0 = sx + 8
            by0 = sy - lh // 2
            bx1 = bx0 + lw + 6
            by1 = by0 + lh + 2
            if bx1 > SCREEN_W - 8:
                bx0 = sx - lw - 12
                bx1 = sx - 6
            # Collision check against reticle callout & other labels
            overlap = False
            for (px0, py0, px1, py1) in placed:
                if not (bx1 + 4 < px0 or bx0 - 4 > px1 or by1 + 2 < py0 or by0 - 2 > py1):
                    overlap = True
                    break
            if overlap:
                continue
            placed.append((bx0, by0, bx1, by1))
            self.fill_rect(bx0 - 2, by0 - 1, lw + 5, lh + 2, (6, 14, 22), 165)
            self.draw_text(lbl, bx0, by0, self.font_small, (214, 244, 228))
            shown += 1

    def render_reticle(self):
        cx, cy = SCREEN_W // 2, SCREEN_H // 2
        t = time.time() - self.t_start
        locked = self.locked_place is not None

        if locked:
            # Expanding radar lock ripple
            pulse = (t * 0.9) % 1.0
            r_pulse = 18 + int(pulse * 22)
            a_pulse = int((1.0 - pulse) * 140)
            self.draw_ring(cx, cy, r_pulse, C_EMERALD, a_pulse, inner=0.88)

            # Iconic solid emerald double targeting ring
            self.draw_ring(cx, cy, 20, C_EMERALD, 235, inner=0.82)
            self.draw_ring(cx, cy, 10, (190, 255, 220), 210, inner=0.72)

            # Floating City Callout Pill right above the reticle
            p = self.locked_place
            label = f"{p['title']}, {p['country']}  ·  {p['size']} stn"
            tw, _ = self.measure_text(label, self.font_bold)
            pw = min(380, tw + 22)
            px = cx - pw // 2
            py = cy - 52
            self.fill_rect(px, py, pw, 22, (8, 18, 26), 215)
            self.draw_border(px, py, pw, 22, C_EMERALD, 210, 1)
            self.draw_text(label, cx, py + 11, self.font_bold, C_EMERALD, align="center_both", max_w=pw - 12)
        else:
            # Subtle scanning reticle when gliding over ocean/unmapped areas
            self.draw_ring(cx, cy, 18, (180, 220, 200), 145, inner=0.86)
            self.draw_disc(cx, cy, 2.5, C_EMERALD, 170)

        # Precision crosshair ticks
        tick_col = C_EMERALD if locked else (150, 190, 175)
        self.fill_rect(cx - 28, cy, 7, 1, tick_col, 185)
        self.fill_rect(cx + 22, cy, 7, 1, tick_col, 185)
        self.fill_rect(cx, cy - 28, 1, 7, tick_col, 185)
        self.fill_rect(cx, cy + 22, 1, 7, tick_col, 185)

    def render_hud(self, snap: dict):
        # Top translucent header bar
        self.fill_rect(0, 0, SCREEN_W, 34, (6, 12, 20), 185)
        self.fill_rect(0, 33, SCREEN_W, 1, (30, 80, 58), 160)

        # Left Brand: Glowing emerald beacon + EARTH RADIO
        self.draw_disc(17, 17, 5, C_EMERALD, 255)
        self.draw_text("EARTH", 28, 9, self.font_brand, C_EMERALD)
        self.draw_text("RADIO", 88, 9, self.font_brand, C_TEXT)

        # Coordinates + Local Time + Altitude readout
        coord_s = fmt_coords(self.cam_lat, self.cam_lon)
        ltime = local_time_at_lon(self.cam_lon)
        alt_km = int(round(max(0.006, self.cam_dist - 1.0) * 6371.0))
        alt_s = f"{alt_km:,}km" if alt_km >= 1000 else f"{alt_km}km"
        self.draw_text(f"{coord_s}  {ltime}  ALT {alt_s}", 162, 11, self.font_mono, C_TEXT_SUB)

        # Right telemetry: Sleep, Volume, Battery
        rx = SCREEN_W - 10
        if self.battery_pct >= 0:
            bcol = C_EMERALD if self.battery_pct > 25 else (C_AMBER if self.battery_pct > 12 else C_RED)
            bw = self.draw_text(f"{self.battery_pct}%", rx, 10, self.font_small, bcol, align="right")
            rx -= bw + 10
        if self.volume_pct >= 0:
            vw = self.draw_text(f"VOL {self.volume_pct}%", rx, 10, self.font_small, C_TEXT_SUB, align="right")
            rx -= vw + 10
        if self.sleep_deadline > 0:
            rem = max(1, int(math.ceil((self.sleep_deadline - time.time()) / 60.0)))
            self.draw_text(f"ZZZ {rem}m", rx, 10, self.font_sbold, C_GOLD, align="right")

        # Bottom-Left Iconic Radio Garden Now-Playing Glass Card
        ch = snap["channel"]
        state = snap["state"]
        cx, cy, cw, ch_h = 12, 368, 378, 76
        self.fill_rect(cx, cy, cw, ch_h, (7, 15, 24), 215)
        border_col = C_EMERALD if state == "playing" else (C_AMBER if state in ("connecting", "buffering") else (48, 76, 68))
        self.draw_border(cx, cy, cw, ch_h, border_col, 210, 1)
        self.fill_rect(cx, cy, 4, ch_h, border_col, 245)

        if ch:
            # Live pulsing dot + Station Title
            if state == "playing":
                self.draw_disc(cx + 16, cy + 16, 4.5, C_EMERALD, 255)
            elif state in ("connecting", "buffering"):
                self.draw_disc(cx + 16, cy + 16, 4.5, C_AMBER, 255)
            else:
                self.draw_disc(cx + 16, cy + 16, 4, C_TEXT_DIM, 255)

            self.draw_text(ch["title"], cx + 27, cy + 8, self.font_title, C_TEXT, max_w=cw - 108)
            if self.is_fav(ch):
                self.fill_rect(cx + cw - 38, cy + 8, 30, 15, (64, 52, 16), 230)
                self.draw_text("FAV", cx + cw - 23, cy + 15, self.font_sbold, C_GOLD, align="center_both")

            # City, Country + channel index
            loc = f"{ch.get('city', '')}, {ch.get('country', '')}".strip(", ")
            if len(self.playing_place_channels) > 1:
                loc += f"  ({self.playing_ch_idx + 1}/{len(self.playing_place_channels)})"
            self.draw_text(loc, cx + 14, cy + 28, self.font_body, C_EMERALD, max_w=cw - 24)

            # Bottom row: Status / ICY title + Live 16-bar FFT Spectrum!
            if state == "playing":
                sub = snap["icy_title"] or (f"LIVE  ·  {snap['codec']} {snap['bitrate']}k" if snap["bitrate"] else "LIVE BROADCAST")
                scol = C_GOLD if snap["icy_title"] else C_TEXT_SUB
            elif state in ("connecting", "buffering"):
                sub, scol = snap["error_msg"] or "Tuning live stream...", C_AMBER
            elif state == "paused":
                sub, scol = "Paused — press A to resume", C_TEXT_SUB
            else:
                sub, scol = snap["error_msg"] or "Stopped", C_RED
            self.draw_text(sub, cx + 14, cy + 51, self.font_small, scol, max_w=cw - 114)

            # Real-time 16-bar emerald FFT spectrum inside Now Playing card
            ex = cx + cw - 92
            for i in range(16):
                bh = max(2, int(20 * self.eq_bars[i]))
                col = C_EMERALD if i < 11 else C_GOLD
                if state != "playing":
                    col = C_TEXT_DIM
                self.fill_rect(ex + i * 5, cy + ch_h - 8 - bh, 3, bh, col, 235)
        else:
            self.draw_text("Spin the globe to tune in live", cx + 16, cy + 16, self.font_title, C_TEXT)
            self.draw_text("Lock the green circle onto any city beacon", cx + 16, cy + 38, self.font_body, C_TEXT_SUB)
            self.draw_text("Press START to Teleport anywhere on Earth!", cx + 16, cy + 55, self.font_small, C_EMERALD)

        # Bottom-Right Quick Legend Card (compact & readable over globe)
        lx, ly, lw, lh = 398, 368, 230, 76
        self.fill_rect(lx, ly, lw, lh, (7, 15, 24), 195)
        self.draw_border(lx, ly, lw, lh, (40, 68, 62), 180, 1)
        hints = [
            ("STICK", "Spin Globe", "L2/R2", "Zoom"),
            ("A", "Play/Pause", "R1", "Next Stn"),
            ("Y", "City List", "L1", "Favorites"),
            ("X", "Search", "START", "Teleport"),
        ]
        for row_i, (k1, v1, k2, v2) in enumerate(hints):
            ry = ly + 7 + row_i * 17
            self.draw_text(k1, lx + 8, ry, self.font_sbold, C_EMERALD)
            self.draw_text(v1, lx + 48 if row_i == 0 else lx + 24, ry, self.font_small, C_TEXT_SUB)
            self.draw_text(k2, lx + 124, ry, self.font_sbold, C_GOLD)
            self.draw_text(v2, lx + 168, ry, self.font_small, C_TEXT_SUB)

        # Bottom thin footer bar
        self.fill_rect(0, 452, SCREEN_W, 28, (5, 10, 16), 215)
        self.fill_rect(0, 452, SCREEN_W, 1, (30, 62, 54), 150)
        tour_sec, tour_lbl = TOUR_PRESETS[self.tour_idx]
        if tour_sec > 0:
            rem_s = max(0, int(math.ceil(self.tour_next_at - time.time())))
            tour_str = f"WORLD TOUR: {tour_lbl}  (next {rem_s}s)"
            self.draw_text(tour_str, 12, 460, self.font_sbold, C_GOLD)
        else:
            at_lbl = "AUTO-TUNE: ON" if self.auto_tune else "AUTO-TUNE: OFF"
            self.draw_text(at_lbl, 12, 460, self.font_sbold, C_EMERALD if self.auto_tune else C_TEXT_DIM)
        self.draw_text(f"{len(self.places):,} Cities Worldwide", SCREEN_W // 2, 460, self.font_small, C_TEXT_SUB, align="center")
        self.draw_text("[SEL] Tools   [B] Quit", SCREEN_W - 12, 460, self.font_sbold, C_TEXT_SUB, align="right")

    def render_drawer(self, snap: dict):
        # Right slide-in glass drawer for City Stations or Global Favorites
        dx, dy, dw, dh = 276, 40, 354, 406
        self.fill_rect(dx, dy, dw, dh, (7, 14, 24), 238)
        self.draw_border(dx, dy, dw, dh, C_EMERALD, 210, 1)

        cur_id = snap["channel"]["id"] if snap["channel"] else None
        if self.mode == "stations":
            place = self.locked_place or self.playing_place
            title = f"{place['title']}, {place['country']}" if place else "City Stations"
            items = self.channels_cache.get(place["id"], []) if place else []
            loading = bool(place and place["id"] in self.channels_loading)
            self.draw_text(title, dx + 14, dy + 12, self.font_h1, C_EMERALD, max_w=dw - 28)
            self.draw_text(f"{len(items)} live radio stations", dx + 14, dy + 34, self.font_small, C_TEXT_SUB)
            footer = "[A] Tune   [X] Favorite   [B] Close"
        else:
            items = self.favorites
            loading = False
            self.draw_text("GLOBAL FAVORITES", dx + 14, dy + 12, self.font_h1, C_GOLD)
            self.draw_text(f"{len(items)} saved stations — Select to Fly & Play", dx + 14, dy + 34, self.font_small, C_TEXT_SUB)
            footer = "[A] Fly & Play   [Y] Remove   [B] Close"

        self.fill_rect(dx + 10, dy + 52, dw - 20, 1, (38, 66, 60), 180)

        if loading and not items:
            self.draw_text("Loading live stations...", dx + dw // 2, dy + 170, self.font_title, C_EMERALD, align="center")
        elif not items:
            msg = "No saved favorites yet" if self.mode == "favorites" else "No stations available"
            self.draw_text(msg, dx + dw // 2, dy + 170, self.font_title, C_TEXT_SUB, align="center")
        else:
            row_h = 40
            for row in range(8):
                idx = self.drawer_scroll + row
                if idx >= len(items):
                    break
                ch = items[idx]
                ry = dy + 58 + row * row_h
                sel = (idx == self.drawer_sel)
                playing = (ch["id"] == cur_id)
                if sel:
                    self.fill_rect(dx + 10, ry, dw - 20, row_h - 4, (18, 46, 48), 235)
                    self.draw_border(dx + 10, ry, dw - 20, row_h - 4, C_EMERALD, 220, 1)
                elif playing:
                    self.fill_rect(dx + 10, ry, dw - 20, row_h - 4, (14, 34, 34), 210)
                else:
                    self.fill_rect(dx + 10, ry, dw - 20, row_h - 4, (12, 22, 34), 190)

                col = C_GOLD if playing else (C_TEXT if sel else C_TEXT_SUB)
                self.draw_text(ch["title"], dx + 20, ry + 5, self.font_bold, col, max_w=dw - 72)
                sub = f"{ch.get('city', '')}, {ch.get('country', '')}".strip(", ") if self.mode == "favorites" else (
                    "ON AIR" if playing else "Live Stream"
                )
                self.draw_text(sub, dx + 20, ry + 20, self.font_small, C_EMERALD if playing else C_TEXT_DIM, max_w=dw - 72)
                if self.is_fav(ch):
                    self.draw_text("FAV", dx + dw - 18, ry + 11, self.font_sbold, C_GOLD, align="right")

        self.fill_rect(dx + 10, dy + dh - 28, dw - 20, 1, (38, 66, 60), 160)
        self.draw_text(footer, dx + dw // 2, dy + dh - 14, self.font_sbold, C_TEXT_SUB, align="center_both")

    def render_search(self):
        self.fill_rect(0, 34, SCREEN_W, SCREEN_H - 34, (5, 10, 18), 228)
        mx, my, mw, mh = 18, 44, SCREEN_W - 36, 398
        self.fill_rect(mx, my, mw, mh, (10, 18, 30), 245)
        self.draw_border(mx, my, mw, mh, C_EMERALD, 210, 1)

        self.draw_text("SEARCH 12,845 GLOBAL CITIES & COUNTRIES", mx + 14, my + 10, self.font_sbold, C_EMERALD)
        self.draw_text(f"{len(self.search_results)} matches", mx + mw - 14, my + 10, self.font_sbold, C_GOLD, align="right")

        # Input Box
        self.fill_rect(mx + 14, my + 28, 348, 30, (6, 12, 22), 255)
        self.draw_border(mx + 14, my + 28, 348, 30, C_GOLD if not self.search_in_results else C_TEXT_DIM, 210, 1)
        cur = "_" if int(time.time() * 2) % 2 == 0 else " "
        self.draw_text(self.osk_text + cur if self.osk_text else "Type city or country...", mx + 22, my + 36,
                       self.font_title, C_TEXT if self.osk_text else C_TEXT_DIM)

        # Quick Global Cities Row
        qy = my + 66
        qw = 348 // 4
        for i, word in enumerate(OSK_QUICK[:8]):
            rx = mx + 14 + (i % 4) * qw
            ry = qy + (i // 4) * 24
            sel = (not self.search_in_results) and self.osk_in_quick and i == self.osk_quick_idx
            self.fill_rect(rx, ry, qw - 4, 21, (20, 68, 52) if sel else (18, 28, 44), 240)
            if sel:
                self.draw_border(rx, ry, qw - 4, 21, C_GOLD, 240, 1)
            self.draw_text(word, rx + (qw - 4) // 2, ry + 10, self.font_sbold,
                           C_TEXT if sel else C_TEXT_SUB, align="center_both")

        # Compact QWERTY Keypad (left pane)
        ky = my + 124
        for r_i, row in enumerate(OSK_ROWS):
            cols = len(row)
            kw = (348 - (cols - 1) * 4) // cols
            kh = 46
            for c_i, ch in enumerate(row):
                kx = mx + 14 + c_i * (kw + 4)
                ky_r = ky + r_i * (kh + 5)
                sel = (not self.search_in_results) and (not self.osk_in_quick) and r_i == self.osk_row and c_i == self.osk_col
                bg = (24, 96, 66) if sel else ((18, 58, 42) if ch == "GO" else (18, 28, 44))
                self.fill_rect(kx, ky_r, kw, kh, bg, 245)
                self.draw_border(kx, ky_r, kw, kh, C_GOLD if sel else (42, 62, 86), 220, 1)
                self.draw_text(ch, kx + kw // 2, ky_r + kh // 2, self.font_title,
                               C_TEXT if sel or ch == "GO" else C_TEXT_SUB, align="center_both")

        # Live Matching Cities List (right pane)
        rx, ry, rw, rh = mx + 372, my + 28, mw - 386, mh - 42
        self.fill_rect(rx, ry, rw, rh, (7, 14, 24), 245)
        self.draw_border(rx, ry, rw, rh, C_EMERALD if self.search_in_results else (40, 62, 80), 210, 1)
        for row in range(7):
            idx = self.search_res_scroll + row
            if idx >= len(self.search_results):
                break
            p = self.search_results[idx]
            iy = ry + 6 + row * 49
            sel = self.search_in_results and idx == self.search_res_idx
            if sel:
                self.fill_rect(rx + 6, iy, rw - 12, 44, (18, 56, 48), 240)
                self.draw_border(rx + 6, iy, rw - 12, 44, C_EMERALD, 230, 1)
            else:
                self.fill_rect(rx + 6, iy, rw - 12, 44, (13, 22, 36), 210)
            self.draw_text(p["title"], rx + 12, iy + 6, self.font_bold, C_TEXT if sel else C_TEXT_SUB, max_w=rw - 24)
            self.draw_text(f"{p['country']} · {p['size']} stn", rx + 12, iy + 23, self.font_small,
                           C_EMERALD if sel else C_TEXT_DIM, max_w=rw - 24)

        self.fill_rect(0, 452, SCREEN_W, 28, (5, 10, 16), 255)
        self.fill_rect(0, 452, SCREEN_W, 1, (30, 62, 54), 180)
        self.draw_text("[A] Type/Fly   [Y] Bksp   [X] Clear   [START] Fly to Top Match   [B] Cancel",
                       SCREEN_W // 2, 466, self.font_sbold, C_TEXT_SUB, align="center_both")

    def render_tools(self):
        self.fill_rect(0, 34, SCREEN_W, SCREEN_H - 34, (5, 10, 18), 205)
        mw, mh = 420, 346
        mx, my = (SCREEN_W - mw) // 2, 62
        self.fill_rect(mx, my, mw, mh, (10, 19, 32), 248)
        self.draw_border(mx, my, mw, mh, C_EMERALD, 220, 1)
        self.draw_text("EARTH RADIO SETTINGS & POWER", mx + mw // 2, my + 12, self.font_h1, C_EMERALD, align="center")

        sm = SLEEP_PRESETS[self.sleep_preset_idx]
        _, tour_lbl = TOUR_PRESETS[self.tour_idx]
        opts = [
            (f"World Tour Auto-Jump: < {tour_lbl} >", "Randomly fly to global stations every 5s-5m (L/R or A)"),
            (f"Auto-Tune on Hover: {'ON' if self.auto_tune else 'OFF'}", "Automatically tune when reticle locks a city"),
            (f"Globe Style: < {GLOBE_STYLES[self.style_idx][1]} >", "Vector Outline (default), Satellite, or Satellite Dusk"),
            ("Pocket Mode (Turn Screen Off)", "Keep audio playing, press any button to wake"),
            (f"Sleep Timer: {'OFF' if sm == 0 else f'{sm} min'}", "Auto-stop audio after countdown"),
            ("Stop Playback", "Silence active radio stream"),
            ("Quit Earth Radio", "Save favorites & return to muOS"),
        ]
        for i, (t, s) in enumerate(opts):
            ry = my + 44 + i * 42
            sel = (i == self.tools_idx)
            self.fill_rect(mx + 14, ry, mw - 28, 36, (18, 52, 48) if sel else (15, 25, 40), 235)
            if sel:
                self.draw_border(mx + 14, ry, mw - 28, 36, C_GOLD, 230, 1)
            col = C_RED if i == 6 and sel else (C_GOLD if sel else C_TEXT_SUB)
            self.draw_text(t, mx + 24, ry + 4, self.font_bold, col)
            self.draw_text(s, mx + 24, ry + 20, self.font_small, C_TEXT_DIM)

    def render_toast(self):
        if time.time() < self.toast_until and self.toast_msg:
            tw, _ = self.measure_text(self.toast_msg, self.font_bold)
            pw = min(SCREEN_W - 40, tw + 28)
            px = (SCREEN_W - pw) // 2
            py = 44
            self.fill_rect(px, py, pw, 26, (8, 22, 24), 235)
            self.draw_border(px, py, pw, 26, C_EMERALD, 230, 1)
            self.draw_text(self.toast_msg, SCREEN_W // 2, py + 13, self.font_bold, C_EMERALD, align="center_both")

    def render(self):
        if self.screen_off:
            return
        gles.glClearColor(0.015, 0.025, 0.048, 1.0)
        gles.glClear(GL_COLOR_BUFFER_BIT)

        snap = self.engine.snapshot()
        self.render_globe()
        if self.mode == "globe":
            self.render_nearby_labels()
            self.render_reticle()
        self.render_hud(snap)

        if self.mode in ("stations", "favorites"):
            self.render_drawer(snap)
        elif self.mode == "search":
            self.render_search()
        elif self.mode == "tools":
            self.render_tools()

        self.render_toast()
        sdl.SDL_GL_SwapWindow(self.win)

    # -----------------------------------------------------------------------
    # Main Loop & Clean Shutdown
    # -----------------------------------------------------------------------
