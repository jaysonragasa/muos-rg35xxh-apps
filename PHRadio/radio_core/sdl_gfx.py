#!/usr/bin/env python3
"""SDL2/TTF/IMG/GFX Bindings, Hardware Controls & Optimized RadioGfxMixin."""

import ctypes
import hashlib
import os
import re
import subprocess
import time

from radio_core.constants import *  # noqa: F401,F403

# ---------------------------------------------------------------------------
# SDL2 / SDL2_ttf / SDL2_image / SDL2_gfx CTypes Bindings
# ---------------------------------------------------------------------------
sdl = ctypes.CDLL("libSDL2-2.0.so.0")
ttf = ctypes.CDLL("libSDL2_ttf-2.0.so.0")
img = ctypes.CDLL("libSDL2_image-2.0.so.0")
gfx = ctypes.CDLL("libSDL2_gfx-1.0.so.0")


class SDL_Color(ctypes.Structure):
    _fields_ = [("r", ctypes.c_uint8), ("g", ctypes.c_uint8),
                ("b", ctypes.c_uint8), ("a", ctypes.c_uint8)]


class SDL_FPoint(ctypes.Structure):
    _fields_ = [("x", ctypes.c_float), ("y", ctypes.c_float)]


class SDL_Vertex(ctypes.Structure):
    _fields_ = [
        ("position", SDL_FPoint),
        ("color", SDL_Color),
        ("tex_coord", SDL_FPoint),
    ]


class SDL_Rect(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int), ("y", ctypes.c_int),
                ("w", ctypes.c_int), ("h", ctypes.c_int)]


class SDL_Event(ctypes.Structure):
    _fields_ = [("raw", ctypes.c_uint8 * 64)]


sdl.SDL_Init.argtypes = [ctypes.c_uint32]
sdl.SDL_Init.restype = ctypes.c_int
sdl.SDL_Quit.restype = None

sdl.SDL_CreateWindow.argtypes = [
    ctypes.c_char_p, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, ctypes.c_int, ctypes.c_uint32,
]
sdl.SDL_CreateWindow.restype = ctypes.c_void_p
sdl.SDL_DestroyWindow.argtypes = [ctypes.c_void_p]

sdl.SDL_CreateRenderer.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32]
sdl.SDL_CreateRenderer.restype = ctypes.c_void_p
sdl.SDL_DestroyRenderer.argtypes = [ctypes.c_void_p]

sdl.SDL_SetRenderDrawColor.argtypes = [
    ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8
]
sdl.SDL_SetRenderDrawBlendMode.argtypes = [ctypes.c_void_p, ctypes.c_int]
sdl.SDL_RenderClear.argtypes = [ctypes.c_void_p]
sdl.SDL_RenderFillRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(SDL_Rect)]
sdl.SDL_RenderDrawRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(SDL_Rect)]
sdl.SDL_RenderDrawLine.argtypes = [
    ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int
]
sdl.SDL_RenderCopy.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(SDL_Rect)
]
sdl.SDL_RenderGeometry.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p,
    ctypes.POINTER(SDL_Vertex), ctypes.c_int,
    ctypes.POINTER(ctypes.c_int), ctypes.c_int,
]
sdl.SDL_RenderGeometry.restype = ctypes.c_int
sdl.SDL_RenderSetClipRect.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
sdl.SDL_RenderPresent.argtypes = [ctypes.c_void_p]

sdl.SDL_CreateTextureFromSurface.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
sdl.SDL_CreateTextureFromSurface.restype = ctypes.c_void_p
sdl.SDL_SetTextureBlendMode.argtypes = [ctypes.c_void_p, ctypes.c_int]
sdl.SDL_DestroyTexture.argtypes = [ctypes.c_void_p]
sdl.SDL_FreeSurface.argtypes = [ctypes.c_void_p]
sdl.SDL_QueryTexture.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
    ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
]

sdl.SDL_PollEvent.argtypes = [ctypes.c_void_p]
sdl.SDL_PollEvent.restype = ctypes.c_int

