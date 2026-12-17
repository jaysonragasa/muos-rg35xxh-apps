#!/usr/bin/env python3
"""Optimized ARM64/Mali-G31 SDL2 + TTF + GFX renderer with state, rect, metric, and texture caches."""

from collections import OrderedDict
import ctypes
import os

from bt_core.constants import SCREEN_H, SCREEN_W

sdl = ctypes.CDLL("libSDL2-2.0.so.0")
ttf = ctypes.CDLL("libSDL2_ttf-2.0.so.0")
gfx = ctypes.CDLL("libSDL2_gfx-1.0.so.0")
img = ctypes.CDLL("libSDL2_image-2.0.so.0")


class SDL_Color(ctypes.Structure):
    _fields_ = [("r", ctypes.c_uint8), ("g", ctypes.c_uint8),
                ("b", ctypes.c_uint8), ("a", ctypes.c_uint8)]


class SDL_Rect(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int), ("y", ctypes.c_int),
                ("w", ctypes.c_int), ("h", ctypes.c_int)]


class SDL_Event(ctypes.Structure):
    _fields_ = [("raw", ctypes.c_uint8 * 64)]


# Bindings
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
sdl.SDL_RenderPresent.argtypes = [ctypes.c_void_p]

sdl.SDL_CreateTextureFromSurface.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
sdl.SDL_CreateTextureFromSurface.restype = ctypes.c_void_p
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
sdl.SDL_JoystickGetHat.argtypes = [ctypes.c_void_p, ctypes.c_int]
sdl.SDL_JoystickGetHat.restype = ctypes.c_uint8

ttf.TTF_Init.restype = ctypes.c_int
ttf.TTF_Quit.restype = None
ttf.TTF_OpenFont.argtypes = [ctypes.c_char_p, ctypes.c_int]
ttf.TTF_OpenFont.restype = ctypes.c_void_p
ttf.TTF_CloseFont.argtypes = [ctypes.c_void_p]
ttf.TTF_SizeUTF8.argtypes = [
    ctypes.c_void_p, ctypes.c_char_p,
    ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
]
ttf.TTF_RenderUTF8_Blended.argtypes = [ctypes.c_void_p, ctypes.c_char_p, SDL_Color]
ttf.TTF_RenderUTF8_Blended.restype = ctypes.c_void_p

img.IMG_Init.argtypes = [ctypes.c_int]
img.IMG_Init.restype = ctypes.c_int
img.IMG_Quit.restype = None
img.IMG_LoadTexture.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
img.IMG_LoadTexture.restype = ctypes.c_void_p

gfx.filledCircleRGBA.argtypes = [
    ctypes.c_void_p, ctypes.c_int16, ctypes.c_int16, ctypes.c_int16,
    ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8,
]
gfx.aacircleRGBA.argtypes = [
    ctypes.c_void_p, ctypes.c_int16, ctypes.c_int16, ctypes.c_int16,
    ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8,
]
gfx.roundedBoxRGBA.argtypes = [
    ctypes.c_void_p, ctypes.c_int16, ctypes.c_int16, ctypes.c_int16, ctypes.c_int16,
    ctypes.c_int16, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8,
]
gfx.roundedRectangleRGBA.argtypes = [
    ctypes.c_void_p, ctypes.c_int16, ctypes.c_int16, ctypes.c_int16, ctypes.c_int16,
    ctypes.c_int16, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8,
]
gfx.filledTrigonRGBA.argtypes = [
    ctypes.c_void_p,
    ctypes.c_int16, ctypes.c_int16, ctypes.c_int16, ctypes.c_int16,
    ctypes.c_int16, ctypes.c_int16,
    ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8,
]

FONT_CANDIDATES_BOLD = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansHK-VF.ttf",
    "/usr/share/fonts/liberation/LiberationSerif-Bold.ttf",
]
FONT_CANDIDATES_REG = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansHK-VF.ttf",
    "/usr/share/fonts/liberation/LiberationSerif-Regular.ttf",
]


