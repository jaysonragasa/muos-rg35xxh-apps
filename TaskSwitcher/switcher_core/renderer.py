#!/usr/bin/env python3
"""Optimized SDL2 / TTF Renderer for Task Switcher (Blend Caching, Zero-Alloc Rects, LRU Text & Thumbnails)."""

from collections import OrderedDict
import ctypes
import os

from switcher_core.constants import SCREEN_H, SCREEN_W

sdl = ctypes.CDLL("libSDL2-2.0.so.0")
ttf = ctypes.CDLL("libSDL2_ttf-2.0.so.0")


class SDL_Rect(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int), ("y", ctypes.c_int), ("w", ctypes.c_int), ("h", ctypes.c_int)]


class SDL_Color(ctypes.Structure):
    _fields_ = [("r", ctypes.c_uint8), ("g", ctypes.c_uint8), ("b", ctypes.c_uint8), ("a", ctypes.c_uint8)]


class SDL_Event(ctypes.Structure):
    _fields_ = [("raw", ctypes.c_uint8 * 64)]


class SDL_Surface(ctypes.Structure):
    _fields_ = [
        ("flags", ctypes.c_uint32), ("format", ctypes.c_void_p),
        ("w", ctypes.c_int), ("h", ctypes.c_int), ("pitch", ctypes.c_int),
        ("pixels", ctypes.c_void_p), ("userdata", ctypes.c_void_p),
        ("locked", ctypes.c_int), ("list_blitmap", ctypes.c_void_p),
        ("clip_rect", SDL_Rect), ("map", ctypes.c_void_p), ("refcount", ctypes.c_int),
    ]


# SDL2 bindings
sdl.SDL_Init.argtypes = [ctypes.c_uint32]
sdl.SDL_Init.restype = ctypes.c_int
sdl.SDL_Quit.restype = None
sdl.SDL_CreateWindow.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint32]
sdl.SDL_CreateWindow.restype = ctypes.c_void_p
sdl.SDL_DestroyWindow.argtypes = [ctypes.c_void_p]
sdl.SDL_CreateRenderer.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32]
sdl.SDL_CreateRenderer.restype = ctypes.c_void_p
sdl.SDL_DestroyRenderer.argtypes = [ctypes.c_void_p]
sdl.SDL_SetRenderDrawBlendMode.argtypes = [ctypes.c_void_p, ctypes.c_int]
sdl.SDL_SetRenderDrawColor.argtypes = [ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8]
sdl.SDL_RenderClear.argtypes = [ctypes.c_void_p]
sdl.SDL_RenderFillRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(SDL_Rect)]
sdl.SDL_RenderDrawRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(SDL_Rect)]
sdl.SDL_RenderDrawLine.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
sdl.SDL_RenderCopy.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(SDL_Rect), ctypes.POINTER(SDL_Rect)]
sdl.SDL_RenderPresent.argtypes = [ctypes.c_void_p]
sdl.SDL_RenderSetClipRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(SDL_Rect)]
sdl.SDL_CreateTextureFromSurface.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
sdl.SDL_CreateTextureFromSurface.restype = ctypes.c_void_p
sdl.SDL_DestroyTexture.argtypes = [ctypes.c_void_p]
sdl.SDL_FreeSurface.argtypes = [ctypes.c_void_p]
sdl.SDL_RWFromFile.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
sdl.SDL_RWFromFile.restype = ctypes.c_void_p
sdl.SDL_LoadBMP_RW.argtypes = [ctypes.c_void_p, ctypes.c_int]
sdl.SDL_LoadBMP_RW.restype = ctypes.c_void_p
sdl.SDL_ShowCursor.argtypes = [ctypes.c_int]
sdl.SDL_PollEvent.argtypes = [ctypes.c_void_p]
sdl.SDL_PollEvent.restype = ctypes.c_int
sdl.SDL_NumJoysticks.restype = ctypes.c_int
sdl.SDL_JoystickOpen.argtypes = [ctypes.c_int]
sdl.SDL_JoystickOpen.restype = ctypes.c_void_p
sdl.SDL_JoystickClose.argtypes = [ctypes.c_void_p]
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
ttf.TTF_SizeUTF8.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int)]

FONT_BOLD = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/liberation/LiberationSans-Bold.ttf",
]
FONT_REG = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/liberation/LiberationSans-Regular.ttf",
]


def _pick_font(cands: list[str]) -> bytes:
    for p in cands:
        if os.path.isfile(p):
            return p.encode("utf-8")
    return cands[-1].encode("utf-8")


