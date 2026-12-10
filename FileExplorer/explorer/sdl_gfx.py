#!/usr/bin/env python3
"""SDL2/TTF/IMG/GFX CTypes Bindings & Optimized ExplorerGfxMixin (blend/rect/measure caching)."""

import ctypes
import os
import time

import image_editor as ie
from explorer.constants import *  # noqa: F401,F403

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
sdl.SDL_RenderSetClipRect.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
sdl.SDL_RenderPresent.argtypes = [ctypes.c_void_p]
sdl.SDL_CreateTextureFromSurface.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
sdl.SDL_CreateTextureFromSurface.restype = ctypes.c_void_p
sdl.SDL_CreateTexture.argtypes = [
    ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_int, ctypes.c_int,
]
sdl.SDL_CreateTexture.restype = ctypes.c_void_p
sdl.SDL_UpdateTexture.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int,
]
sdl.SDL_SetTextureBlendMode.argtypes = [ctypes.c_void_p, ctypes.c_int]
sdl.SDL_ShowCursor.argtypes = [ctypes.c_int]
sdl.SDL_ShowCursor.restype = ctypes.c_int
sdl.SDL_StartTextInput.restype = None
sdl.SDL_StopTextInput.restype = None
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
gfx.circleRGBA.argtypes = [
    ctypes.c_void_p, ctypes.c_int16, ctypes.c_int16, ctypes.c_int16,
    ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8,
]



