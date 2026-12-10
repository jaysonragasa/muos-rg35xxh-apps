#!/usr/bin/env python3
"""
Windows 3.1 GDI Graphics Subsystem (SDL2 / SDL2_ttf / SDL2_gfx).
Provides authentic 1992 Windows 3.1 VGA 16-color palette, 3D beveled controls,
classic window frames (System Menu [-], Minimize v, Maximize ^), dropdown menus,
pixel-art Win 3.1 desktop icons, and cached cursor textures.
"""

import collections
import ctypes
import math
import os

# Authentic Windows 3.1 VGA 16-Color Palette
WIN_BLACK    = (0, 0, 0)
WIN_WHITE    = (255, 255, 255)
WIN_GRAY     = (192, 192, 192)
WIN_LTGRAY   = (223, 223, 223)
WIN_DKGRAY   = (128, 128, 128)
WIN_TEAL     = (0, 128, 128)
WIN_NAVY     = (0, 0, 128)
WIN_BLUE     = (0, 0, 255)
WIN_CYAN     = (0, 255, 255)
WIN_GREEN    = (0, 128, 0)
WIN_LIME     = (0, 255, 0)
WIN_RED      = (255, 0, 0)
WIN_MAROON   = (128, 0, 0)
WIN_YELLOW   = (255, 255, 0)
WIN_OLIVE    = (128, 128, 0)
WIN_PURPLE   = (128, 0, 128)
WIN_MAGENTA  = (255, 0, 255)

VGA_PALETTE_16 = [
    WIN_BLACK, WIN_MAROON, WIN_GREEN, WIN_OLIVE,
    WIN_NAVY, WIN_PURPLE, WIN_TEAL, WIN_GRAY,
    WIN_DKGRAY, WIN_RED, WIN_LIME, WIN_YELLOW,
    WIN_BLUE, WIN_MAGENTA, WIN_CYAN, WIN_WHITE,
]

SDL_PIXELFORMAT_ABGR8888 = 0x16762004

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

CURSOR_HRES_MAP = [
    "....B.....B....",
    "...BB.....BB...",
    "..BWB.....BWB..",
    ".BWWBBBBBBBWWB.",
    "BWWWWWWWWWWWWWB",
    ".BWWBBBBBBBWWB.",
    "..BWB.....BWB..",
    "...BB.....BB...",
    "....B.....B....",
]

CURSOR_VRES_MAP = [
    "....B....",
    "...BWB...",
    "..BWWWB..",
    ".BWWWWWB.",
    "BBBBWBBBB",
    "...BWB...",
    "...BWB...",
    "...BWB...",
    "...BWB...",
    "...BWB...",
    "BBBBWBBBB",
    ".BWWWWWB.",
    "..BWWWB..",
    "...BWB...",
    "....B....",
]


class SDL_Color(ctypes.Structure):
    _fields_ = [("r", ctypes.c_uint8), ("g", ctypes.c_uint8),
                ("b", ctypes.c_uint8), ("a", ctypes.c_uint8)]


class SDL_Rect(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int), ("y", ctypes.c_int),
                ("w", ctypes.c_int), ("h", ctypes.c_int)]


class SDL_Event(ctypes.Structure):
    _fields_ = [("raw", ctypes.c_uint8 * 64)]


# Load native SDL2 shared libraries (available on Anbernic RG35XX H muOS)
sdl = ctypes.CDLL("libSDL2-2.0.so.0")
ttf = ctypes.CDLL("libSDL2_ttf-2.0.so.0")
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
sdl.SDL_DestroyTexture.argtypes = [ctypes.c_void_p]
sdl.SDL_FreeSurface.argtypes = [ctypes.c_void_p]
sdl.SDL_QueryTexture.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
    ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
]
sdl.SDL_ShowCursor.argtypes = [ctypes.c_int]
sdl.SDL_ShowCursor.restype = ctypes.c_int
sdl.SDL_StartTextInput.restype = None
sdl.SDL_StopTextInput.restype = None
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


