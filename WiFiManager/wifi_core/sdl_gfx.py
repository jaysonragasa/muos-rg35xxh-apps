#!/usr/bin/env python3
"""SDL2/TTF Bindings & Optimized WiFiGfxMixin (LRU Text Cache + Blend/Rect Caching)."""

import collections
import ctypes

sdl = ctypes.CDLL("libSDL2-2.0.so.0")
ttf = ctypes.CDLL("libSDL2_ttf-2.0.so.0")

class SDL_Color(ctypes.Structure):
    _fields_ = [("r", ctypes.c_uint8), ("g", ctypes.c_uint8), ("b", ctypes.c_uint8), ("a", ctypes.c_uint8)]

class SDL_Rect(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int), ("y", ctypes.c_int), ("w", ctypes.c_int), ("h", ctypes.c_int)]

# SDL function prototypes
sdl.SDL_Init.argtypes = [ctypes.c_uint32]
sdl.SDL_Init.restype = ctypes.c_int
sdl.SDL_Quit.restype = None

sdl.SDL_CreateWindow.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint32]
sdl.SDL_CreateWindow.restype = ctypes.c_void_p
sdl.SDL_DestroyWindow.argtypes = [ctypes.c_void_p]

sdl.SDL_CreateRenderer.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32]
sdl.SDL_CreateRenderer.restype = ctypes.c_void_p
sdl.SDL_DestroyRenderer.argtypes = [ctypes.c_void_p]

sdl.SDL_SetRenderDrawColor.argtypes = [ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8]
sdl.SDL_SetRenderDrawBlendMode.argtypes = [ctypes.c_void_p, ctypes.c_int]
sdl.SDL_RenderClear.argtypes = [ctypes.c_void_p]
sdl.SDL_RenderFillRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(SDL_Rect)]
sdl.SDL_RenderDrawRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(SDL_Rect)]
sdl.SDL_RenderDrawLine.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
sdl.SDL_RenderCopy.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(SDL_Rect)]
sdl.SDL_RenderPresent.argtypes = [ctypes.c_void_p]

sdl.SDL_CreateTextureFromSurface.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
sdl.SDL_CreateTextureFromSurface.restype = ctypes.c_void_p
sdl.SDL_DestroyTexture.argtypes = [ctypes.c_void_p]
sdl.SDL_FreeSurface.argtypes = [ctypes.c_void_p]

sdl.SDL_PollEvent.argtypes = [ctypes.c_void_p]
sdl.SDL_PollEvent.restype = ctypes.c_int

sdl.SDL_NumJoysticks.restype = ctypes.c_int
sdl.SDL_JoystickOpen.argtypes = [ctypes.c_int]
sdl.SDL_JoystickOpen.restype = ctypes.c_void_p
sdl.SDL_JoystickClose.argtypes = [ctypes.c_void_p]
sdl.SDL_JoystickGetAxis.argtypes = [ctypes.c_void_p, ctypes.c_int]
sdl.SDL_JoystickGetAxis.restype = ctypes.c_int16
sdl.SDL_JoystickGetHat.argtypes = [ctypes.c_void_p, ctypes.c_int]
sdl.SDL_JoystickGetHat.restype = ctypes.c_uint8

ttf.TTF_Init.restype = ctypes.c_int
ttf.TTF_Quit.restype = None
ttf.TTF_OpenFont.argtypes = [ctypes.c_char_p, ctypes.c_int]
ttf.TTF_OpenFont.restype = ctypes.c_void_p
ttf.TTF_CloseFont.argtypes = [ctypes.c_void_p]
ttf.TTF_RenderUTF8_Blended.argtypes = [ctypes.c_void_p, ctypes.c_char_p, SDL_Color]
ttf.TTF_RenderUTF8_Blended.restype = ctypes.c_void_p
ttf.TTF_SizeUTF8.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int)]



class WiFiGfxMixin:
    """Single-responsibility SDL2 rendering primitives with text texture & metric caching."""

    def _init_gfx_caches(self):
        self._blend_mode = 1
        self._rect_tmp = SDL_Rect(0, 0, 0, 0)
        self._text_cache = collections.OrderedDict()
        self._measure_cache = {}

    def _clear_gfx_caches(self):
        for _, (tex, _, _) in list(self._text_cache.items()):
            if tex:
                sdl.SDL_DestroyTexture(tex)
        self._text_cache.clear()
        self._measure_cache.clear()

    def _set_blend(self, mode: int):
        if self._blend_mode != mode:
            sdl.SDL_SetRenderDrawBlendMode(self.rend, mode)
            self._blend_mode = mode

    def set_color(self, r, g, b, a=255):
        aa = 255 if a >= 255 else int(a)
        self._set_blend(1 if aa < 255 else 0)
        sdl.SDL_SetRenderDrawColor(self.rend, int(r), int(g), int(b), aa)

    def fill_rect(self, x, y, w, h, r, g, b, a=255):
        if w <= 0 or h <= 0 or a <= 0:
            return
        self.set_color(r, g, b, a)
        rc = self._rect_tmp
        rc.x, rc.y, rc.w, rc.h = int(x), int(y), int(w), int(h)
        sdl.SDL_RenderFillRect(self.rend, ctypes.byref(rc))

    def draw_rect(self, x, y, w, h, r, g, b, a=255):
        if w <= 0 or h <= 0 or a <= 0:
            return
        self.set_color(r, g, b, a)
        rc = self._rect_tmp
        rc.x, rc.y, rc.w, rc.h = int(x), int(y), int(w), int(h)
        sdl.SDL_RenderDrawRect(self.rend, ctypes.byref(rc))

    def measure_text(self, text, font):
        if not text or not font:
            return 0, 0
        s = str(text)
        key = (font, s)
        hit = self._measure_cache.get(key)
        if hit is not None:
            return hit
        w, h = ctypes.c_int(0), ctypes.c_int(0)
        ttf.TTF_SizeUTF8(font, s.encode("utf-8", "ignore"), ctypes.byref(w), ctypes.byref(h))
        res = (w.value, h.value)
        if len(self._measure_cache) >= 512:
            self._measure_cache.clear()
        self._measure_cache[key] = res
        return res

    def render_text(self, text, x, y, font, r=255, g=255, b=255, align="left"):
        if not text or not font:
            return 0, 0
        s = str(text)
        key = (font, s, int(r), int(g), int(b))
        cached = self._text_cache.get(key)
        if cached is not None:
            self._text_cache.move_to_end(key)
            tex, tw, th = cached
        else:
            c_text = s.encode("utf-8", "ignore")
            tw, th = self.measure_text(s, font)
            surf = ttf.TTF_RenderUTF8_Blended(font, c_text, SDL_Color(int(r), int(g), int(b), 255))
            if not surf:
                return tw, th
            tex = sdl.SDL_CreateTextureFromSurface(self.rend, surf)
            sdl.SDL_FreeSurface(surf)
            if not tex:
                return tw, th
            self._text_cache[key] = (tex, tw, th)
            while len(self._text_cache) > 400:
                _, (old_t, _, _) = self._text_cache.popitem(last=False)
                if old_t:
                    sdl.SDL_DestroyTexture(old_t)

        pos_x = x - tw // 2 if align == "center" else (x - tw if align == "right" else x)
        dst = self._rect_tmp
        dst.x, dst.y, dst.w, dst.h = int(pos_x), int(y), tw, th
        sdl.SDL_RenderCopy(self.rend, tex, None, ctypes.byref(dst))
        return tw, th
