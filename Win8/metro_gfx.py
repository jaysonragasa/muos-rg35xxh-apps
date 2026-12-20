#!/usr/bin/env python3
"""
Windows 8 Metro 60 FPS Graphics Engine (SDL2 / SDL2_ttf / SDL2_image / SDL2_gfx).
Provides smooth easing functions, Metro Start Screen themes & animated geometric ribbons,
crisp flat white Metro icons (Weather, News, Photos, Clock, Calc, Monitor, Settings,
Radio, Globe, Explorer, Retro Windows, etc.), wrapped text, and cursor rendering.
"""

import collections
import ctypes
import math
import os

SCREEN_W = 640
SCREEN_H = 480
SDL_PIXELFORMAT_ABGR8888 = 0x16762004

# Authentic Windows 8 Start Screen Themes: (Name, bg_dark, bg_accent, ribbon_col)
WIN8_THEMES = [
    ("Deep Indigo",    (24, 0, 82),    (48, 12, 128),  (74, 24, 168)),
    ("Metro Teal",     (0, 64, 80),    (0, 96, 114),   (0, 134, 152)),
    ("Emerald Forest", (0, 62, 34),    (0, 96, 52),    (16, 134, 72)),
    ("Crimson Red",    (76, 8, 28),    (118, 14, 42),  (164, 26, 62)),
    ("Cobalt Ocean",   (12, 42, 92),   (20, 68, 140),  (34, 98, 186)),
    ("Midnight Slate", (22, 26, 36),   (36, 44, 60),   (54, 68, 92)),
]

CURSOR_ARROW_MAP = [
    "B.............",
    "BB............",
    "BWB...........",
    "BWWB..........",
    "BWWWB.........",
    "BWWWWB........",
    "BWWWWWB.......",
    "BWWWWWWB......",
    "BWWWWWWWB.....",
    "BWWWWWWWWB....",
    "BWWWWWWWWWB...",
    "BWWWWWWBBBBB..",
    "BWWWBWWB......",
    "BWWB.BWWB.....",
    "BWB..BWWB.....",
    "BB....BWWB....",
    "B.....BWWB....",
    ".......BB.....",
]


# ---------------------------------------------------------------------------
# Smooth Windows 8 Motion Curves
# ---------------------------------------------------------------------------
def clamp01(t: float) -> float:
    return 0.0 if t <= 0.0 else (1.0 if t >= 1.0 else t)


def ease_out_cubic(t: float) -> float:
    t = clamp01(t)
    u = 1.0 - t
    return 1.0 - u * u * u


def ease_out_quint(t: float) -> float:
    t = clamp01(t)
    u = 1.0 - t
    return 1.0 - u * u * u * u * u


def ease_in_out_cubic(t: float) -> float:
    t = clamp01(t)
    return 4 * t * t * t if t < 0.5 else 1 - ((-2 * t + 2) ** 3) / 2


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def shade(rgb: tuple, mult: float) -> tuple[int, int, int]:
    return (
        max(0, min(255, int(rgb[0] * mult))),
        max(0, min(255, int(rgb[1] * mult))),
        max(0, min(255, int(rgb[2] * mult))),
    )


# ---------------------------------------------------------------------------
# SDL2 / TTF / Image / GFX Bindings
# ---------------------------------------------------------------------------
class SDL_Color(ctypes.Structure):
    _fields_ = [("r", ctypes.c_uint8), ("g", ctypes.c_uint8),
                ("b", ctypes.c_uint8), ("a", ctypes.c_uint8)]


class SDL_Rect(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int), ("y", ctypes.c_int),
                ("w", ctypes.c_int), ("h", ctypes.c_int)]


class SDL_Event(ctypes.Structure):
    _fields_ = [("raw", ctypes.c_uint8 * 64)]


sdl = ctypes.CDLL("libSDL2-2.0.so.0")
ttf = ctypes.CDLL("libSDL2_ttf-2.0.so.0")
img = ctypes.CDLL("libSDL2_image-2.0.so.0")
gfx = ctypes.CDLL("libSDL2_gfx-1.0.so.0")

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
sdl.SDL_SetRenderTarget.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
sdl.SDL_SetRenderTarget.restype = ctypes.c_int
sdl.SDL_RenderFillRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(SDL_Rect)]
sdl.SDL_RenderDrawRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(SDL_Rect)]
sdl.SDL_RenderDrawLine.argtypes = [
    ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int
]
sdl.SDL_RenderCopy.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(SDL_Rect)
]
sdl.SDL_RenderSetClipRect.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
sdl.SDL_RenderPresent.argtypes = [ctypes.c_void_p]
sdl.SDL_RenderReadPixels.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_int
]
sdl.SDL_RenderReadPixels.restype = ctypes.c_int
sdl.SDL_CreateTextureFromSurface.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
sdl.SDL_CreateTextureFromSurface.restype = ctypes.c_void_p
sdl.SDL_CreateTexture.argtypes = [
    ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_int, ctypes.c_int
]
sdl.SDL_CreateTexture.restype = ctypes.c_void_p
sdl.SDL_UpdateTexture.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int
]
sdl.SDL_SetTextureBlendMode.argtypes = [ctypes.c_void_p, ctypes.c_int]
sdl.SDL_SetTextureColorMod.argtypes = [ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8]
sdl.SDL_SetTextureAlphaMod.argtypes = [ctypes.c_void_p, ctypes.c_uint8]
sdl.SDL_DestroyTexture.argtypes = [ctypes.c_void_p]
sdl.SDL_FreeSurface.argtypes = [ctypes.c_void_p]
sdl.SDL_QueryTexture.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
    ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
]
sdl.SDL_ShowCursor.argtypes = [ctypes.c_int]
sdl.SDL_ShowCursor.restype = ctypes.c_int
sdl.SDL_PollEvent.argtypes = [ctypes.c_void_p]
sdl.SDL_PollEvent.restype = ctypes.c_int
sdl.SDL_NumJoysticks.restype = ctypes.c_int
sdl.SDL_JoystickOpen.argtypes = [ctypes.c_int]
sdl.SDL_JoystickOpen.restype = ctypes.c_void_p
sdl.SDL_JoystickClose.argtypes = [ctypes.c_void_p]
sdl.SDL_JoystickNumAxes.argtypes = [ctypes.c_void_p]
sdl.SDL_JoystickNumAxes.restype = ctypes.c_int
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