class Win31GDI:
    """Windows 3.1 GDI Rendering Context wrapping SDL2."""

    def __init__(self, width: int = 640, height: int = 480):
        self.w = width
        self.h = height
        sdl.SDL_Init(0x00000220)  # VIDEO | JOYSTICK
        ttf.TTF_Init()

        self.win = sdl.SDL_CreateWindow(
            b"Microsoft Windows 3.1", 0x1FFF0000, 0x1FFF0000, width, height, 0x00000004
        )
        self.rend = sdl.SDL_CreateRenderer(self.win, -1, 0x00000002 | 0x00000004)
        sdl.SDL_SetRenderDrawBlendMode(self.rend, 1)
        self._blend_mode = 1
        self._rect_tmp = SDL_Rect(0, 0, 0, 0)
        self._measure_cache = {}
        sdl.SDL_ShowCursor(0)

        f_reg = self._find_font(False, False)
        f_bold = self._find_font(True, False)
        f_mono = self._find_font(False, True)
        self.font_sys   = ttf.TTF_OpenFont(f_bold, 12)   # Classic Win 3.1 System Bold
        self.font_body  = ttf.TTF_OpenFont(f_reg, 12)
        self.font_small = ttf.TTF_OpenFont(f_reg, 11)
        self.font_sbold = ttf.TTF_OpenFont(f_bold, 11)
        self.font_h1    = ttf.TTF_OpenFont(f_bold, 16)
        self.font_big   = ttf.TTF_OpenFont(f_bold, 24)
        self.font_mono  = ttf.TTF_OpenFont(f_mono, 11)

        self.text_cache = collections.OrderedDict()
        self.max_text_cache = 480
        self.sprite_cache = {}
        self.cur_arrow = self._make_cursor(CURSOR_ARROW_MAP, True)
        self.cur_hres  = self._make_cursor(CURSOR_HRES_MAP, False)
        self.cur_vres  = self._make_cursor(CURSOR_VRES_MAP, False)

    def _find_font(self, bold: bool, mono: bool) -> bytes:
        cands = [
            "/usr/share/fonts/liberation/LiberationMono-Regular.ttf" if mono else (
                "/usr/share/fonts/liberation/LiberationSans-Bold.ttf" if bold
                else "/usr/share/fonts/liberation/LiberationSans-Regular.ttf"
            ),
            "/opt/muos/share/emulator/mreader/resources/fonts/DejaVuSans.ttf",
        ]
        for p in cands:
            if os.path.exists(p):
                return p.encode("utf-8")
        return b"/usr/share/fonts/liberation/LiberationSans-Regular.ttf"

    def _make_cursor(self, bmap: list[str], shadow: bool):
        h, w = len(bmap), len(bmap[0])
        pw, ph = w + (2 if shadow else 0), h + (2 if shadow else 0)
        buf = bytearray(pw * ph * 4)
        if shadow:
            for y, row in enumerate(bmap):
                for x, ch in enumerate(row):
                    if ch in ("B", "W"):
                        sx, sy = x + 1, y + 2
                        if 0 <= sx < pw and 0 <= sy < ph:
                            off = (sy * pw + sx) * 4
                            buf[off:off + 4] = bytes((0, 0, 0, 100))
        for y, row in enumerate(bmap):
            for x, ch in enumerate(row):
                if ch == "B":
                    off = (y * pw + x) * 4
                    buf[off:off + 4] = bytes((0, 0, 0, 255))
                elif ch == "W":
                    off = (y * pw + x) * 4
                    buf[off:off + 4] = bytes((255, 255, 255, 255))
        tex = sdl.SDL_CreateTexture(self.rend, SDL_PIXELFORMAT_ABGR8888, 0, pw, ph)
        if tex:
            raw = (ctypes.c_uint8 * len(buf)).from_buffer(buf)
            sdl.SDL_UpdateTexture(tex, None, ctypes.byref(raw), pw * 4)
            sdl.SDL_SetTextureBlendMode(tex, 1)
        return tex, (pw, ph)

    def make_pixel_sprite(self, key: str, lines: list[str], palette: dict[str, tuple[int, int, int]]):
        """Build & cache crisp pixel-art RGBA texture from ASCII sprite map."""
        if key in self.sprite_cache:
            return self.sprite_cache[key]
        h = len(lines)
        w = max(len(r) for r in lines)
        buf = bytearray(w * h * 4)
        for y, row in enumerate(lines):
            for x, ch in enumerate(row):
                col = palette.get(ch)
                if col is not None:
                    off = (y * w + x) * 4
                    buf[off] = col[0]
                    buf[off + 1] = col[1]
                    buf[off + 2] = col[2]
                    buf[off + 3] = col[3] if len(col) == 4 else 255
        tex = sdl.SDL_CreateTexture(self.rend, SDL_PIXELFORMAT_ABGR8888, 0, w, h)
        if tex:
            raw = (ctypes.c_uint8 * len(buf)).from_buffer(buf)
            sdl.SDL_UpdateTexture(tex, None, ctypes.byref(raw), w * 4)
            sdl.SDL_SetTextureBlendMode(tex, 1)
        self.sprite_cache[key] = (tex, w, h)
        return tex, w, h

    def blit_sprite(self, tex, x: int, y: int, w: int, h: int):
        if not tex:
            return
        r = self._rect_tmp
        r.x, r.y, r.w, r.h = int(x), int(y), int(w), int(h)
        sdl.SDL_RenderCopy(self.rend, tex, None, ctypes.byref(r))

    # ---- Basic Primitives (with blend-state caching & reusable SDL_Rect) ----
    def _set_blend(self, mode: int):
        if self._blend_mode != mode:
            sdl.SDL_SetRenderDrawBlendMode(self.rend, mode)
            self._blend_mode = mode

    def fill_rect(self, x: int, y: int, w: int, h: int, rgb: tuple, a: int = 255):
        if w <= 0 or h <= 0 or a <= 0:
            return
        aa = 255 if a >= 255 else int(a)
        self._set_blend(1 if aa < 255 else 0)
        sdl.SDL_SetRenderDrawColor(self.rend, rgb[0], rgb[1], rgb[2], aa)
        r = self._rect_tmp
        r.x, r.y, r.w, r.h = int(x), int(y), int(w), int(h)
        sdl.SDL_RenderFillRect(self.rend, ctypes.byref(r))

    def draw_rect(self, x: int, y: int, w: int, h: int, rgb: tuple, a: int = 255):
        if w <= 0 or h <= 0 or a <= 0:
            return
        aa = 255 if a >= 255 else int(a)
        self._set_blend(1 if aa < 255 else 0)
        sdl.SDL_SetRenderDrawColor(self.rend, rgb[0], rgb[1], rgb[2], aa)
        r = self._rect_tmp
        r.x, r.y, r.w, r.h = int(x), int(y), int(w), int(h)
        sdl.SDL_RenderDrawRect(self.rend, ctypes.byref(r))

    def draw_line(self, x1: int, y1: int, x2: int, y2: int, rgb: tuple, a: int = 255):
        aa = 255 if a >= 255 else int(a)
        if aa <= 0:
            return
        self._set_blend(1 if aa < 255 else 0)
        sdl.SDL_SetRenderDrawColor(self.rend, rgb[0], rgb[1], rgb[2], aa)
        sdl.SDL_RenderDrawLine(self.rend, int(x1), int(y1), int(x2), int(y2))

    def fill_circle(self, cx: int, cy: int, r: int, rgb: tuple, a: int = 255):
        gfx.filledCircleRGBA(self.rend, int(cx), int(cy), int(r), rgb[0], rgb[1], rgb[2], a)
        self._blend_mode = -1

    def draw_circle(self, cx: int, cy: int, r: int, rgb: tuple, a: int = 255):
        gfx.circleRGBA(self.rend, int(cx), int(cy), int(r), rgb[0], rgb[1], rgb[2], a)
        self._blend_mode = -1

    def fill_tri(self, x1, y1, x2, y2, x3, y3, rgb: tuple, a: int = 255):
        gfx.filledTrigonRGBA(
            self.rend, int(x1), int(y1), int(x2), int(y2), int(x3), int(y3),
            rgb[0], rgb[1], rgb[2], a,
        )
        self._blend_mode = -1

    def set_clip(self, rect_tuple):
        if rect_tuple is None:
            sdl.SDL_RenderSetClipRect(self.rend, None)
        else:
            r = self._rect_tmp
            r.x, r.y, r.w, r.h = int(rect_tuple[0]), int(rect_tuple[1]), int(rect_tuple[2]), int(rect_tuple[3])
            sdl.SDL_RenderSetClipRect(self.rend, ctypes.byref(r))

    # ---- Text Rendering ----
    def measure_text(self, text: str, font) -> tuple[int, int]:
        if not text:
            return (0, 12)
        key = (font, text)
        mc = self._measure_cache
        hit = mc.get(key)
        if hit is not None:
            return hit
        w, h = ctypes.c_int(0), ctypes.c_int(0)
        ttf.TTF_SizeUTF8(font, text.encode("utf-8", "ignore"), ctypes.byref(w), ctypes.byref(h))
        res = (w.value, h.value)
        if len(mc) >= 1024:
            mc.clear()
        mc[key] = res
        return res

    def truncate_text(self, text: str, font, max_w: int) -> str:
        if max_w <= 6 or not text:
            return ""
        tw, _ = self.measure_text(text, font)
        if tw <= max_w:
            return text
        lo, hi = 0, len(text)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            mw, _ = self.measure_text(text[:mid] + "..", font)
            if mw <= max_w:
                lo = mid
            else:
                hi = mid - 1
        return text[:lo] + ".." if lo > 0 else ""

    def _get_text_tex(self, text: str, font, rgb: tuple):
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
            _, (old_t, _, _) = self.text_cache.popitem(last=False)
            sdl.SDL_DestroyTexture(old_t)
        return val

    def draw_text(self, text: str, x: int, y: int, font, rgb: tuple,
                  align: str = "left", max_w: int = 0) -> int:
        if not text:
            return 0
        if max_w > 0:
            text = self.truncate_text(text, font, max_w)
            if not text:
                return 0
        t = self._get_text_tex(text, font, rgb)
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
        dst = SDL_Rect(dx, dy, tw, th)
        sdl.SDL_RenderCopy(self.rend, tex, None, ctypes.byref(dst))
        return tw

    # ---- Authentic Windows 3.1 3D Chrome & Widgets ----
    def draw_bevel(self, x: int, y: int, w: int, h: int, raised: bool = True, fill=WIN_GRAY, thickness: int = 2):
        if fill is not None:
            self.fill_rect(x, y, w, h, fill)
        tl = WIN_WHITE if raised else WIN_DKGRAY
        br = WIN_DKGRAY if raised else WIN_WHITE
        for t in range(thickness):
            self.draw_line(x + t, y + t, x + w - 1 - t, y + t, tl)
            self.draw_line(x + t, y + t, x + t, y + h - 1 - t, tl)
            self.draw_line(x + t, y + h - 1 - t, x + w - 1 - t, y + h - 1 - t, br)
            self.draw_line(x + w - 1 - t, y + t, x + w - 1 - t, y + h - 1 - t, br)

    def draw_button_3d(self, x: int, y: int, w: int, h: int, label: str,
                       pressed: bool = False, default: bool = False, font=None, text_col=WIN_BLACK):
        fnt = font or self.font_sys
        if default:
            self.draw_rect(x - 1, y - 1, w + 2, h + 2, WIN_BLACK)
        self.draw_rect(x, y, w, h, WIN_BLACK)
        self.draw_bevel(x + 1, y + 1, w - 2, h - 2, raised=not pressed, fill=WIN_GRAY, thickness=2 if not pressed else 1)
        off = 1 if pressed else 0
        self.draw_text(label, x + w // 2 + off, y + h // 2 + off, fnt, text_col, align="center_both", max_w=w - 6)

    def draw_window_frame(self, win, active: bool):
        """Render iconic 1992 Windows 3.1 window frame, titlebar, [-]/v/^ buttons, and menubar."""
        from kernel import TITLE_H, MENU_H, BORDER_W, WS_SYSMENU, WS_MINIMIZEBOX, WS_MAXIMIZEBOX, WS_THICKFRAME

        fx, fy, fw, fh = win.frame_rect()
        bw = 1 if win.maximized else BORDER_W

        # Outer 1px black frame + classic 3D gray sizing border
        self.fill_rect(fx, fy, fw, fh, WIN_GRAY)
        self.draw_rect(fx, fy, fw, fh, WIN_BLACK)
        if not win.maximized:
            # Classic Win 3.1 inner border line + subtle corner resize notch marks
            self.draw_rect(fx + bw, fy + bw, fw - bw * 2, fh - bw * 2, WIN_BLACK)
            if win.style & WS_THICKFRAME:
                notch = TITLE_H + bw
                # Top/bottom border notches
                self.draw_line(fx + notch, fy + 1, fx + notch, fy + bw - 1, WIN_BLACK)
                self.draw_line(fx + fw - notch, fy + 1, fx + fw - notch, fy + bw - 1, WIN_BLACK)
                self.draw_line(fx + notch, fy + fh - bw, fx + notch, fy + fh - 2, WIN_BLACK)
                self.draw_line(fx + fw - notch, fy + fh - bw, fx + fw - notch, fy + fh - 2, WIN_BLACK)
                # Left/right border notches
                self.draw_line(fx + 1, fy + notch, fx + bw - 1, fy + notch, WIN_BLACK)
                self.draw_line(fx + 1, fy + fh - notch, fx + bw - 1, fy + fh - notch, WIN_BLACK)
                self.draw_line(fx + fw - bw, fy + notch, fx + fw - 2, fy + notch, WIN_BLACK)
                self.draw_line(fx + fw - bw, fy + fh - notch, fx + fw - 2, fy + fh - notch, WIN_BLACK)

        # Title Bar (Navy Blue when active, White when inactive!)
        tx, ty, tw, th = win.title_rect()
        title_bg = WIN_NAVY if active else WIN_WHITE
        title_fg = WIN_WHITE if active else WIN_BLACK
        self.fill_rect(tx, ty, tw, th, title_bg)
        self.draw_line(tx, ty + th - 1, tx + tw - 1, ty + th - 1, WIN_BLACK)

        left_pad = 4
        if win.style & WS_SYSMENU:
            # Classic Win 3.1 System Menu Box [-]
            self.fill_rect(tx, ty, th, th - 1, WIN_GRAY)
            self.draw_line(tx + th - 1, ty, tx + th - 1, ty + th - 1, WIN_BLACK)
            # Iconic horizontal space-bar glyph with 1px dark shadow
            self.fill_rect(tx + 4, ty + 8, 12, 3, WIN_DKGRAY)
            self.fill_rect(tx + 3, ty + 7, 12, 3, WIN_WHITE)
            self.draw_rect(tx + 3, ty + 7, 12, 3, WIN_BLACK)
            left_pad = th + 4

        right_pad = 4
        rx = tx + tw
        if win.style & WS_MAXIMIZEBOX:
            rx -= th
            self.draw_bevel(rx, ty, th, th - 1, raised=True, fill=WIN_GRAY, thickness=1)
            self.draw_line(rx, ty, rx, ty + th - 1, WIN_BLACK)
            cx, cy = rx + th // 2, ty + th // 2 - 1
            if win.maximized:
                # Classic Restore double-triangle (up + down)
                self.fill_tri(cx, cy - 5, cx - 4, cy - 1, cx + 4, cy - 1, WIN_BLACK)
                self.fill_tri(cx, cy + 5, cx - 4, cy + 1, cx + 4, cy + 1, WIN_BLACK)
            else:
                # Classic Maximize up-triangle
                self.fill_tri(cx, cy - 3, cx - 4, cy + 3, cx + 4, cy + 3, WIN_BLACK)
            right_pad += th

        if win.style & WS_MINIMIZEBOX:
            rx -= th
            self.draw_bevel(rx, ty, th, th - 1, raised=True, fill=WIN_GRAY, thickness=1)
            self.draw_line(rx, ty, rx, ty + th - 1, WIN_BLACK)
            cx, cy = rx + th // 2, ty + th // 2 - 1
            # Classic Minimize down-triangle
            self.fill_tri(cx, cy + 3, cx - 4, cy - 3, cx + 4, cy - 3, WIN_BLACK)
            right_pad += th

        # Centered bold title text
        avail_tw = max(20, tw - left_pad - right_pad)
        self.draw_text(win.title, tx + left_pad + avail_tw // 2, ty + th // 2 - 1,
                       self.font_sys, title_fg, align="center_both", max_w=avail_tw)

        # Classic Menu Bar (File  Edit  Game  Window  Help)
        if win.has_menubar():
            mbx, mby, mbw, mbh = win.menubar_rect()
            self.fill_rect(mbx, mby, mbw, mbh, WIN_WHITE)
            self.draw_line(mbx, mby + mbh - 1, mbx + mbw - 1, mby + mbh - 1, WIN_BLACK)
            mx = mbx + 4
            for idx, (mlbl, _) in enumerate(win.menus):
                mw, _ = self.measure_text(mlbl, self.font_body)
                pw = mw + 12
                if win.active_menu == idx:
                    self.fill_rect(mx, mby, pw, mbh - 1, WIN_NAVY)
                    self.draw_text(mlbl, mx + 6, mby + 2, self.font_body, WIN_WHITE)
                else:
                    self.draw_text(mlbl, mx + 6, mby + 2, self.font_body, WIN_BLACK)
                mx += pw

    def draw_window_dropdown(self, win) -> list[tuple[int, int, int, int, str]]:
        """Draw active popup menu (System Menu or Menu Bar dropdown) and return item hit-rects."""
        hits = []
        if win.active_menu == -1:
            return hits

        if win.active_menu == -2:
            # Classic Win 3.1 System Menu
            tx, ty, _, th = win.title_rect()
            items = [
                ("sys_restore", "Restore"),
                ("sys_minimize", "Minimize"),
                ("sys_maximize", "Maximize"),
                ("---", "---"),
                ("sys_close", "Close   Alt+F4"),
            ]
            px, py = tx, ty + th
        else:
            if not (0 <= win.active_menu < len(win.menus)):
                return hits
            mbx, mby, _, mbh = win.menubar_rect()
            mx = mbx + 4
            for i in range(win.active_menu):
                mw, _ = self.measure_text(win.menus[i][0], self.font_body)
                mx += mw + 12
            px, py = mx, mby + mbh
            items = win.menus[win.active_menu][1]

        item_h = 19
        max_tw = 90
        for cid, lbl in items:
            if cid != "---":
                tw, _ = self.measure_text(lbl, self.font_body)
                max_tw = max(max_tw, tw + 24)
        pw = min(220, max_tw)
        ph = sum(7 if cid == "---" else item_h for cid, _ in items) + 4
        px = max(2, min(self.w - pw - 4, px))
        py = max(2, min(self.h - ph - 4, py))

        # Classic drop shadow + white box + crisp black border
        self.fill_rect(px + 3, py + 3, pw, ph, WIN_BLACK, 120)
        self.fill_rect(px, py, pw, ph, WIN_WHITE)
        self.draw_rect(px, py, pw, ph, WIN_BLACK)

        cy = py + 2
        for cid, lbl in items:
            if cid == "---":
                self.draw_line(px + 2, cy + 3, px + pw - 3, cy + 3, WIN_DKGRAY)
                cy += 7
            else:
                hits.append((px + 1, cy, px + pw - 1, cy + item_h, cid))
                self.draw_text(lbl, px + 10, cy + 3, self.font_body, WIN_BLACK, max_w=pw - 14)
                cy += item_h
        return hits

    # ---- Authentic Windows 3.1 32x32 Desktop & Program Manager Icons ----
    def draw_icon(self, kind: str, x: int, y: int, sz: int = 32):
        s = sz
        if kind == "ski":
            # Snowy slope + pine tree + classic red-jacket skier!
            self.fill_rect(x, y, s, s, WIN_WHITE)
            self.draw_rect(x, y, s, s, WIN_BLACK)
            # Pine tree top-left
            self.fill_tri(x + 9, y + 4, x + 3, y + 17, x + 15, y + 17, WIN_GREEN)
            self.fill_rect(x + 8, y + 17, 3, 4, WIN_MAROON)
            # Skier right-center
            self.fill_circle(x + 21, y + 10, 3, (255, 210, 175))
            self.fill_rect(x + 18, y + 13, 6, 7, WIN_RED)
            self.fill_rect(x + 18, y + 20, 6, 4, WIN_BLUE)
            # Skis
            self.draw_line(x + 13, y + 26, x + 28, y + 23, WIN_BLACK)
            self.draw_line(x + 14, y + 28, x + 29, y + 25, WIN_BLACK)
        elif kind == "mine":
            # Classic Minesweeper mine!
            self.fill_rect(x + 2, y + 2, s - 4, s - 4, WIN_GRAY)
            self.draw_bevel(x + 1, y + 1, s - 2, s - 2, raised=True, fill=WIN_GRAY, thickness=2)
            cx, cy = x + s // 2, y + s // 2
            self.draw_line(cx - 10, cy, cx + 10, cy, WIN_BLACK)
            self.draw_line(cx, cy - 10, cx, cy + 10, WIN_BLACK)
            self.draw_line(cx - 7, cy - 7, cx + 7, cy + 7, WIN_BLACK)
            self.draw_line(cx - 7, cy + 7, cx + 7, cy - 7, WIN_BLACK)
            self.fill_circle(cx, cy, 6, WIN_BLACK)
            self.fill_rect(cx - 3, cy - 3, 2, 2, WIN_WHITE)
        elif kind == "notepad":
            self.fill_rect(x + 5, y + 2, s - 10, s - 4, WIN_CYAN)
            self.draw_rect(x + 5, y + 2, s - 10, s - 4, WIN_BLACK)
            self.fill_rect(x + 8, y + 7, s - 16, s - 12, WIN_WHITE)
            self.draw_rect(x + 8, y + 7, s - 16, s - 12, WIN_BLACK)
            for ly in range(y + 11, y + s - 7, 4):
                self.draw_line(x + 10, ly, x + s - 11, ly, WIN_NAVY)
        elif kind == "calc":
            self.fill_rect(x + 5, y + 2, s - 10, s - 4, WIN_TEAL)
            self.draw_rect(x + 5, y + 2, s - 10, s - 4, WIN_BLACK)
            self.fill_rect(x + 8, y + 5, s - 16, 7, WIN_WHITE)
            self.draw_rect(x + 8, y + 5, s - 16, 7, WIN_BLACK)
            for ry in range(3):
                for rx in range(3):
                    self.fill_rect(x + 8 + rx * 6, y + 14 + ry * 5, 4, 3, WIN_GRAY if rx < 2 else WIN_RED)
        elif kind == "clock":
            cx, cy = x + s // 2, y + s // 2
            self.fill_circle(cx, cy, s // 2 - 2, WIN_WHITE)
            self.draw_circle(cx, cy, s // 2 - 2, WIN_BLACK)
            self.draw_circle(cx, cy, s // 2 - 4, WIN_TEAL)
            self.draw_line(cx, cy, cx, cy - 8, WIN_BLACK)
            self.draw_line(cx, cy, cx + 6, cy + 2, WIN_RED)
        elif kind == "paint":
            # Paintbrush palette
            self.fill_circle(x + 15, y + 17, 11, (220, 190, 140))
            self.draw_circle(x + 15, y + 17, 11, WIN_BLACK)
            for px, py, col in ((11, 13, WIN_RED), (18, 12, WIN_YELLOW), (21, 18, WIN_BLUE), (14, 22, WIN_GREEN)):
                self.fill_circle(x + px, y + py, 2, col)
            self.draw_line(x + 20, y + 4, x + 28, y + 22, WIN_MAROON)
            self.draw_line(x + 21, y + 4, x + 29, y + 22, WIN_BLACK)
        elif kind == "fileman":
            # Classic Win 3.1 yellow filing cabinet
            self.fill_rect(x + 6, y + 2, s - 12, s - 4, WIN_YELLOW)
            self.draw_rect(x + 6, y + 2, s - 12, s - 4, WIN_BLACK)
            self.draw_line(x + 6, y + 16, x + s - 7, y + 16, WIN_BLACK)
            self.fill_rect(x + 13, y + 7, 6, 3, WIN_DKGRAY)
            self.fill_rect(x + 13, y + 21, 6, 3, WIN_DKGRAY)
        elif kind == "control":
            # Classic Control Panel desktop + palette
            self.fill_rect(x + 3, y + 4, s - 6, s - 8, WIN_GRAY)
            self.draw_rect(x + 3, y + 4, s - 6, s - 8, WIN_BLACK)
            self.fill_rect(x + 6, y + 7, 11, 9, WIN_TEAL)
            self.draw_rect(x + 6, y + 7, 11, 9, WIN_BLACK)
            self.fill_rect(x + 19, y + 7, 8, 9, WIN_YELLOW)
            self.draw_rect(x + 19, y + 7, 8, 9, WIN_BLACK)
            self.fill_rect(x + 6, y + 18, 21, 6, WIN_NAVY)
        elif kind == "dos":
            # Classic MS-DOS Prompt icon!
            self.fill_rect(x + 2, y + 5, s - 4, s - 10, WIN_WHITE)
            self.draw_rect(x + 2, y + 5, s - 4, s - 10, WIN_BLACK)
            self.fill_rect(x + 3, y + 6, s - 6, 5, WIN_NAVY)
            self.draw_text("DOS", x + s // 2, y + 19, self.font_sbold, WIN_RED, align="center_both")
        elif kind == "kernel":
            # 386 Enhanced Mode CPU Chip!
            self.fill_rect(x + 6, y + 6, s - 12, s - 12, WIN_BLACK)
            self.draw_rect(x + 8, y + 8, s - 16, s - 16, WIN_YELLOW)
            for p in range(8, s - 8, 4):
                self.fill_rect(x + p, y + 2, 2, 4, WIN_YELLOW)
                self.fill_rect(x + p, y + s - 6, 2, 4, WIN_YELLOW)
                self.fill_rect(x + 2, y + p, 4, 2, WIN_YELLOW)
                self.fill_rect(x + s - 6, y + p, 4, 2, WIN_YELLOW)
            self.draw_text("386", x + s // 2, y + s // 2, self.font_sbold, WIN_CYAN, align="center_both")
        else:
            # Program Manager / Generic Win 3.1 app icon
            self.fill_rect(x + 3, y + 3, s - 10, s - 10, WIN_WHITE)
            self.draw_rect(x + 3, y + 3, s - 10, s - 10, WIN_BLACK)
            self.fill_rect(x + 4, y + 4, s - 12, 5, WIN_NAVY)
            self.fill_rect(x + 9, y + 9, s - 12, s - 12, WIN_WHITE)
            self.draw_rect(x + 9, y + 9, s - 12, s - 12, WIN_BLACK)
            self.fill_rect(x + 10, y + 10, s - 14, 5, WIN_TEAL)

    def draw_cursor(self, mx: int, my: int, shape: str = "arrow", slow: bool = False):
        if slow:
            self.draw_circle(mx, my, 10, WIN_YELLOW)
            self.draw_circle(mx, my, 11, WIN_NAVY)
            bx = min(self.w - 42, mx + 14)
            by = min(self.h - 17, my + 16)
            self.fill_rect(bx, by, 38, 15, WIN_YELLOW)
            self.draw_rect(bx, by, 38, 15, WIN_BLACK)
            self.draw_text("SLOW", bx + 19, by + 7, self.font_sbold, WIN_BLACK, align="center_both")

        if shape == "hres":
            tex, (cw, ch) = self.cur_hres
            self.blit_sprite(tex, mx - cw // 2, my - ch // 2, cw, ch)
        elif shape == "vres":
            tex, (cw, ch) = self.cur_vres
            self.blit_sprite(tex, mx - cw // 2, my - ch // 2, cw, ch)
        else:
            tex, (cw, ch) = self.cur_arrow
            self.blit_sprite(tex, mx, my, cw, ch)

    def present(self):
        sdl.SDL_RenderPresent(self.rend)

    def cleanup(self):
        for tex, _ in (self.cur_arrow, self.cur_hres, self.cur_vres):
            if tex:
                sdl.SDL_DestroyTexture(tex)
        for tex, _, _ in self.sprite_cache.values():
            if tex:
                sdl.SDL_DestroyTexture(tex)
        self.sprite_cache.clear()
        for tex, _, _ in self.text_cache.values():
            if tex:
                sdl.SDL_DestroyTexture(tex)
        self.text_cache.clear()
        for f in (self.font_sys, self.font_body, self.font_small, self.font_sbold,
                  self.font_h1, self.font_big, self.font_mono):
            if f:
                ttf.TTF_CloseFont(f)
        ttf.TTF_Quit()
        sdl.SDL_DestroyRenderer(self.rend)
        sdl.SDL_DestroyWindow(self.win)
        sdl.SDL_Quit()