def _pick_font(candidates: list[str]) -> str:
    for p in candidates:
        if os.path.isfile(p):
            return p
    return candidates[-1]


class BtRenderer:
    """SDL2 renderer with blend caching, reusable rects, TTF size & LRU texture caching."""

    def __init__(self):
        sdl.SDL_Init(0x20 | 0x200)  # VIDEO | JOYSTICK
        ttf.TTF_Init()
        img.IMG_Init(1 | 2 | 8)  # JPG | PNG | WEBP
        self.win = sdl.SDL_CreateWindow(
            b"Bluetooth Audio Receiver", 0, 0, SCREEN_W, SCREEN_H, 0x00000004
        )
        self.ren = sdl.SDL_CreateRenderer(self.win, -1, 0x00000002 | 0x00000004)
        if not self.ren:
            self.ren = sdl.SDL_CreateRenderer(self.win, -1, 0x00000002)

        f_bold = _pick_font(FONT_CANDIDATES_BOLD).encode("utf-8")
        f_reg = _pick_font(FONT_CANDIDATES_REG).encode("utf-8")
        self.f_title = ttf.TTF_OpenFont(f_bold, 22)
        self.f_h1    = ttf.TTF_OpenFont(f_bold, 18)
        self.f_h2    = ttf.TTF_OpenFont(f_bold, 15)
        self.f_body  = ttf.TTF_OpenFont(f_reg,  14)
        self.f_small = ttf.TTF_OpenFont(f_reg,  12)
        self.f_micro = ttf.TTF_OpenFont(f_bold, 11)
        self.f_clock = ttf.TTF_OpenFont(f_bold, 42)
        self._fonts = [self.f_title, self.f_h1, self.f_h2, self.f_body, self.f_small, self.f_micro, self.f_clock]

        self._blend_mode = -1
        self._rect = SDL_Rect(0, 0, 0, 0)
        self._cw = ctypes.c_int(0)
        self._ch = ctypes.c_int(0)
        self._measure_cache: dict[tuple[int, str], tuple[int, int]] = {}
        self._text_cache: OrderedDict[tuple[int, str, tuple[int, int, int]], tuple[int, int, int]] = OrderedDict()
        self._text_cache_cap = 220
        self._img_cache: OrderedDict[str, int] = OrderedDict()
        self._img_cache_cap = 16

    def _set_blend(self, mode: int):
        if self._blend_mode != mode:
            sdl.SDL_SetRenderDrawBlendMode(self.ren, mode)
            self._blend_mode = mode

    def clear(self, col: tuple[int, int, int]):
        self._set_blend(0)
        sdl.SDL_SetRenderDrawColor(self.ren, col[0], col[1], col[2], 255)
        sdl.SDL_RenderClear(self.ren)

    def fill_rect(self, x: int, y: int, w: int, h: int, col: tuple[int, int, int], a: int = 255):
        if w <= 0 or h <= 0 or a <= 0:
            return
        self._set_blend(1 if a < 255 else 0)
        sdl.SDL_SetRenderDrawColor(self.ren, col[0], col[1], col[2], a)
        r = self._rect
        r.x, r.y, r.w, r.h = int(x), int(y), int(w), int(h)
        sdl.SDL_RenderFillRect(self.ren, ctypes.byref(r))

    def draw_rect(self, x: int, y: int, w: int, h: int, col: tuple[int, int, int], a: int = 255):
        if w <= 0 or h <= 0:
            return
        self._set_blend(1 if a < 255 else 0)
        sdl.SDL_SetRenderDrawColor(self.ren, col[0], col[1], col[2], a)
        r = self._rect
        r.x, r.y, r.w, r.h = int(x), int(y), int(w), int(h)
        sdl.SDL_RenderDrawRect(self.ren, ctypes.byref(r))

    def fill_vgrad(self, x: int, y: int, w: int, h: int, top: tuple[int, int, int], bot: tuple[int, int, int], steps: int = 16):
        sh = max(1, (h + steps - 1) // steps)
        self._set_blend(0)
        r = self._rect
        for i in range(steps):
            t = i / float(max(1, steps - 1))
            cr = int(top[0] + (bot[0] - top[0]) * t)
            cg = int(top[1] + (bot[1] - top[1]) * t)
            cb = int(top[2] + (bot[2] - top[2]) * t)
            sdl.SDL_SetRenderDrawColor(self.ren, cr, cg, cb, 255)
            r.x, r.y, r.w, r.h = x, y + i * sh, w, min(sh, y + h - (y + i * sh))
            if r.h > 0:
                sdl.SDL_RenderFillRect(self.ren, ctypes.byref(r))

    def draw_line(self, x1: int, y1: int, x2: int, y2: int, col: tuple[int, int, int], a: int = 255):
        self._set_blend(1 if a < 255 else 0)
        sdl.SDL_SetRenderDrawColor(self.ren, col[0], col[1], col[2], a)
        sdl.SDL_RenderDrawLine(self.ren, int(x1), int(y1), int(x2), int(y2))

    def rounded_box(self, x: int, y: int, w: int, h: int, rad: int, col: tuple[int, int, int], a: int = 255):
        gfx.roundedBoxRGBA(self.ren, int(x), int(y), int(x + w - 1), int(y + h - 1), int(rad), col[0], col[1], col[2], a)
        self._blend_mode = -1

    def rounded_rect(self, x: int, y: int, w: int, h: int, rad: int, col: tuple[int, int, int], a: int = 255):
        gfx.roundedRectangleRGBA(self.ren, int(x), int(y), int(x + w - 1), int(y + h - 1), int(rad), col[0], col[1], col[2], a)
        self._blend_mode = -1

    def filled_circle(self, cx: int, cy: int, rad: int, col: tuple[int, int, int], a: int = 255):
        if rad <= 0 or a <= 0:
            return
        gfx.filledCircleRGBA(self.ren, int(cx), int(cy), int(rad), col[0], col[1], col[2], a)
        self._blend_mode = -1

    def aa_circle(self, cx: int, cy: int, rad: int, col: tuple[int, int, int], a: int = 255):
        if rad <= 0 or a <= 0:
            return
        gfx.aacircleRGBA(self.ren, int(cx), int(cy), int(rad), col[0], col[1], col[2], a)
        self._blend_mode = -1

    def filled_tri(self, x1: int, y1: int, x2: int, y2: int, x3: int, y3: int, col: tuple[int, int, int], a: int = 255):
        gfx.filledTrigonRGBA(self.ren, int(x1), int(y1), int(x2), int(y2), int(x3), int(y3), col[0], col[1], col[2], a)
        self._blend_mode = -1

    def draw_bt_symbol(self, cx: int, cy: int, size: int, col: tuple[int, int, int]):
        """Crisp vector Bluetooth rune glyph centered at (cx, cy)."""
        s = size
        hs = s // 2
        qs = max(3, s // 4)
        # Vertical spine (2px thick)
        for dx in (0, 1):
            self.draw_line(cx + dx, cy - hs, cx + dx, cy + hs, col, 255)
            # Upper diamond arm
            self.draw_line(cx + dx, cy - hs, cx + hs + dx, cy - qs, col, 255)
            self.draw_line(cx + hs + dx, cy - qs, cx - hs + dx, cy + qs, col, 255)
            # Lower diamond arm
            self.draw_line(cx + dx, cy + hs, cx + hs + dx, cy + qs, col, 255)
            self.draw_line(cx + hs + dx, cy + qs, cx - hs + dx, cy - qs, col, 255)

    def measure_text(self, text: str, font) -> tuple[int, int]:
        if not text or not font:
            return (0, 0)
        key = (font, text)
        hit = self._measure_cache.get(key)
        if hit is not None:
            return hit
        ttf.TTF_SizeUTF8(font, text.encode("utf-8", "ignore"), ctypes.byref(self._cw), ctypes.byref(self._ch))
        res = (self._cw.value, self._ch.value)
        if len(self._measure_cache) > 1200:
            self._measure_cache.clear()
        self._measure_cache[key] = res
        return res

    def truncate_text(self, text: str, font, max_w: int) -> str:
        if not text or max_w <= 0:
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
        return text[:lo] + "..." if lo > 0 else ""

    def draw_text(self, text: str, x: int, y: int, font, col: tuple[int, int, int],
                  align: str = "left", max_w: int = 0):
        if not text or not font:
            return
        if max_w > 0:
            text = self.truncate_text(text, font, max_w)
            if not text:
                return
        key = (font, text, col)
        entry = self._text_cache.get(key)
        if entry is not None:
            self._text_cache.move_to_end(key)
            tex, tw, th = entry
        else:
            surf = ttf.TTF_RenderUTF8_Blended(
                font, text.encode("utf-8", "ignore"), SDL_Color(col[0], col[1], col[2], 255)
            )
            if not surf:
                return
            tex = sdl.SDL_CreateTextureFromSurface(self.ren, surf)
            sdl.SDL_FreeSurface(surf)
            if not tex:
                return
            sdl.SDL_QueryTexture(tex, None, None, ctypes.byref(self._cw), ctypes.byref(self._ch))
            tw, th = self._cw.value, self._ch.value
            self._text_cache[key] = (tex, tw, th)
            while len(self._text_cache) > self._text_cache_cap:
                _, (old_tex, _, _) = self._text_cache.popitem(last=False)
                sdl.SDL_DestroyTexture(old_tex)

        dx, dy = int(x), int(y)
        if align == "right":
            dx -= tw
        elif align == "center":
            dx -= tw // 2
        elif align == "center_both":
            dx -= tw // 2
            dy -= th // 2

        r = self._rect
        r.x, r.y, r.w, r.h = dx, dy, tw, th
        sdl.SDL_RenderCopy(self.ren, tex, None, ctypes.byref(r))

    def draw_image(self, path: str, x: int, y: int, w: int, h: int) -> bool:
        """Blit a cached image texture (JPG/PNG/WEBP) using reused SDL_Rect."""
        if not path or w <= 0 or h <= 0:
            return False
        tex = self._img_cache.get(path)
        if tex is not None:
            self._img_cache.move_to_end(path)
        else:
            if not os.path.isfile(path):
                return False
            tex = img.IMG_LoadTexture(self.ren, path.encode("utf-8", "ignore"))
            if not tex:
                return False
            self._img_cache[path] = tex
            while len(self._img_cache) > self._img_cache_cap:
                _, old_tex = self._img_cache.popitem(last=False)
                if old_tex:
                    sdl.SDL_DestroyTexture(old_tex)
        r = self._rect
        r.x, r.y, r.w, r.h = int(x), int(y), int(w), int(h)
        sdl.SDL_RenderCopy(self.ren, tex, None, ctypes.byref(r))
        return True

    def present(self):
        sdl.SDL_RenderPresent(self.ren)

    def shutdown(self):
        for _, (tex, _, _) in list(self._text_cache.items()):
            try:
                sdl.SDL_DestroyTexture(tex)
            except Exception:
                pass
        self._text_cache.clear()
        for _, tex in list(self._img_cache.items()):
            try:
                if tex:
                    sdl.SDL_DestroyTexture(tex)
            except Exception:
                pass
        self._img_cache.clear()
        for f in self._fonts:
            if f:
                try:
                    ttf.TTF_CloseFont(f)
                except Exception:
                    pass
        if self.ren:
            sdl.SDL_DestroyRenderer(self.ren)
        if self.win:
            sdl.SDL_DestroyWindow(self.win)
        img.IMG_Quit()
        ttf.TTF_Quit()
        sdl.SDL_Quit()