sdl.SDL_NumJoysticks.restype = ctypes.c_int
sdl.SDL_JoystickOpen.argtypes = [ctypes.c_int]
sdl.SDL_JoystickOpen.restype = ctypes.c_void_p
sdl.SDL_JoystickClose.argtypes = [ctypes.c_void_p]
sdl.SDL_JoystickGetButton.argtypes = [ctypes.c_void_p, ctypes.c_int]
sdl.SDL_JoystickGetButton.restype = ctypes.c_uint8
sdl.SDL_JoystickGetHat.argtypes = [ctypes.c_void_p, ctypes.c_int]
sdl.SDL_JoystickGetHat.restype = ctypes.c_uint8
sdl.SDL_JoystickGetAxis.argtypes = [ctypes.c_void_p, ctypes.c_int]
sdl.SDL_JoystickGetAxis.restype = ctypes.c_int16

ttf.TTF_Init.restype = ctypes.c_int
ttf.TTF_Quit.restype = None
ttf.TTF_OpenFont.argtypes = [ctypes.c_char_p, ctypes.c_int]
ttf.TTF_OpenFont.restype = ctypes.c_void_p
ttf.TTF_CloseFont.argtypes = [ctypes.c_void_p]
ttf.TTF_RenderUTF8_Blended.argtypes = [ctypes.c_void_p, ctypes.c_char_p, SDL_Color]
ttf.TTF_RenderUTF8_Blended.restype = ctypes.c_void_p
ttf.TTF_SizeUTF8.argtypes = [
    ctypes.c_void_p, ctypes.c_char_p,
    ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
]

img.IMG_Init.argtypes = [ctypes.c_int]
img.IMG_Init.restype = ctypes.c_int
img.IMG_Quit.restype = None
img.IMG_LoadTexture.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
img.IMG_LoadTexture.restype = ctypes.c_void_p

gfx.roundedBoxRGBA.argtypes = [
    ctypes.c_void_p, ctypes.c_int16, ctypes.c_int16, ctypes.c_int16, ctypes.c_int16,
    ctypes.c_int16, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8,
]
gfx.roundedRectangleRGBA.argtypes = [
    ctypes.c_void_p, ctypes.c_int16, ctypes.c_int16, ctypes.c_int16, ctypes.c_int16,
    ctypes.c_int16, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8,
]
gfx.filledCircleRGBA.argtypes = [
    ctypes.c_void_p, ctypes.c_int16, ctypes.c_int16, ctypes.c_int16,
    ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8,
]
gfx.aacircleRGBA.argtypes = [
    ctypes.c_void_p, ctypes.c_int16, ctypes.c_int16, ctypes.c_int16,
    ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8,
]


# ---------------------------------------------------------------------------
# System Helpers (Battery, Volume, Screen Backlight)
# ---------------------------------------------------------------------------
def get_battery_percent() -> int:
    try:
        with open(BATTERY_PATH, "r") as f:
            return max(0, min(100, int(f.read().strip())))
    except Exception:
        return -1


def get_system_volume() -> int:
    try:
        out = subprocess.check_output(
            ["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"],
            stderr=subprocess.DEVNULL, timeout=1.0,
        ).decode("utf-8", "ignore").strip()
        m = re.search(r"Volume:\s*([0-9.]+)", out)
        if m:
            muted = "[MUTED]" in out
            return 0 if muted else int(round(float(m.group(1)) * 100))
    except Exception:
        pass
    return -1