gfx.filledCircleRGBA.argtypes = [
    ctypes.c_void_p, ctypes.c_int16, ctypes.c_int16, ctypes.c_int16,
    ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8,
]
gfx.circleRGBA.argtypes = [
    ctypes.c_void_p, ctypes.c_int16, ctypes.c_int16, ctypes.c_int16,
    ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8,
]
gfx.filledTrigonRGBA.argtypes = [
    ctypes.c_void_p,
    ctypes.c_int16, ctypes.c_int16,
    ctypes.c_int16, ctypes.c_int16,
    ctypes.c_int16, ctypes.c_int16,
    ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8,
]
gfx.thickLineRGBA.argtypes = [
    ctypes.c_void_p, ctypes.c_int16, ctypes.c_int16,
    ctypes.c_int16, ctypes.c_int16, ctypes.c_uint8,
    ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8,
]


class MetroGFX:
    """Windows 8 Modern UI Graphics Renderer."""

    def __init__(self):
        self.win = None
        self.rend = None
        self.text_cache = collections.OrderedDict()
        self.max_text_cache = 520
        self.img_cache = collections.OrderedDict()
        self.bg_tex_cache = {}  # theme_idx -> cached 720x480 SDL_Texture
        self.wall_tex_cache = {}  # bg_image_path -> pre-scaled 704x496 SDL_Texture (with scrim baked!)
        self.cur_arrow = (None, (0, 0))
        self.fonts = {}
        self._blend_mode = -1
        self._rect_tmp = SDL_Rect(0, 0, 0, 0)
        self.init_sdl()

    def init_sdl(self):
        sdl.SDL_Init(0x00000220)
        ttf.TTF_Init()
        img.IMG_Init(1 | 2 | 8)
        self.win = sdl.SDL_CreateWindow(
            b"MuOS Live Tiles", 0x1FFF0000, 0x1FFF0000, SCREEN_W, SCREEN_H, 0x00000004
        )
        self.rend = sdl.SDL_CreateRenderer(self.win, -1, 0x00000002 | 0x00000004)
        # Scrub all 3 Mali-G31 KMSDRM swapchain buffers clean on startup (zero residual VRAM flicker!)
        sdl.SDL_SetRenderDrawBlendMode(self.rend, 0)
        sdl.SDL_SetRenderDrawColor(self.rend, 0, 0, 0, 255)
        for _ in range(3):
            sdl.SDL_RenderClear(self.rend)
            sdl.SDL_RenderPresent(self.rend)
        sdl.SDL_SetRenderDrawBlendMode(self.rend, 1)
        self._blend_mode = 1
        sdl.SDL_ShowCursor(0)

        f_reg = self._find_font(False)
        f_bold = self._find_font(True)
        self.f_hero   = ttf.TTF_OpenFont(f_reg, 46)   # Iconic Segoe Light-style big temp / clock
        self.f_title  = ttf.TTF_OpenFont(f_reg, 28)   # Iconic "Start" header
        self.f_h1     = ttf.TTF_OpenFont(f_reg, 20)
        self.f_h2     = ttf.TTF_OpenFont(f_bold, 15)
        self.f_body   = ttf.TTF_OpenFont(f_reg, 13)
        self.f_bold   = ttf.TTF_OpenFont(f_bold, 13)
        self.f_small  = ttf.TTF_OpenFont(f_reg, 11)
        self.f_sbold  = ttf.TTF_OpenFont(f_bold, 11)
        self.f_micro  = ttf.TTF_OpenFont(f_reg, 10)
        self.cur_arrow = self._make_cursor(CURSOR_ARROW_MAP)

    def _find_font(self, bold: bool) -> bytes:
        cands = [
            "/usr/share/fonts/liberation/LiberationSans-Bold.ttf" if bold
            else "/usr/share/fonts/liberation/LiberationSans-Regular.ttf",
            "/opt/muos/share/emulator/mreader/resources/fonts/DejaVuSans.ttf",
        ]
        for p in cands:
            if os.path.exists(p):
                return p.encode("utf-8")
        return b"/usr/share/fonts/liberation/LiberationSans-Regular.ttf"

    def _make_cursor(self, bmap: list[str]):
        h, w = len(bmap), len(bmap[0])
        pw, ph = w + 2, h + 2
        buf = bytearray(pw * ph * 4)
        for y, row in enumerate(bmap):
            for x, ch in enumerate(row):
                if ch in ("B", "W"):
                    sx, sy = x + 1, y + 2
                    if 0 <= sx < pw and 0 <= sy < ph:
                        off = (sy * pw + sx) * 4
                        buf[off:off + 4] = bytes((0, 0, 0, 115))
        for y, row in enumerate(bmap):
            for x, ch in enumerate(row):
                if ch == "B":
                    off = (y * pw + x) * 4
                    buf[off:off + 4] = bytes((12, 12, 16, 255))
                elif ch == "W":
                    off = (y * pw + x) * 4
                    buf[off:off + 4] = bytes((255, 255, 255, 255))
        tex = sdl.SDL_CreateTexture(self.rend, SDL_PIXELFORMAT_ABGR8888, 0, pw, ph)
        if tex:
            raw = (ctypes.c_uint8 * len(buf)).from_buffer(buf)
            sdl.SDL_UpdateTexture(tex, None, ctypes.byref(raw), pw * 4)
            sdl.SDL_SetTextureBlendMode(tex, 1)
        return tex, (pw, ph)

    def capture_bmp(self, path: str) -> bool:
        """Capture active framebuffer via /dev/fb0 directly (zero Mali-G31 ReadPixels stall!)."""
        try:
            import sys
            ts_dir = "/mnt/mmc/MUOS/application/Task Switcher"
            if ts_dir not in sys.path:
                sys.path.insert(0, ts_dir)
            from switcher_core.thumbnail import capture_fb0_thumbnail
            return capture_fb0_thumbnail(path)
        except Exception:
            return False

    def shutdown_sdl(self):
        if self.rend:
            # Flush all 3 KMSDRM swapchain buffers to black before releasing DRM master!
            sdl.SDL_SetRenderDrawBlendMode(self.rend, 0)
            sdl.SDL_SetRenderDrawColor(self.rend, 0, 0, 0, 255)
            for _ in range(3):
                sdl.SDL_RenderClear(self.rend)
                sdl.SDL_RenderPresent(self.rend)
        if self.cur_arrow[0]:
            sdl.SDL_DestroyTexture(self.cur_arrow[0])
            self.cur_arrow = (None, (0, 0))
        for tex, _, _ in self.img_cache.values():
            if tex:
                sdl.SDL_DestroyTexture(tex)
        self.img_cache.clear()
        for tex in self.bg_tex_cache.values():
            if tex:
                sdl.SDL_DestroyTexture(tex)
        self.bg_tex_cache.clear()
        for tex in self.wall_tex_cache.values():
            if tex:
                sdl.SDL_DestroyTexture(tex)
        self.wall_tex_cache.clear()
        for tex, _, _ in self.text_cache.values():
            if tex:
                sdl.SDL_DestroyTexture(tex)
        self.text_cache.clear()
        for f in (self.f_hero, self.f_title, self.f_h1, self.f_h2,
                  self.f_body, self.f_bold, self.f_small, self.f_sbold, self.f_micro):
            if f:
                ttf.TTF_CloseFont(f)
        img.IMG_Quit()
        ttf.TTF_Quit()
        if self.rend:
            sdl.SDL_DestroyRenderer(self.rend)
            self.rend = None
        if self.win:
            sdl.SDL_DestroyWindow(self.win)
            self.win = None
        sdl.SDL_Quit()

    # ---- Primitives (with blend-state caching to avoid redundant C/GLES switches) ----
    def _set_blend(self, mode: int):
        if self._blend_mode != mode:
            sdl.SDL_SetRenderDrawBlendMode(self.rend, mode)
            self._blend_mode = mode

    def clear(self, r: int = 0, g: int = 0, b: int = 0):
        self._set_blend(0)
        sdl.SDL_SetRenderDrawColor(self.rend, int(r), int(g), int(b), 255)
        sdl.SDL_RenderClear(self.rend)

    def fill_rect(self, x, y, w, h, rgb, a: int = 255):
        if w <= 0 or h <= 0 or a <= 0:
            return
        aa = 255 if a >= 255 else int(a)
        self._set_blend(1 if aa < 255 else 0)
        sdl.SDL_SetRenderDrawColor(self.rend, int(rgb[0]), int(rgb[1]), int(rgb[2]), aa)
        r = self._rect_tmp
        r.x, r.y, r.w, r.h = int(x), int(y), int(w), int(h)
        sdl.SDL_RenderFillRect(self.rend, ctypes.byref(r))

    def draw_rect(self, x, y, w, h, rgb, a: int = 255, thick: int = 1):
        if w <= 0 or h <= 0 or a <= 0:
            return
        aa = 255 if a >= 255 else int(a)
        self._set_blend(1 if aa < 255 else 0)
        sdl.SDL_SetRenderDrawColor(self.rend, int(rgb[0]), int(rgb[1]), int(rgb[2]), aa)
        r = self._rect_tmp
        ix, iy, iw, ih = int(x), int(y), int(w), int(h)
        for t in range(thick):
            r.x, r.y, r.w, r.h = ix + t, iy + t, iw - t * 2, ih - t * 2
            sdl.SDL_RenderDrawRect(self.rend, ctypes.byref(r))

    def draw_line(self, x1, y1, x2, y2, rgb, a: int = 255, thick: int = 1):
        aa = 255 if a >= 255 else (0 if a <= 0 else int(a))
        if aa <= 0:
            return
        if thick > 1:
            gfx.thickLineRGBA(self.rend, int(x1), int(y1), int(x2), int(y2), int(thick),
                              int(rgb[0]), int(rgb[1]), int(rgb[2]), aa)
            self._blend_mode = -1  # SDL2_gfx mutates internal blend state
        else:
            self._set_blend(1 if aa < 255 else 0)
            sdl.SDL_SetRenderDrawColor(self.rend, int(rgb[0]), int(rgb[1]), int(rgb[2]), aa)
            sdl.SDL_RenderDrawLine(self.rend, int(x1), int(y1), int(x2), int(y2))

    def fill_circle(self, cx, cy, r, rgb, a: int = 255):
        if r <= 0 or a <= 0:
            return
        gfx.filledCircleRGBA(self.rend, int(cx), int(cy), int(r),
                             int(rgb[0]), int(rgb[1]), int(rgb[2]), min(255, int(a)))
        self._blend_mode = -1

    def draw_circle(self, cx, cy, r, rgb, a: int = 255):
        if r <= 0 or a <= 0:
            return
        gfx.circleRGBA(self.rend, int(cx), int(cy), int(r),
                       int(rgb[0]), int(rgb[1]), int(rgb[2]), min(255, int(a)))
        self._blend_mode = -1

    def fill_tri(self, x1, y1, x2, y2, x3, y3, rgb, a: int = 255):
        gfx.filledTrigonRGBA(self.rend, int(x1), int(y1), int(x2), int(y2), int(x3), int(y3),
                             int(rgb[0]), int(rgb[1]), int(rgb[2]), min(255, int(a)))
        self._blend_mode = -1

    def fill_quad(self, x0, y0, x1, y1, x2, y2, x3, y3, rgb, a: int = 255):
        """Fast 2-triangle quad draw for 3D voxel faces (single Python call!)."""
        r, gr, b, aa = int(rgb[0]), int(rgb[1]), int(rgb[2]), min(255, int(a))
        ix0, iy0, ix1, iy1 = int(x0), int(y0), int(x1), int(y1)
        ix2, iy2, ix3, iy3 = int(x2), int(y2), int(x3), int(y3)
        fn = gfx.filledTrigonRGBA
        rend = self.rend
        fn(rend, ix0, iy0, ix1, iy1, ix2, iy2, r, gr, b, aa)
        fn(rend, ix0, iy0, ix2, iy2, ix3, iy3, r, gr, b, aa)
        self._blend_mode = -1

    def capture_to_texture(self, draw_fn):
        """Render a frame once into a cached 640x480 SDL_Texture (used by Bubbles screensaver!)."""
        tex = sdl.SDL_CreateTexture(self.rend, SDL_PIXELFORMAT_ABGR8888, 2, SCREEN_W, SCREEN_H)
        if not tex:
            return None
        if sdl.SDL_SetRenderTarget(self.rend, tex) != 0:
            sdl.SDL_DestroyTexture(tex)
            return None
        self.clear(0, 0, 0)
        draw_fn(self)
        sdl.SDL_SetRenderTarget(self.rend, None)
        sdl.SDL_SetTextureBlendMode(tex, 0)
        self._blend_mode = -1
        return tex

    def set_clip(self, rect_tuple):
        if rect_tuple is None:
            sdl.SDL_RenderSetClipRect(self.rend, None)
        else:
            r = SDL_Rect(int(rect_tuple[0]), int(rect_tuple[1]), max(0, int(rect_tuple[2])), max(0, int(rect_tuple[3])))
            sdl.SDL_RenderSetClipRect(self.rend, ctypes.byref(r))

    def fill_vgrad(self, x, y, w, h, top_rgb, bot_rgb, steps: int = 24):
        sh = max(1, h // steps)
        for i in range(steps):
            t = i / max(1, steps - 1)
            c = (
                int(lerp(top_rgb[0], bot_rgb[0], t)),
                int(lerp(top_rgb[1], bot_rgb[1], t)),
                int(lerp(top_rgb[2], bot_rgb[2], t)),
            )
            ry = y + i * sh
            rh = (y + h - ry) if i == steps - 1 else sh + 1
            self.fill_rect(x, ry, w, rh, c)

    # ---- Image Loading & Cover-Crop Blit (for Photos Live Tile & App) ----
    def load_image(self, path: str):
        if not path or not os.path.isfile(path):
            return None
        if path in self.img_cache:
            self.img_cache.move_to_end(path)
            return self.img_cache[path]
        tex = img.IMG_LoadTexture(self.rend, path.encode("utf-8", "ignore"))
        if not tex:
            self.img_cache[path] = (None, 0, 0)
            return None
        w, h = ctypes.c_int(0), ctypes.c_int(0)
        sdl.SDL_QueryTexture(tex, None, None, ctypes.byref(w), ctypes.byref(h))
        val = (tex, w.value, h.value)
        self.img_cache[path] = val
        while len(self.img_cache) > 24:
            _, (ot, _, _) = self.img_cache.popitem(last=False)
            if ot:
                sdl.SDL_DestroyTexture(ot)
        return val

    def blit_image_cover(self, path: str, x, y, w, h, alpha: int = 255) -> bool:
        it = self.load_image(path)
        if not it or not it[0] or it[1] <= 0 or it[2] <= 0:
            return False
        tex, iw, ih = it
        sc = max(w / iw, h / ih)
        dw, dh = int(iw * sc), int(ih * sc)
        dst = SDL_Rect(int(x + (w - dw) // 2), int(y + (h - dh) // 2), dw, dh)
        sdl.SDL_SetTextureAlphaMod(tex, max(0, min(255, int(alpha))))
        sdl.SDL_RenderCopy(self.rend, tex, None, ctypes.byref(dst))
        sdl.SDL_SetTextureAlphaMod(tex, 255)
        return True

    # ---- Text & Word Wrap ----
    def measure_text(self, text: str, font) -> tuple[int, int]:
        if not text:
            return (0, 12)
        w, h = ctypes.c_int(0), ctypes.c_int(0)
        ttf.TTF_SizeUTF8(font, text.encode("utf-8", "ignore"), ctypes.byref(w), ctypes.byref(h))
        return w.value, h.value

    def truncate(self, text: str, font, max_w: int) -> str:
        if not text or max_w <= 6:
            return ""
        if self.measure_text(text, font)[0] <= max_w:
            return text
        lo, hi = 0, len(text)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self.measure_text(text[:mid] + "...", font)[0] <= max_w:
                lo = mid
            else:
                hi = mid - 1
        return (text[:lo] + "...") if lo > 0 else ""

    def wrap_text(self, text: str, font, max_w: int, max_lines: int = 4) -> list[str]:
        if not text or max_w <= 20:
            return []
        words = text.split()
        lines, cur = [], ""
        for wd in words:
            cand = (cur + " " + wd).strip() if cur else wd
            if self.measure_text(cand, font)[0] <= max_w:
                cur = cand
            else:
                if cur:
                    lines.append(cur)
                    if len(lines) >= max_lines:
                        lines[-1] = self.truncate(lines[-1] + " " + wd, font, max_w)
                        return lines
                cur = wd
        if cur and len(lines) < max_lines:
            lines.append(self.truncate(cur, font, max_w))
        return lines

    def _get_text(self, text: str, font, rgb: tuple):
        key = (text, int(font), rgb)
        hit = self.text_cache.get(key)
        if hit:
            self.text_cache.move_to_end(key)
            return hit
        surf = ttf.TTF_RenderUTF8_Blended(font, text.encode("utf-8", "ignore"), SDL_Color(rgb[0], rgb[1], rgb[2], 255))
        if not surf:
            return None
        tex = sdl.SDL_CreateTextureFromSurface(self.rend, surf)
        sdl.SDL_FreeSurface(surf)
        if not tex:
            return None
        w, h = ctypes.c_int(0), ctypes.c_int(0)
        sdl.SDL_QueryTexture(tex, None, None, ctypes.byref(w), ctypes.byref(h))
        val = (tex, w.value, h.value)
        self.text_cache[key] = val
        while len(self.text_cache) > self.max_text_cache:
            _, (ot, _, _) = self.text_cache.popitem(last=False)
            sdl.SDL_DestroyTexture(ot)
        return val

    def draw_text(self, text: str, x, y, font, rgb=(255, 255, 255),
                  align: str = "left", max_w: int = 0, alpha: int = 255) -> int:
        if not text or alpha <= 0:
            return 0
        if max_w > 0:
            text = self.truncate(text, font, max_w)
            if not text:
                return 0
        t = self._get_text(text, font, rgb)
        if not t:
            return 0
        tex, tw, th = t
        dx, dy = int(x), int(y)
        if align == "right":
            dx -= tw
        elif align == "center":
            dx -= tw // 2
        elif align == "center_both":
            dx -= tw // 2
            dy -= th // 2
        if alpha < 255:
            sdl.SDL_SetTextureAlphaMod(tex, max(0, min(255, int(alpha))))
        dst = SDL_Rect(dx, dy, tw, th)
        sdl.SDL_RenderCopy(self.rend, tex, None, ctypes.byref(dst))
        if alpha < 255:
            sdl.SDL_SetTextureAlphaMod(tex, 255)
        return tw

    def _get_theme_bg_tex(self, theme_idx: int):
        idx = theme_idx % len(WIN8_THEMES)
        if idx in self.bg_tex_cache:
            return self.bg_tex_cache[idx]
        bw, bh = SCREEN_W + 80, SCREEN_H
        tex = sdl.SDL_CreateTexture(self.rend, SDL_PIXELFORMAT_ABGR8888, 2, bw, bh)  # TARGET
        if not tex:
            self.bg_tex_cache[idx] = None
            return None
        if sdl.SDL_SetRenderTarget(self.rend, tex) != 0:
            sdl.SDL_DestroyTexture(tex)
            self.bg_tex_cache[idx] = None
            return None
        _, c_dark, c_mid, c_rib = WIN8_THEMES[idx]
        self.clear(c_dark[0], c_dark[1], c_dark[2])
        self.fill_vgrad(0, 0, bw, bh, c_dark, c_mid, steps=24)
        for band in range(3):
            by = 75 + band * 135
            for seg in range(-1, 6):
                sx = seg * 170 + band * 55
                self.fill_tri(sx, by + 60, sx + 95, by - 25, sx + 190, by + 60, c_rib, 26 + band * 8)
                self.draw_line(sx, by + 60, sx + 95, by - 25, (255, 255, 255), 16, thick=2)
        sdl.SDL_SetRenderTarget(self.rend, None)
        sdl.SDL_SetRenderDrawBlendMode(self.rend, 1)
        self._blend_mode = -1
        self.bg_tex_cache[idx] = tex
        return tex

    def _get_wallpaper_tex(self, bg_image: str):
        """Pre-downscale high-res custom wallpaper ONCE into a 704x496 GPU texture with scrim baked!
        Eliminates 2048x1280 per-frame texture bandwidth & keeps Allwinner H700 cool!"""
        if bg_image in self.wall_tex_cache:
            return self.wall_tex_cache[bg_image]
        if not bg_image or not os.path.isfile(bg_image):
            return None
        ww, wh = SCREEN_W + 64, SCREEN_H + 16
        src = img.IMG_LoadTexture(self.rend, bg_image.encode("utf-8", "ignore"))
        if not src:
            self.wall_tex_cache[bg_image] = None
            return None
        iw, ih = ctypes.c_int(0), ctypes.c_int(0)
        sdl.SDL_QueryTexture(src, None, None, ctypes.byref(iw), ctypes.byref(ih))
        if iw.value <= 0 or ih.value <= 0:
            sdl.SDL_DestroyTexture(src)
            self.wall_tex_cache[bg_image] = None
            return None
        tex = sdl.SDL_CreateTexture(self.rend, SDL_PIXELFORMAT_ABGR8888, 2, ww, wh)
        if not tex or sdl.SDL_SetRenderTarget(self.rend, tex) != 0:
            if tex:
                sdl.SDL_DestroyTexture(tex)
            sdl.SDL_DestroyTexture(src)
            self.wall_tex_cache[bg_image] = None
            return None
        self.clear(0, 0, 0)
        sc = max(ww / iw.value, wh / ih.value)
        dw, dh = int(iw.value * sc), int(ih.value * sc)
        dst = SDL_Rect((ww - dw) // 2, (wh - dh) // 2, dw, dh)
        sdl.SDL_RenderCopy(self.rend, src, None, ctypes.byref(dst))
        self.fill_rect(0, 0, ww, wh, (8, 12, 22), 68)
        sdl.SDL_SetRenderTarget(self.rend, None)
        sdl.SDL_DestroyTexture(src)  # Free multi-MB full-res source texture immediately!
        sdl.SDL_SetTextureBlendMode(tex, 0)
        self._blend_mode = -1
        # Keep only latest 2 wallpapers cached in VRAM
        while len(self.wall_tex_cache) >= 2:
            old_k = next(iter(self.wall_tex_cache))
            old_t = self.wall_tex_cache.pop(old_k)
            if old_t:
                sdl.SDL_DestroyTexture(old_t)
        self.wall_tex_cache[bg_image] = tex
        return tex

    # ---- Pre-Rendered Windows 8 Start Screen Background (1 GPU Blit — Cool & Flicker-Free!) ----
    def draw_start_bg(self, theme_idx: int, scroll_x: float, anim_t: float, bg_image: str = ""):
        if bg_image and os.path.isfile(bg_image):
            wtex = self._get_wallpaper_tex(bg_image)
            if wtex:
                px = max(0, min(56, int(scroll_x * 0.08)))
                r = self._rect_tmp
                r.x, r.y, r.w, r.h = -px, -8, SCREEN_W + 64, SCREEN_H + 16
                sdl.SDL_RenderCopy(self.rend, wtex, None, ctypes.byref(r))
                return
        tex = self._get_theme_bg_tex(theme_idx)
        if tex:
            px = max(0, min(78, int(scroll_x * 0.12)))
            dst = SDL_Rect(-px, 0, SCREEN_W + 80, SCREEN_H)
            sdl.SDL_RenderCopy(self.rend, tex, None, ctypes.byref(dst))
        else:
            _, c_dark, c_mid, _ = WIN8_THEMES[theme_idx % len(WIN8_THEMES)]
            self.fill_vgrad(0, 0, SCREEN_W, SCREEN_H, c_dark, c_mid, steps=18)

    # ---- Crisp Flat Metro Vector Icons ----
    def draw_weather_icon(self, kind: str, cx: int, cy: int, sz: int, anim_t: float = 0.0, alpha: int = 255):
        r = max(6, sz // 3)
        if kind in ("sun", "partly"):
            sx = cx - (r // 2 if kind == "partly" else 0)
            sy = cy - (r // 3 if kind == "partly" else 0)
            self.fill_circle(sx, sy, int(r * 0.72), (255, 224, 72), alpha)
            # Gentle rotating Metro sun rays!
            for i in range(8):
                ang = i * (math.pi / 4.0) + anim_t * 0.45
                x1 = sx + math.cos(ang) * (r * 0.95)
                y1 = sy + math.sin(ang) * (r * 0.95)
                x2 = sx + math.cos(ang) * (r * 1.32)
                y2 = sy + math.sin(ang) * (r * 1.32)
                self.draw_line(x1, y1, x2, y2, (255, 232, 110), alpha, thick=2)
        if kind in ("partly", "cloud", "rain", "storm", "snow"):
            drift = int(math.sin(anim_t * 1.1) * 2.0)
            bx = cx + drift + (r // 4 if kind == "partly" else 0)
            by = cy + (r // 5 if kind == "partly" else 0)
            ccol = (220, 230, 245) if kind == "storm" else (255, 255, 255)
            self.fill_circle(bx - int(r * 0.55), by + int(r * 0.12), int(r * 0.55), ccol, alpha)
            self.fill_circle(bx, by - int(r * 0.22), int(r * 0.72), ccol, alpha)
            self.fill_circle(bx + int(r * 0.62), by + int(r * 0.14), int(r * 0.50), ccol, alpha)
            self.fill_rect(bx - int(r * 0.62), by + int(r * 0.12), int(r * 1.28), int(r * 0.52), ccol, alpha)
        if kind == "rain":
            for i in (-1, 0, 1):
                drop = int(((anim_t * 28.0 + i * 7) % 10))
                rx = cx + i * int(r * 0.55)
                ry = cy + int(r * 0.72) + drop // 2
                self.draw_line(rx, ry, rx - 3, ry + 6, (140, 224, 255), alpha, thick=2)
        elif kind == "storm":
            self.fill_tri(cx + 2, cy + int(r * 0.5), cx - 6, cy + int(r * 1.1), cx + 1, cy + int(r * 1.05), (255, 230, 64), alpha)
            self.fill_tri(cx + 3, cy + int(r * 0.95), cx - 4, cy + int(r * 1.55), cx + 6, cy + int(r * 1.0), (255, 230, 64), alpha)
        elif kind == "snow":
            for i in (-1, 0, 1):
                self.fill_circle(cx + i * int(r * 0.55), cy + int(r * 0.95) + int((anim_t * 14 + i * 4) % 6), 2, (255, 255, 255), alpha)

    def draw_metro_icon(self, kind: str, cx: int, cy: int, sz: int, anim_t: float = 0.0, alpha: int = 255):
        w = (255, 255, 255)
        r = max(8, sz // 2)
        if kind in ("sun", "partly", "cloud", "rain", "storm", "snow", "weather"):
            self.draw_weather_icon("partly" if kind == "weather" else kind, cx, cy, sz, anim_t, alpha)
        elif kind == "news":
            self.draw_rect(cx - r, cy - int(r * 0.8), r * 2, int(r * 1.6), w, alpha, thick=2)
            self.fill_rect(cx - r + 4, cy - int(r * 0.5), int(r * 0.8), int(r * 0.65), w, alpha)
            for ly in (-3, 2, 7):
                self.fill_rect(cx + 2, cy + ly, r - 6, 2, w, alpha)
            self.fill_rect(cx - r + 4, cy + int(r * 0.35), r * 2 - 8, 2, w, alpha)
        elif kind == "photos":
            self.draw_rect(cx - r, cy - int(r * 0.78), r * 2, int(r * 1.56), w, alpha, thick=2)
            self.fill_circle(cx - r // 2, cy - r // 3, max(2, r // 5), w, alpha)
            self.fill_tri(cx - r + 3, cy + int(r * 0.65), cx - r // 5, cy - 2, cx + r // 3, cy + int(r * 0.65), w, alpha)
            self.fill_tri(cx, cy + int(r * 0.65), cx + r // 2, cy + 2, cx + r - 3, cy + int(r * 0.65), (225, 235, 255), alpha)
        elif kind == "clock":
            self.draw_circle(cx, cy, r, w, alpha)
            self.draw_circle(cx, cy, r - 1, w, alpha)
            self.draw_line(cx, cy, cx, cy - int(r * 0.65), w, alpha, thick=2)
            self.draw_line(cx, cy, cx + int(r * 0.5), cy + int(r * 0.25), w, alpha, thick=2)
        elif kind == "calc":
            self.draw_rect(cx - int(r * 0.75), cy - r, int(r * 1.5), r * 2, w, alpha, thick=2)
            self.fill_rect(cx - int(r * 0.5), cy - r + 4, int(r * 1.0), int(r * 0.45), w, alpha)
            for ry in range(2):
                for rx in range(3):
                    self.fill_rect(cx - int(r * 0.5) + rx * int(r * 0.36), cy + ry * int(r * 0.4),
                                   max(3, r // 4), max(3, r // 4), w, alpha)
        elif kind == "monitor":
            self.draw_rect(cx - r, cy - int(r * 0.75), r * 2, int(r * 1.5), w, alpha, thick=2)
            # Live pulse line
            pts = [(-0.8, 0.2), (-0.35, 0.2), (-0.1, -0.45), (0.15, 0.45), (0.4, -0.1), (0.8, -0.1)]
            for i in range(len(pts) - 1):
                self.draw_line(cx + pts[i][0] * r, cy + pts[i][1] * r,
                               cx + pts[i + 1][0] * r, cy + pts[i + 1][1] * r, w, alpha, thick=2)
        elif kind == "settings":
            self.draw_circle(cx, cy, int(r * 0.68), w, alpha)
            self.draw_circle(cx, cy, int(r * 0.34), w, alpha)
            for i in range(8):
                ang = i * math.pi / 4.0 + anim_t * 0.2
                self.draw_line(cx + math.cos(ang) * r * 0.65, cy + math.sin(ang) * r * 0.65,
                               cx + math.cos(ang) * r * 1.02, cy + math.sin(ang) * r * 1.02, w, alpha, thick=3)
        elif kind == "allapps":
            for ry in range(2):
                for rx in range(2):
                    self.fill_rect(cx - r + rx * (r + 2), cy - r + ry * (r + 2), r - 2, r - 2, w, alpha)
        elif kind == "music":
            self.draw_line(cx - r // 3, cy + r // 2, cx - r // 3, cy - int(r * 0.7), w, alpha, thick=2)
            self.draw_line(cx + r // 2, cy + r // 3, cx + r // 2, cy - int(r * 0.85), w, alpha, thick=2)
            self.draw_line(cx - r // 3, cy - int(r * 0.7), cx + r // 2, cy - int(r * 0.85), w, alpha, thick=3)
            self.fill_circle(cx - r // 2, cy + r // 2, max(3, r // 3), w, alpha)
            self.fill_circle(cx + r // 3, cy + r // 3, max(3, r // 3), w, alpha)
        elif kind == "dingux":
            # Crisp Metro Folder icon
            self.fill_rect(cx - r, cy - int(r * 0.7), int(r * 0.8), int(r * 0.35), w, alpha)
            self.draw_rect(cx - r, cy - int(r * 0.45), r * 2, int(r * 1.25), w, alpha, thick=2)
        elif kind == "games":
            # Crisp MuBox/Metro Gamepad icon
            self.draw_rect(cx - r, cy - int(r * 0.55), r * 2, int(r * 1.1), w, alpha, thick=2)
            # D-pad on left
            self.fill_rect(cx - int(r * 0.72), cy - 2, int(r * 0.48), 4, w, alpha)
            self.fill_rect(cx - int(r * 0.54), cy - int(r * 0.28), 4, int(r * 0.56), w, alpha)
            # Face buttons on right
            br = max(2, r // 6)
            self.fill_circle(cx + int(r * 0.45), cy - int(r * 0.16), br, w, alpha)
            self.fill_circle(cx + int(r * 0.65), cy + int(r * 0.08), br, w, alpha)
            self.fill_circle(cx + int(r * 0.25), cy + int(r * 0.08), br, w, alpha)
        elif kind == "muos":
            # Crisp Handheld Console icon
            self.draw_rect(cx - r, cy - int(r * 0.6), r * 2, int(r * 1.2), w, alpha, thick=2)
            self.fill_rect(cx - int(r * 0.48), cy - int(r * 0.38), int(r * 0.96), int(r * 0.76), w, alpha)
            self.fill_circle(cx - int(r * 0.72), cy, max(2, r // 7), w, alpha)
            self.fill_circle(cx + int(r * 0.72), cy, max(2, r // 7), w, alpha)
        elif kind == "power":
            # Crisp Windows 8 Power icon
            self.draw_circle(cx, cy + 2, int(r * 0.72), w, alpha)
            self.draw_circle(cx, cy + 2, int(r * 0.72) - 1, w, alpha)
            self.draw_line(cx, cy - int(r * 0.85), cx, cy + int(r * 0.12), w, alpha, thick=3)
        elif kind == "reboot":
            # Crisp Metro Restart icon
            self.draw_circle(cx, cy, int(r * 0.72), w, alpha)
            self.draw_circle(cx, cy, int(r * 0.72) - 1, w, alpha)
            self.fill_tri(cx + int(r * 0.4), cy - int(r * 0.85), cx + int(r * 0.95), cy - int(r * 0.42),
                          cx + int(r * 0.35), cy - int(r * 0.28), w, alpha)
        elif kind == "taskmgr":
            # Iconic Windows 8 Task Manager grid + waveform glyph
            self.draw_rect(cx - r, cy - int(r * 0.78), r * 2, int(r * 1.56), w, alpha, thick=2)
            # Top mini header bar
            self.fill_rect(cx - r + 2, cy - int(r * 0.78) + 2, r * 2 - 4, max(3, r // 3), w, int(alpha * 0.55))
            # Heat-map columns / live bars inside
            bw = max(3, (r * 2 - 12) // 4)
            for bi, bh_f in enumerate((0.45, 0.85, 0.62, 0.95)):
                bx = cx - r + 5 + bi * (bw + 2)
                bh = max(3, int(r * 0.85 * bh_f))
                self.fill_rect(bx, cy + int(r * 0.62) - bh, bw, bh, w, alpha)
        else:
            # Crisp Windows 8 4-pane Metro tile logo / app glyph
            g = max(2, r // 6)
            s = r - g
            self.fill_rect(cx - r, cy - r, s, s, w, alpha)
            self.fill_rect(cx + g, cy - r, s, s, w, alpha)
            self.fill_rect(cx - r, cy + g, s, s, w, alpha)
            self.fill_rect(cx + g, cy + g, s, s, w, alpha)

    def draw_cursor(self, mx: int, my: int, slow: bool = False):
        if slow:
            self.draw_circle(mx, my, 10, (255, 200, 64), 230)
            self.draw_circle(mx, my, 11, (96, 205, 255), 140)
            bx = min(SCREEN_W - 42, mx + 14)
            by = min(SCREEN_H - 18, my + 16)
            self.fill_rect(bx, by, 38, 15, (20, 20, 28), 235)
            self.draw_rect(bx, by, 38, 15, (255, 200, 64), 230)
            self.draw_text("SLOW", bx + 19, by + 7, self.f_sbold, (255, 200, 64), align="center_both")
        tex, (cw, ch) = self.cur_arrow
        if tex:
            dst = SDL_Rect(mx, my, cw, ch)
            sdl.SDL_RenderCopy(self.rend, tex, None, ctypes.byref(dst))

    def present(self):
        sdl.SDL_RenderPresent(self.rend)
