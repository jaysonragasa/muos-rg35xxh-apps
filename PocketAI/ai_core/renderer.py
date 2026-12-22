#!/usr/bin/env python3
"""Optimized SDL2 / TTF Renderer for Pocket AI (Zero-Alloc Rects, Blend Cache, Word-Wrap & Text LRU)."""

from collections import OrderedDict
import ctypes
import os

from ai_core.constants import SCREEN_H, SCREEN_W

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
sdl.SDL_RenderCopy.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(SDL_Rect), ctypes.POINTER(SDL_Rect)]
sdl.SDL_RenderPresent.argtypes = [ctypes.c_void_p]
sdl.SDL_RenderSetClipRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(SDL_Rect)]
sdl.SDL_CreateTextureFromSurface.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
sdl.SDL_CreateTextureFromSurface.restype = ctypes.c_void_p
sdl.SDL_DestroyTexture.argtypes = [ctypes.c_void_p]
sdl.SDL_FreeSurface.argtypes = [ctypes.c_void_p]
sdl.SDL_ShowCursor.argtypes = [ctypes.c_int]
sdl.SDL_StartTextInput.restype = None
sdl.SDL_StopTextInput.restype = None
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


def read_hw_telemetry() -> tuple[int, int]:
    """Return (free_ram_mb, cpu_temp_c) cleanly from /proc/meminfo & thermal_zone0."""
    ram_mb = 0
    temp_c = 0
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    ram_mb = int(line.split()[1]) // 1024
                    break
    except Exception:
        pass
    try:
        with open("/sys/class/thermal/thermal_zone0/temp", "r", encoding="utf-8") as f:
            temp_c = int(f.read().strip()) // 1000
    except Exception:
        pass
    return ram_mb, temp_c


class PocketRenderer:
    """Zero-allocation SDL2 renderer tuned for RG35XX H 640x480."""

    def __init__(self):
        sdl.SDL_Init(0x20 | 0x200)
        ttf.TTF_Init()
        self.win = sdl.SDL_CreateWindow(
            b"Pocket AI", 0x1FFF0000, 0x1FFF0000, SCREEN_W, SCREEN_H, 0x00000004
        )
        self.rend = sdl.SDL_CreateRenderer(self.win, -1, 0x00000002 | 0x00000004)
        sdl.SDL_SetRenderDrawBlendMode(self.rend, 0)
        sdl.SDL_SetRenderDrawColor(self.rend, 10, 14, 24, 255)
        for _ in range(3):
            sdl.SDL_RenderClear(self.rend)
            sdl.SDL_RenderPresent(self.rend)
        sdl.SDL_ShowCursor(0)
        sdl.SDL_StartTextInput()

        fb, fr = _pick_font(FONT_BOLD), _pick_font(FONT_REG)
        self.f_h1 = ttf.TTF_OpenFont(fb, 18)
        self.f_h2 = ttf.TTF_OpenFont(fb, 15)
        self.f_body = ttf.TTF_OpenFont(fr, 13)
        self.f_bold = ttf.TTF_OpenFont(fb, 13)
        self.f_micro = ttf.TTF_OpenFont(fb, 11)
        self.f_small = ttf.TTF_OpenFont(fr, 11)
        self._fonts = [self.f_h1, self.f_h2, self.f_body, self.f_bold, self.f_micro, self.f_small]

        self._rect = SDL_Rect()
        self._clip = SDL_Rect()
        self._mw = ctypes.c_int()
        self._mh = ctypes.c_int()
        self._blend_state = -1
        self._text_cache: OrderedDict[tuple, tuple[int, int, int]] = OrderedDict()
        self._measure_cache: dict[tuple[int, str], tuple[int, int]] = {}
        self._wrap_cache: OrderedDict[tuple[int, int, str], list[str]] = OrderedDict()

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
        if w <= 0 or h <= 0 or thickness <= 0:
            return
        a = color[3] if len(color) > 3 else 255
        self._set_blend(1 if a < 255 else 0)
        sdl.SDL_SetRenderDrawColor(self.rend, color[0], color[1], color[2], a)
        ix, iy, iw, ih, t = int(x), int(y), int(w), int(h), int(thickness)
        r = self._rect
        # Top, Bottom, Left, Right fill-bars (uniform & crisp across Mali-G31 and software renderers)
        r.x, r.y, r.w, r.h = ix, iy, iw, t
        sdl.SDL_RenderFillRect(self.rend, ctypes.byref(r))
        r.x, r.y, r.w, r.h = ix, iy + ih - t, iw, t
        sdl.SDL_RenderFillRect(self.rend, ctypes.byref(r))
        r.x, r.y, r.w, r.h = ix, iy + t, t, max(0, ih - t * 2)
        sdl.SDL_RenderFillRect(self.rend, ctypes.byref(r))
        r.x, r.y, r.w, r.h = ix + iw - t, iy + t, t, max(0, ih - t * 2)
        sdl.SDL_RenderFillRect(self.rend, ctypes.byref(r))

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
        if len(self._measure_cache) > 1024:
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

    def wrap_text(self, font, text: str, max_w: int) -> list[str]:
        """Word-wrap text preserving explicit newlines, LRU-cached for 60 FPS chat scrolling."""
        if not text:
            return [""]
        key = (font, max_w, text)
        hit = self._wrap_cache.get(key)
        if hit is not None:
            self._wrap_cache.move_to_end(key)
            return hit

        lines: list[str] = []
        for para in text.replace("\r\n", "\n").split("\n"):
            if not para.strip():
                lines.append("")
                continue
            words = para.split(" ")
            cur = ""
            for wd in words:
                cand = f"{cur} {wd}" if cur else wd
                w, _ = self.measure_text(font, cand)
                if w <= max_w:
                    cur = cand
                else:
                    if cur:
                        lines.append(cur)
                        cur = wd
                    else:
                        # Hard-split very long unbroken token/URL
                        chunk = wd
                        while chunk:
                            lo, hi = 1, len(chunk)
                            while lo < hi:
                                mid = (lo + hi + 1) // 2
                                if self.measure_text(font, chunk[:mid])[0] <= max_w:
                                    lo = mid
                                else:
                                    hi = mid - 1
                            lines.append(chunk[:lo])
                            chunk = chunk[lo:]
                        cur = ""
            if cur:
                lines.append(cur)

        if not lines:
            lines = [""]
        self._wrap_cache[key] = lines
        if len(self._wrap_cache) > 220:
            self._wrap_cache.popitem(last=False)
        return lines

    def draw_text(self, text: str, x: int, y: int, font, color: tuple, align: str = "left", max_w: int = 0) -> int:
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
            if len(self._text_cache) > 420:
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

    def present(self):
        sdl.SDL_RenderPresent(self.rend)

    def shutdown(self):
        sdl.SDL_StopTextInput()
        if self.rend:
            sdl.SDL_SetRenderDrawBlendMode(self.rend, 0)
            sdl.SDL_SetRenderDrawColor(self.rend, 0, 0, 0, 255)
            for _ in range(3):
                sdl.SDL_RenderClear(self.rend)
                sdl.SDL_RenderPresent(self.rend)
        for _, (tex, _, _) in list(self._text_cache.items()):
            sdl.SDL_DestroyTexture(tex)
        self._text_cache.clear()
        for f in self._fonts:
            if f:
                ttf.TTF_CloseFont(f)
        ttf.TTF_Quit()
        sdl.SDL_DestroyRenderer(self.rend)
        sdl.SDL_DestroyWindow(self.win)
        sdl.SDL_Quit()