def adjust_system_volume(delta_pct: int):
    try:
        sign = "+" if delta_pct > 0 else "-"
        amt = f"{abs(delta_pct)}%{sign}"
        subprocess.Popen(
            ["wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", amt],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass


def get_saved_brightness() -> int:
    try:
        with open(BRIGHT_CONF, "r") as f:
            v = int(f.read().strip())
            return max(20, min(255, v))
    except Exception:
        return 120


def set_screen_backlight(on: bool, restore_val: int = 120):
    """Toggle Allwinner H700 LCD backlight directly via /sys/kernel/debug/dispdbg (0..255).
    Avoids muOS bright.sh's LCD_DISABLE / CURR_BRIGHT==NEW_BRIGHT wake-skip bugs."""
    val = max(20, min(255, int(restore_val))) if on else 0
    try:
        if on:
            for p in ("/sys/class/graphics/fb0/blank", "/tmp/fb_blank"):
                if os.path.exists(p):
                    try:
                        with open(p, "w") as f:
                            f.write("0\n")
                    except OSError:
                        pass
            try:
                if os.path.exists("/tmp/mux_blank"):
                    os.unlink("/tmp/mux_blank")
            except OSError:
                pass
        if os.path.exists("/sys/kernel/debug/dispdbg/start"):
            with open("/sys/kernel/debug/dispdbg/name", "w") as f:
                f.write("lcd0")
            with open("/sys/kernel/debug/dispdbg/command", "w") as f:
                f.write("setbl")
            with open("/sys/kernel/debug/dispdbg/param", "w") as f:
                f.write(str(val))
            with open("/sys/kernel/debug/dispdbg/start", "w") as f:
                f.write("1")
            return
        if os.path.exists(BRIGHT_SCRIPT):
            subprocess.Popen(
                [BRIGHT_SCRIPT, "R" if on else "0"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
    except Exception:
        pass




class RadioGfxMixin:
    """Optimized SDL2 primitives (blend/rect/vertex/measure caching) & logo/marquee helpers."""

    def _find_font(self, bold: bool = False, mono: bool = False) -> bytes:
        candidates = []
        if mono:
            candidates = [
                "/usr/share/fonts/liberation/LiberationMono-Bold.ttf" if bold else "/usr/share/fonts/liberation/LiberationMono-Regular.ttf",
                "/opt/muos/share/emulator/mreader/resources/fonts/DejaVuSansMono.ttf",
            ]
        else:
            candidates = [
                "/usr/share/fonts/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/liberation/LiberationSans-Regular.ttf",
                "/opt/muos/share/emulator/mreader/resources/fonts/DejaVuSans.ttf",
            ]
        for p in candidates:
            if os.path.exists(p):
                return p.encode("utf-8")
        return b"/usr/share/fonts/liberation/LiberationSans-Regular.ttf"

    def _init_sdl(self):
        sdl.SDL_Init(0x00000220)  # VIDEO | JOYSTICK
        ttf.TTF_Init()
        img.IMG_Init(1 | 2 | 8)   # JPG | PNG | WEBP

        self.win = sdl.SDL_CreateWindow(
            b"PH Radio", 0x1FFF0000, 0x1FFF0000, SCREEN_W, SCREEN_H, 0x00000004
        )
        self.rend = sdl.SDL_CreateRenderer(self.win, -1, 0x00000002 | 0x00000004)
        sdl.SDL_SetRenderDrawBlendMode(self.rend, 0)
        sdl.SDL_SetRenderDrawColor(self.rend, C_BG[0], C_BG[1], C_BG[2], 255)
        for _ in range(3):
            sdl.SDL_RenderClear(self.rend)
            sdl.SDL_RenderPresent(self.rend)
        sdl.SDL_SetRenderDrawBlendMode(self.rend, 1)

        self.joy = sdl.SDL_JoystickOpen(0) if sdl.SDL_NumJoysticks() > 0 else None

        f_reg = self._find_font(bold=False)
        f_bold = self._find_font(bold=True)
        f_mono = self._find_font(bold=True, mono=True)

        self.font_brand = ttf.TTF_OpenFont(f_bold, 18)
        self.font_h1    = ttf.TTF_OpenFont(f_bold, 22)
        self.font_freq  = ttf.TTF_OpenFont(f_mono, 26)
        self.font_title = ttf.TTF_OpenFont(f_bold, 15)
        self.font_body  = ttf.TTF_OpenFont(f_reg, 13)
        self.font_bold  = ttf.TTF_OpenFont(f_bold, 13)
        self.font_small = ttf.TTF_OpenFont(f_reg, 11)
        self.font_sbold = ttf.TTF_OpenFont(f_bold, 11)
        self.font_key   = ttf.TTF_OpenFont(f_bold, 15)
        self._blend_mode = -1
        self._rect_tmp = SDL_Rect(0, 0, 0, 0)
        self._quad_verts = (SDL_Vertex * 4)()
        self._quad_idxs = (ctypes.c_int * 6)(0, 1, 2, 0, 2, 3)
        self._measure_cache = {}

    def _set_blend(self, mode: int):
        if getattr(self, "_blend_mode", -1) != mode:
            sdl.SDL_SetRenderDrawBlendMode(self.rend, mode)
            self._blend_mode = mode

    def fill_rect(self, x, y, w, h, rgb, a=255):
        if w <= 0 or h <= 0 or a <= 0:
            return
        aa = 255 if a >= 255 else int(a)
        self._set_blend(1 if aa < 255 else 0)
        sdl.SDL_SetRenderDrawColor(self.rend, rgb[0], rgb[1], rgb[2], aa)
        r = self._rect_tmp
        r.x, r.y, r.w, r.h = int(x), int(y), int(w), int(h)
        sdl.SDL_RenderFillRect(self.rend, ctypes.byref(r))

    def draw_rect(self, x, y, w, h, rgb, a=255):
        if w <= 0 or h <= 0 or a <= 0:
            return
        aa = 255 if a >= 255 else int(a)
        self._set_blend(1 if aa < 255 else 0)
        sdl.SDL_SetRenderDrawColor(self.rend, rgb[0], rgb[1], rgb[2], aa)
        r = self._rect_tmp
        r.x, r.y, r.w, r.h = int(x), int(y), int(w), int(h)
        sdl.SDL_RenderDrawRect(self.rend, ctypes.byref(r))

    def draw_line(self, x1, y1, x2, y2, rgb, a=255):
        aa = 255 if a >= 255 else int(a)
        if aa <= 0:
            return
        self._set_blend(1 if aa < 255 else 0)
        sdl.SDL_SetRenderDrawColor(self.rend, rgb[0], rgb[1], rgb[2], aa)
        sdl.SDL_RenderDrawLine(self.rend, int(x1), int(y1), int(x2), int(y2))

    def draw_quad(self, tex, pts, cols, uvs=None):
        """Hardware-accelerated 3D perspective quad via SDL_RenderGeometry (zero alloc!)."""
        if uvs is None:
            uvs = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
        verts = self._quad_verts
        for i in range(4):
            v = verts[i]
            v.position.x = float(pts[i][0])
            v.position.y = float(pts[i][1])
            c = cols[i]
            v.color.r = int(c[0])
            v.color.g = int(c[1])
            v.color.b = int(c[2])
            v.color.a = int(c[3]) if len(c) > 3 else 255
            v.tex_coord.x = float(uvs[i][0])
            v.tex_coord.y = float(uvs[i][1])
        self._set_blend(1)
        sdl.SDL_RenderGeometry(self.rend, tex, verts, 4, self._quad_idxs, 6)

    def fill_rrect(self, x, y, w, h, rad, rgb, a=255):
        if w <= 0 or h <= 0 or a <= 0:
            return
        if w < 10 or h < 10 or rad <= 1:
            self.fill_rect(x, y, w, h, rgb, a)
            return
        rad = min(rad, (w - 2) // 2, (h - 2) // 2)
        gfx.roundedBoxRGBA(
            self.rend, int(x), int(y), int(x + w - 1), int(y + h - 1),
            int(rad), rgb[0], rgb[1], rgb[2], min(255, int(a)),
        )
        self._blend_mode = -1

    def draw_rrect(self, x, y, w, h, rad, rgb, a=255):
        if w <= 2 or h <= 2 or a <= 0:
            return
        rad = min(rad, w // 2, h // 2)
        gfx.roundedRectangleRGBA(
            self.rend, int(x), int(y), int(x + w - 1), int(y + h - 1),
            int(rad), rgb[0], rgb[1], rgb[2], min(255, int(a)),
        )
        self._blend_mode = -1

    def fill_circle(self, cx, cy, rad, rgb, a=255):
        if rad <= 0 or a <= 0:
            return
        gfx.filledCircleRGBA(
            self.rend, int(cx), int(cy), int(rad), rgb[0], rgb[1], rgb[2], min(255, int(a))
        )
        self._blend_mode = -1

    def set_clip(self, rect_tuple=None):
        if rect_tuple is None:
            sdl.SDL_RenderSetClipRect(self.rend, None)
        else:
            r = self._rect_tmp
            r.x, r.y, r.w, r.h = int(rect_tuple[0]), int(rect_tuple[1]), int(rect_tuple[2]), int(rect_tuple[3])
            sdl.SDL_RenderSetClipRect(self.rend, ctypes.byref(r))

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
        tex = sdl.SDL_CreateTextureFromSurface(self.rend, surf)
        sdl.SDL_FreeSurface(surf)
        if not tex:
            return None
        w = ctypes.c_int(0)
        h = ctypes.c_int(0)
        sdl.SDL_QueryTexture(tex, None, None, ctypes.byref(w), ctypes.byref(h))
        val = (tex, w.value, h.value)
        self.text_cache[key] = val
        while len(self.text_cache) > self.max_text_cache:
            _, (old_tex, _, _) = self.text_cache.popitem(last=False)
            sdl.SDL_DestroyTexture(old_tex)
        return val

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
        if not text:
            return ""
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

    def draw_text(self, text: str, x: int, y: int, font, rgb, align: str = "left", max_w: int = 0) -> int:
        if not text:
            return 0
        if max_w > 0:
            text = self.truncate_text(text, font, max_w)
        res = self._get_text_tex(text, font, rgb)
        if not res:
            return 0
        tex, w, h = res
        dx = int(x)
        dy = int(y)
        if align == "center":
            dx -= w // 2
        elif align == "right":
            dx -= w
        elif align == "center_both":
            dx -= w // 2
            dy -= h // 2
        elif align == "vcenter":
            dy -= h // 2
        dst = SDL_Rect(dx, dy, w, h)
        sdl.SDL_RenderCopy(self.rend, tex, None, ctypes.byref(dst))
        return w

    def draw_marquee(self, text: str, x: int, y: int, max_w: int, h: int, font, rgb):
        if not text:
            return
        res = self._get_text_tex(text, font, rgb)
        if not res:
            return
        tex, tw, th = res
        self.set_clip((x, y, max_w, h))
        dy = y + (h - th) // 2
        if tw <= max_w:
            dst = SDL_Rect(x, dy, tw, th)
            sdl.SDL_RenderCopy(self.rend, tex, None, ctypes.byref(dst))
        else:
            gap = 48
            span = tw + gap
            elapsed = time.time() - self.t_start
            # Pause briefly then smoothly scroll
            offset = int((elapsed * 36.0) % span)
            dst1 = SDL_Rect(x - offset, dy, tw, th)
            dst2 = SDL_Rect(x - offset + span, dy, tw, th)
            sdl.SDL_RenderCopy(self.rend, tex, None, ctypes.byref(dst1))
            sdl.SDL_RenderCopy(self.rend, tex, None, ctypes.byref(dst2))
        self.set_clip(None)

    def draw_station_logo(self, station: dict, x: int, y: int, size: int):
        # Clean rounded white/dark backing frame so transparent logos pop
        self.fill_rrect(x, y, size, size, 8, (24, 34, 56))
        tex_info = self.logos.get_texture(station)
        if tex_info:
            tex, tw, th = tex_info
            # White backing inside card for logos with dark text
            self.fill_rrect(x + 2, y + 2, size - 4, size - 4, 6, (242, 245, 250))
            inner = size - 6
            if tw > 0 and th > 0:
                scale = min(inner / tw, inner / th)
                dw = max(1, int(tw * scale))
                dh = max(1, int(th * scale))
            else:
                dw = dh = inner
            dst = SDL_Rect(x + (size - dw) // 2, y + (size - dh) // 2, dw, dh)
            sdl.SDL_RenderCopy(self.rend, tex, None, ctypes.byref(dst))
        else:
            # Vibrant deterministic monogram placeholder while logo downloads
            h = int(hashlib.md5(station.get("title", "PH").encode()).hexdigest()[:6], 16)
            bg = (55 + (h >> 16) % 110, 65 + ((h >> 8) & 0xFF) % 100, 95 + (h & 0xFF) % 120)
            self.fill_rrect(x + 2, y + 2, size - 4, size - 4, 6, bg)
            words = [w for w in re.split(r"[^A-Za-z0-9]+", station.get("title", "PH")) if w]
            mono = (words[0][:2] if len(words) == 1 else (words[0][0] + words[1][0])).upper() if words else "FM"
            fnt = self.font_h1 if size >= 90 else self.font_title
            self.draw_text(mono, x + size // 2, y + size // 2, fnt, C_TEXT, align="center_both")
        self.draw_rrect(x, y, size, size, 8, C_BORDER, 180)

    # -----------------------------------------------------------------------
    # Filtering & List Management
    # -----------------------------------------------------------------------
    def show_toast(self, msg: str, duration: float = 2.0):
        self.toast_msg = msg
        self.toast_until = time.time() + duration