class SwitcherRenderer:
    """Zero-allocation SDL2 renderer with blend state cache, text LRU, and BMP thumbnail cache."""

    def __init__(self):
        sdl.SDL_Init(0x20 | 0x200)
        ttf.TTF_Init()
        self.win = sdl.SDL_CreateWindow(
            b"Task Switcher", 0x1FFF0000, 0x1FFF0000, SCREEN_W, SCREEN_H, 0x00000004
        )
        self.rend = sdl.SDL_CreateRenderer(self.win, -1, 0x00000002 | 0x00000004)
        # Scrub all 3 Mali-G31 KMSDRM swapchain buffers clean on startup
        sdl.SDL_SetRenderDrawBlendMode(self.rend, 0)
        sdl.SDL_SetRenderDrawColor(self.rend, 0, 0, 0, 255)
        for _ in range(3):
            sdl.SDL_RenderClear(self.rend)
            sdl.SDL_RenderPresent(self.rend)
        sdl.SDL_ShowCursor(0)

        fb, fr = _pick_font(FONT_BOLD), _pick_font(FONT_REG)
        self.f_h1 = ttf.TTF_OpenFont(fb, 20)
        self.f_h2 = ttf.TTF_OpenFont(fb, 16)
        self.f_body = ttf.TTF_OpenFont(fr, 13)
        self.f_bold = ttf.TTF_OpenFont(fb, 13)
        self.f_micro = ttf.TTF_OpenFont(fb, 11)
        self.f_icon = ttf.TTF_OpenFont(fb, 34)
        self._fonts = [self.f_h1, self.f_h2, self.f_body, self.f_bold, self.f_micro, self.f_icon]

        # Reusable ctypes structs (zero per-primitive allocations!)
        self._rect = SDL_Rect()
        self._clip = SDL_Rect()
        self._mw = ctypes.c_int()
        self._mh = ctypes.c_int()
        self._blend_state = -1

        self._text_cache: OrderedDict[tuple, tuple[int, int, int]] = OrderedDict()
        self._measure_cache: dict[tuple[int, str], tuple[int, int]] = {}
        self._thumb_cache: dict[str, tuple[int, int, int] | None] = {}

    def _set_blend(self, mode: int):
        if self._blend_state != mode:
            sdl.SDL_SetRenderDrawBlendMode(self.rend, mode)
            self._blend_state = mode

    def clear(self, rgb: tuple[int, int, int]):
        self._set_blend(0)
        sdl.SDL_SetRenderDrawColor(self.rend, rgb[0], rgb[1], rgb[2], 255)
        sdl.SDL_RenderClear(self.rend)

    def fill_rect(self, x: int, y: int, w: int, h: int, color: tuple):
        if w <= 0 or h <= 0:
            return
        a = color[3] if len(color) > 3 else 255
        self._set_blend(1 if a < 255 else 0)
        sdl.SDL_SetRenderDrawColor(self.rend, color[0], color[1], color[2], a)
        r = self._rect
        r.x, r.y, r.w, r.h = int(x), int(y), int(w), int(h)
        sdl.SDL_RenderFillRect(self.rend, ctypes.byref(r))

    def draw_rect(self, x: int, y: int, w: int, h: int, color: tuple, thickness: int = 1):
        if w <= 0 or h <= 0:
            return
        a = color[3] if len(color) > 3 else 255
        self._set_blend(1 if a < 255 else 0)
        sdl.SDL_SetRenderDrawColor(self.rend, color[0], color[1], color[2], a)
        r = self._rect
        for i in range(thickness):
            r.x, r.y, r.w, r.h = int(x + i), int(y + i), int(w - i * 2), int(h - i * 2)
            sdl.SDL_RenderDrawRect(self.rend, ctypes.byref(r))

    def set_clip(self, x: int | None, y: int = 0, w: int = 0, h: int = 0):
        if x is None:
            sdl.SDL_RenderSetClipRect(self.rend, None)
        else:
            c = self._clip
            c.x, c.y, c.w, c.h = int(x), int(y), int(w), int(h)
            sdl.SDL_RenderSetClipRect(self.rend, ctypes.byref(c))

    def measure_text(self, font, text: str) -> tuple[int, int]:
        if not text or not font:
            return 0, 0
        key = (font, text)
        hit = self._measure_cache.get(key)
        if hit is not None:
            return hit
        ttf.TTF_SizeUTF8(font, text.encode("utf-8", "ignore"), ctypes.byref(self._mw), ctypes.byref(self._mh))
        res = (self._mw.value, self._mh.value)
        if len(self._measure_cache) > 512:
            self._measure_cache.clear()
        self._measure_cache[key] = res
        return res

    def truncate(self, font, text: str, max_w: int) -> str:
        if not text:
            return ""
        w, _ = self.measure_text(font, text)
        if w <= max_w:
            return text
        lo, hi = 0, len(text)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            mw, _ = self.measure_text(font, text[:mid] + "...")
            if mw <= max_w:
                lo = mid
            else:
                hi = mid - 1
        return text[:lo] + "..." if lo > 0 else "..."

    def draw_text(self, text: str, x: int, y: int, font, color: tuple, align: str = "left", max_w: int = 0):
        if not text or not font:
            return 0
        if max_w > 0:
            text = self.truncate(font, text, max_w)
        key = (font, text, color[0], color[1], color[2])
        entry = self._text_cache.get(key)
        if entry is None:
            sc = SDL_Color(color[0], color[1], color[2], 255)
            surf = ttf.TTF_RenderUTF8_Blended(font, text.encode("utf-8", "ignore"), sc)
            if not surf:
                return 0
            sv = ctypes.cast(surf, ctypes.POINTER(SDL_Surface)).contents
            w, h = sv.w, sv.h
            tex = sdl.SDL_CreateTextureFromSurface(self.rend, surf)
            sdl.SDL_FreeSurface(surf)
            if not tex:
                return 0
            entry = (tex, w, h)
            self._text_cache[key] = entry
            if len(self._text_cache) > 280:
                _, (old_tex, _, _) = self._text_cache.popitem(last=False)
                sdl.SDL_DestroyTexture(old_tex)
        else:
            self._text_cache.move_to_end(key)

        tex, w, h = entry
        dx = int(x - w // 2) if align == "center" else (int(x - w) if align == "right" else int(x))
        r = self._rect
        r.x, r.y, r.w, r.h = dx, int(y), w, h
        sdl.SDL_RenderCopy(self.rend, tex, None, ctypes.byref(r))
        return w

    def draw_thumbnail(self, path: str, x: int, y: int, w: int, h: int) -> bool:
        """Render a cached BMP screenshot thumbnail if present on disk."""
        if not path or not os.path.isfile(path):
            return False
        if path not in self._thumb_cache:
            rw = sdl.SDL_RWFromFile(path.encode("utf-8"), b"rb")
            if not rw:
                self._thumb_cache[path] = None
                return False
            surf = sdl.SDL_LoadBMP_RW(rw, 1)
            if not surf:
                self._thumb_cache[path] = None
                return False
            sv = ctypes.cast(surf, ctypes.POINTER(SDL_Surface)).contents
            tw, th = sv.w, sv.h
            tex = sdl.SDL_CreateTextureFromSurface(self.rend, surf)
            sdl.SDL_FreeSurface(surf)
            self._thumb_cache[path] = (tex, tw, th) if tex else None
        ent = self._thumb_cache.get(path)
        if not ent:
            return False
        tex, _, _ = ent
        r = self._rect
        r.x, r.y, r.w, r.h = int(x), int(y), int(w), int(h)
        sdl.SDL_RenderCopy(self.rend, tex, None, ctypes.byref(r))
        return True

    def present(self):
        sdl.SDL_RenderPresent(self.rend)

    def shutdown(self):
        # Flush all 3 KMSDRM swapchain buffers to black before releasing DRM master!
        if self.rend:
            sdl.SDL_SetRenderDrawBlendMode(self.rend, 0)
            sdl.SDL_SetRenderDrawColor(self.rend, 0, 0, 0, 255)
            for _ in range(3):
                sdl.SDL_RenderClear(self.rend)
                sdl.SDL_RenderPresent(self.rend)
        for _, (tex, _, _) in list(self._text_cache.items()):
            sdl.SDL_DestroyTexture(tex)
        self._text_cache.clear()
        for ent in self._thumb_cache.values():
            if ent:
                sdl.SDL_DestroyTexture(ent[0])
        self._thumb_cache.clear()
        for f in self._fonts:
            if f:
                ttf.TTF_CloseFont(f)
        ttf.TTF_Quit()
        sdl.SDL_DestroyRenderer(self.rend)
        sdl.SDL_DestroyWindow(self.win)
        sdl.SDL_Quit()