class ExplorerGfxMixin:
    """Single-responsibility SDL2 rendering primitives, cached text/icons & cursors."""

    def _find_font(self, bold: bool = False, mono: bool = False) -> bytes:
        cands = [
            "/usr/share/fonts/liberation/LiberationMono-Regular.ttf" if mono else (
                "/usr/share/fonts/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/liberation/LiberationSans-Regular.ttf"
            ),
            "/opt/muos/share/emulator/mreader/resources/fonts/DejaVuSans.ttf",
        ]
        for p in cands:
            if os.path.exists(p):
                return p.encode("utf-8")
        return b"/usr/share/fonts/liberation/LiberationSans-Regular.ttf"

    def _init_sdl(self):
        sdl.SDL_Init(0x00000220)
        ttf.TTF_Init()
        img.IMG_Init(1 | 2 | 8)

        self.win = sdl.SDL_CreateWindow(
            b"File Explorer", 0x1FFF0000, 0x1FFF0000, SCREEN_W, SCREEN_H, 0x00000004
        )
        self.rend = sdl.SDL_CreateRenderer(self.win, -1, 0x00000002 | 0x00000004)
        sdl.SDL_SetRenderDrawBlendMode(self.rend, 1)
        sdl.SDL_ShowCursor(0)
        self.joy = sdl.SDL_JoystickOpen(0) if sdl.SDL_NumJoysticks() > 0 else None
        self.joy_num_axes = sdl.SDL_JoystickNumAxes(self.joy) if self.joy else 0
        ie.bind_sdl_image_apis(sdl, img)
        self.img_doc = ie.ImageDocument(sdl, img, self.rend)
        self._blend_mode = -1
        self._rect_tmp = SDL_Rect(0, 0, 0, 0)
        self._measure_cache = {}
        self._build_cursor_textures()

        f_reg = self._find_font(False)
        f_bold = self._find_font(True)
        f_mono = self._find_font(False, mono=True)
        self.font_h1    = ttf.TTF_OpenFont(f_bold, 15)
        self.font_bold  = ttf.TTF_OpenFont(f_bold, 12)
        self.font_body  = ttf.TTF_OpenFont(f_reg, 12)
        self.font_small = ttf.TTF_OpenFont(f_reg, 11)
        self.font_sbold = ttf.TTF_OpenFont(f_bold, 11)
        self.font_mono  = ttf.TTF_OpenFont(f_mono, 11)
        self.font_key   = ttf.TTF_OpenFont(f_bold, 14)
        mcw, _ = self.measure_text("M", self.font_mono)
        self.mono_cw = max(5, mcw)

    def _make_cursor_tex(self, bitmap: list[str], add_shadow: bool = True):
        h = len(bitmap)
        w = len(bitmap[0])
        pw = w + (2 if add_shadow else 0)
        ph = h + (2 if add_shadow else 0)
        buf = bytearray(pw * ph * 4)
        # Optional soft 1px drop shadow
        if add_shadow:
            for y, row in enumerate(bitmap):
                for x, ch in enumerate(row):
                    if ch in ("B", "W"):
                        sx, sy = x + 1, y + 2
                        if 0 <= sx < pw and 0 <= sy < ph:
                            off = (sy * pw + sx) * 4
                            buf[off:off + 4] = bytes((0, 0, 0, 110))
        for y, row in enumerate(bitmap):
            for x, ch in enumerate(row):
                if ch == "B":
                    off = (y * pw + x) * 4
                    buf[off:off + 4] = bytes((14, 14, 18, 255))
                elif ch == "W":
                    off = (y * pw + x) * 4
                    buf[off:off + 4] = bytes((252, 252, 255, 255))
        # 0x16762004 = SDL_PIXELFORMAT_ABGR8888 (RGBA byte order on little-endian)
        tex = sdl.SDL_CreateTexture(self.rend, 0x16762004, 0, pw, ph)
        if tex:
            raw = (ctypes.c_uint8 * len(buf)).from_buffer(buf)
            sdl.SDL_UpdateTexture(tex, None, ctypes.byref(raw), pw * 4)
            sdl.SDL_SetTextureBlendMode(tex, 1)
        return tex, (pw, ph)

    def _build_cursor_textures(self):
        self.cursor_arrow_tex, self.cursor_arrow_sz = self._make_cursor_tex(CURSOR_ARROW_MAP, True)
        self.cursor_hres_tex, self.cursor_hres_sz = self._make_cursor_tex(CURSOR_HRESIZE_MAP, False)
        self.cursor_vres_tex, self.cursor_vres_sz = self._make_cursor_tex(CURSOR_VRESIZE_MAP, False)

    def _add_hit(self, x: int, y: int, w: int, h: int, kind: str, payload=None):
        self.ui_hits.append((x, y, x + w, y + h, kind, payload))

    def _hover_in(self, x: int, y: int, w: int, h: int, allow_under_modal: bool = False) -> bool:
        if not self.mouse_visible:
            return False
        if not allow_under_modal and self.modal is not None:
            return False
        return x <= self.mouse_x < x + w and y <= self.mouse_y < y + h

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
        self._blend_mode = -1  # SDL2_gfx mutates internal blend state

    def draw_rrect(self, x, y, w, h, rad, rgb, a=255):
        if w <= 2 or h <= 2 or a <= 0:
            return
        rad = min(rad, (w - 2) // 2, (h - 2) // 2)
        gfx.roundedRectangleRGBA(
            self.rend, int(x), int(y), int(x + w - 1), int(y + h - 1),
            int(rad), rgb[0], rgb[1], rgb[2], min(255, int(a)),
        )
        self._blend_mode = -1

    def draw_line(self, x1, y1, x2, y2, rgb, a=255):
        aa = 255 if a >= 255 else int(a)
        if aa <= 0:
            return
        self._set_blend(1 if aa < 255 else 0)
        sdl.SDL_SetRenderDrawColor(self.rend, rgb[0], rgb[1], rgb[2], aa)
        sdl.SDL_RenderDrawLine(self.rend, int(x1), int(y1), int(x2), int(y2))

    def set_clip(self, rect_tuple=None):
        if rect_tuple is None:
            sdl.SDL_RenderSetClipRect(self.rend, None)
        else:
            r = self._rect_tmp
            r.x, r.y, r.w, r.h = int(rect_tuple[0]), int(rect_tuple[1]), int(rect_tuple[2]), int(rect_tuple[3])
            sdl.SDL_RenderSetClipRect(self.rend, ctypes.byref(r))

    def measure_text(self, text: str, font) -> tuple[int, int]:
        if not text:
            return 0, 0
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

    def draw_text(self, text: str, x: int, y: int, font, rgb, align: str = "left", max_w: int = 0) -> int:
        if not text:
            return 0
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
        dst = SDL_Rect(dx, dy, w, h)
        sdl.SDL_RenderCopy(self.rend, tex, None, ctypes.byref(dst))
        return w

    # -----------------------------------------------------------------------
    # Crisp Vector Windows-Style Icons
    # -----------------------------------------------------------------------
    def draw_folder_icon(self, x: int, y: int, sz: int = 16, color=C_FOLDER):
        # Authentic Windows 11 golden folder icon (tab + front flap)
        tab_w = max(5, int(sz * 0.44))
        tab_h = max(2, int(sz * 0.22))
        self.fill_rect(x, y + 1, tab_w, tab_h, C_FOLDER_TOP)
        self.fill_rect(x, y + 1 + tab_h, sz, sz - tab_h - 3, color)
        self.fill_rect(x, y + 1 + tab_h, sz, 2, (255, 228, 128))
        self.draw_rect(x, y + 1 + tab_h, sz, sz - tab_h - 3, (176, 130, 22), 180)

    def draw_drive_icon(self, x: int, y: int, sz: int = 16, dtype: str = "sd"):
        col = C_ACCENT if dtype == "sd" else (C_AMBER if dtype == "usb" else C_TEXT_SUB)
        self.fill_rect(x + 1, y + 3, sz - 2, sz - 6, (58, 66, 78))
        self.draw_rect(x + 1, y + 3, sz - 2, sz - 6, col)
        self.fill_rect(x + 3, y + sz - 6, 4, 2, col)
        self.fill_rect(x + sz - 5, y + sz - 6, 2, 2, C_GREEN)

    def draw_pc_icon(self, x: int, y: int, sz: int = 16):
        self.fill_rect(x + 1, y + 2, sz - 2, sz - 6, (30, 62, 98))
        self.draw_rect(x + 1, y + 2, sz - 2, sz - 6, C_ACCENT)
        self.fill_rect(x + sz // 2 - 2, y + sz - 4, 4, 2, C_TEXT_SUB)
        self.fill_rect(x + 4, y + sz - 2, sz - 8, 1, C_TEXT_SUB)

    def draw_pin_icon(self, x: int, y: int, sz: int = 16):
        gfx.filledCircleRGBA(self.rend, x + sz // 2, y + sz // 2 - 1, sz // 3, C_ACCENT[0], C_ACCENT[1], C_ACCENT[2], 255)
        self.draw_line(x + sz // 2, y + sz // 2 + 2, x + sz // 2, y + sz - 2, C_ACCENT)

    def draw_file_icon(self, x: int, y: int, kind: str, sz: int = 16):
        if kind == "folder":
            self.draw_folder_icon(x, y, sz)
            return
        if kind == "drive":
            self.draw_drive_icon(x, y, sz)
            return
        # Document silhouette with folded corner + color-coded badge stripe
        badge_map = {
            "python":  (C_GREEN, "PY"),
            "script":  (C_ACCENT, "SH"),
            "json":    (C_AMBER, "{}"),
            "text":    (C_TEXT_SUB, "TX"),
            "image":   ((72, 210, 232), "IM"),
            "audio":   (C_PURPLE, "AU"),
            "archive": ((255, 148, 66), "ZP"),
            "rom":     (C_RED, "GM"),
            "file":    (C_TEXT_DIM, ""),
        }
        accent, _ = badge_map.get(kind, (C_TEXT_DIM, ""))
        w = max(10, int(sz * 0.78))
        ox = x + (sz - w) // 2
        self.fill_rect(ox, y + 1, w, sz - 2, (46, 50, 58))
        self.draw_rect(ox, y + 1, w, sz - 2, (98, 106, 118))
        # Folded top-right corner
        self.fill_rect(ox + w - 4, y + 1, 4, 4, C_FILES_BG)
        self.fill_rect(ox + w - 4, y + 2, 3, 3, (98, 106, 118))
        # Colored type bar
        self.fill_rect(ox + 2, y + sz - 6, w - 4, 3, accent)

    # -----------------------------------------------------------------------
    # Left Panel Expandable Folder Tree Engine
    # -----------------------------------------------------------------------
    def show_toast(self, msg: str, dur: float = 2.0):
        self.toast_msg = msg
        self.toast_until = time.time() + dur

