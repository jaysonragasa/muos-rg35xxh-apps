#!/usr/bin/env python3
"""
Native SDL2 Image Editor Engine for Anbernic File Explorer (RG35XX H / muOS).
Supports: Open (PNG/JPG/WEBP/BMP/GIF), Resize, Crop, Brightness, Contrast,
Anti-Aliased Pencil (with AA toggle & adjustable size 1-32px), Eyedropper,
Undo stack, Save, and Save As (PNG/JPG/BMP).
Zero external Python dependencies (pure Python 3.11 + libSDL2 + libSDL2_image).
"""

import ctypes
import math
import os

SDL_PIXELFORMAT_ABGR8888 = 0x16762004  # Little-endian memory layout: [R, G, B, A]

PALETTE_COLORS = [
    (255, 255, 255), (20, 20, 24),    (235, 64, 52),   (252, 152, 48),
    (252, 215, 58),  (82, 208, 96),   (56, 204, 232),  (48, 128, 245),
    (112, 92, 240),  (198, 96, 235),  (245, 110, 172), (168, 108, 66),
    (184, 190, 200), (112, 118, 128), (42, 148, 120),  (255, 230, 178),
]


class SDL_Rect(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int), ("y", ctypes.c_int),
                ("w", ctypes.c_int), ("h", ctypes.c_int)]


class SDL_Surface(ctypes.Structure):
    _fields_ = [
        ("flags", ctypes.c_uint32),
        ("format", ctypes.c_void_p),
        ("w", ctypes.c_int),
        ("h", ctypes.c_int),
        ("pitch", ctypes.c_int),
        ("pixels", ctypes.c_void_p),
    ]


def bind_sdl_image_apis(sdl, img):
    """Bind surface & save APIs on the shared SDL2/SDL2_image CDLL instances."""
    sdl.SDL_SetHint.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
    sdl.SDL_SetHint.restype = ctypes.c_int
    sdl.SDL_ConvertSurfaceFormat.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32]
    sdl.SDL_ConvertSurfaceFormat.restype = ctypes.c_void_p
    sdl.SDL_CreateRGBSurfaceWithFormat.argtypes = [
        ctypes.c_uint32, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint32
    ]
    sdl.SDL_CreateRGBSurfaceWithFormat.restype = ctypes.c_void_p
    sdl.SDL_CreateRGBSurfaceWithFormatFrom.argtypes = [
        ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint32
    ]
    sdl.SDL_CreateRGBSurfaceWithFormatFrom.restype = ctypes.c_void_p
    sdl.SDL_UpperBlitScaled.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(SDL_Rect),
        ctypes.c_void_p, ctypes.POINTER(SDL_Rect),
    ]
    sdl.SDL_UpperBlitScaled.restype = ctypes.c_int
    sdl.SDL_RWFromFile.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
    sdl.SDL_RWFromFile.restype = ctypes.c_void_p
    sdl.SDL_SaveBMP_RW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int]
    sdl.SDL_SaveBMP_RW.restype = ctypes.c_int
    sdl.SDL_SetTextureScaleMode = getattr(sdl, "SDL_SetTextureScaleMode", None)
    if sdl.SDL_SetTextureScaleMode:
        sdl.SDL_SetTextureScaleMode.argtypes = [ctypes.c_void_p, ctypes.c_int]
        sdl.SDL_SetTextureScaleMode.restype = ctypes.c_int

    img.IMG_Load.argtypes = [ctypes.c_char_p]
    img.IMG_Load.restype = ctypes.c_void_p
    img.IMG_SavePNG.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    img.IMG_SavePNG.restype = ctypes.c_int
    img.IMG_SaveJPG.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
    img.IMG_SaveJPG.restype = ctypes.c_int


def build_bc_lut(brightness: int, contrast: int) -> bytes:
    """
    Build a 256-byte lookup table for Brightness (-100..+100) and Contrast (-100..+100).
    Applied via C-speed bytes.translate() on R, G, B planes.
    """
    # Standard smooth contrast factor
    c_val = max(-100, min(100, contrast)) * 2.55
    factor = (259.0 * (c_val + 255.0)) / (255.0 * (259.0 - c_val)) if c_val < 255.0 else 128.0
    b_off = max(-100, min(100, brightness)) * 2.55
    tbl = bytearray(256)
    for v in range(256):
        nv = factor * (v - 128.0) + 128.0 + b_off
        if nv < 0.0:
            tbl[v] = 0
        elif nv > 255.0:
            tbl[v] = 255
        else:
            tbl[v] = int(nv + 0.5)
    return bytes(tbl)


class ImageDocument:
    """Editable RGBA image buffer + GPU SDL_Texture + fast pixel tools."""

    def __init__(self, sdl, img, renderer):
        self.sdl = sdl
        self.img = img
        self.rend = renderer
        self.path = ""
        self.w = 0
        self.h = 0
        self.rgba = bytearray()
        self.tex = None
        self.dirty = False
        self.undo_stack = []  # list of (w, h, bytes)
        self.bc_base = None   # bytes snapshot for live non-destructive brightness/contrast preview

    def close(self):
        if self.tex:
            self.sdl.SDL_DestroyTexture(self.tex)
            self.tex = None
        self.rgba = bytearray()
        self.undo_stack.clear()
        self.bc_base = None
        self.w = 0
        self.h = 0
        self.dirty = False

    def load(self, path: str) -> tuple[bool, str]:
        raw_surf = self.img.IMG_Load(path.encode("utf-8", "ignore"))
        if not raw_surf:
            return False, f"Cannot decode {os.path.basename(path)}"
        conv = self.sdl.SDL_ConvertSurfaceFormat(raw_surf, SDL_PIXELFORMAT_ABGR8888, 0)
        self.sdl.SDL_FreeSurface(raw_surf)
        if not conv:
            return False, "Failed to convert image to RGBA"
        try:
            s = ctypes.cast(conv, ctypes.POINTER(SDL_Surface)).contents
            w, h, pitch = s.w, s.h, s.pitch
            if w <= 0 or h <= 0 or not s.pixels:
                return False, "Empty image"
            row_bytes = w * 4
            if pitch == row_bytes:
                buf = bytearray(ctypes.string_at(s.pixels, row_bytes * h))
            else:
                buf = bytearray(row_bytes * h)
                base_ptr = s.pixels
                for y in range(h):
                    buf[y * row_bytes:(y + 1) * row_bytes] = ctypes.string_at(base_ptr + y * pitch, row_bytes)
        finally:
            self.sdl.SDL_FreeSurface(conv)

        self.close()
        self.path = path
        self.w = w
        self.h = h
        self.rgba = buf
        self.dirty = False
        self._rebuild_texture()
        return True, f"Loaded {w}x{h}"

    def _rebuild_texture(self):
        if self.tex:
            self.sdl.SDL_DestroyTexture(self.tex)
            self.tex = None
        if self.w <= 0 or self.h <= 0:
            return
        self.tex = self.sdl.SDL_CreateTexture(
            self.rend, SDL_PIXELFORMAT_ABGR8888, 0, self.w, self.h
        )
        if self.tex:
            self.sdl.SDL_SetTextureBlendMode(self.tex, 1)
            self.upload_rect(0, 0, self.w, self.h)

    def upload_rect(self, x: int, y: int, w: int, h: int):
        if not self.tex or self.w <= 0 or self.h <= 0:
            return
        x = max(0, min(self.w - 1, x))
        y = max(0, min(self.h - 1, y))
        w = max(1, min(self.w - x, w))
        h = max(1, min(self.h - y, h))
        if x == 0 and y == 0 and w == self.w and h == self.h:
            raw = (ctypes.c_uint8 * len(self.rgba)).from_buffer(self.rgba)
            self.sdl.SDL_UpdateTexture(self.tex, None, ctypes.byref(raw), self.w * 4)
        else:
            # Slice sub-rect cleanly and upload only the dirty box!
            row_b = w * 4
            sub = bytearray(row_b * h)
            stride = self.w * 4
            off_x = x * 4
            for r in range(h):
                src_i = (y + r) * stride + off_x
                sub[r * row_b:(r + 1) * row_b] = self.rgba[src_i:src_i + row_b]
            raw = (ctypes.c_uint8 * len(sub)).from_buffer(sub)
            rect = SDL_Rect(x, y, w, h)
            self.sdl.SDL_UpdateTexture(self.tex, ctypes.byref(rect), ctypes.byref(raw), row_b)

    def push_undo(self):
        if self.w <= 0 or self.h <= 0:
            return
        self.undo_stack.append((self.w, self.h, bytes(self.rgba)))
        # Keep memory bounded (~24 MB max undo history)
        while len(self.undo_stack) > 15 or sum(len(x[2]) for x in self.undo_stack) > 24 * 1024 * 1024:
            if len(self.undo_stack) <= 1:
                break
            self.undo_stack.pop(0)

    def undo(self) -> bool:
        if not self.undo_stack:
            return False
        w, h, data = self.undo_stack.pop()
        size_changed = (w != self.w or h != self.h)
        self.w, self.h = w, h
        self.rgba = bytearray(data)
        self.bc_base = None
        self.dirty = True
        if size_changed:
            self._rebuild_texture()
        else:
            self.upload_rect(0, 0, self.w, self.h)
        return True

    def pick_color(self, ix: int, iy: int) -> tuple[int, int, int] | None:
        if 0 <= ix < self.w and 0 <= iy < self.h:
            off = (iy * self.w + ix) * 4
            return (self.rgba[off], self.rgba[off + 1], self.rgba[off + 2])
        return None

    # ---- Brightness & Contrast (C-speed LUT preview & apply) ----
    def begin_bc_preview(self):
        if self.bc_base is None:
            self.bc_base = bytes(self.rgba)

    def update_bc_preview(self, brightness: int, contrast: int):
        if self.bc_base is None:
            self.begin_bc_preview()
        if brightness == 0 and contrast == 0:
            self.rgba = bytearray(self.bc_base)
            self.upload_rect(0, 0, self.w, self.h)
            return
        lut = build_bc_lut(brightness, contrast)
        base = self.bc_base
        out = bytearray(base)
        out[0::4] = base[0::4].translate(lut)
        out[1::4] = base[1::4].translate(lut)
        out[2::4] = base[2::4].translate(lut)
        self.rgba = out
        self.upload_rect(0, 0, self.w, self.h)

    def cancel_bc_preview(self):
        if self.bc_base is not None:
            self.rgba = bytearray(self.bc_base)
            self.bc_base = None
            self.upload_rect(0, 0, self.w, self.h)

    def commit_bc_preview(self, brightness: int, contrast: int) -> bool:
        if self.bc_base is None:
            return False
        if brightness == 0 and contrast == 0:
            self.cancel_bc_preview()
            return False
        # Push pre-adjustment snapshot onto undo stack
        self.undo_stack.append((self.w, self.h, self.bc_base))
        while len(self.undo_stack) > 15 or sum(len(x[2]) for x in self.undo_stack) > 24 * 1024 * 1024:
            if len(self.undo_stack) <= 1:
                break
            self.undo_stack.pop(0)
        self.bc_base = None
        self.dirty = True
        return True

    # ---- Resize (native C SDL_UpperBlitScaled) ----
    def resize(self, new_w: int, new_h: int) -> tuple[bool, str]:
        new_w = max(1, min(4096, int(new_w)))
        new_h = max(1, min(4096, int(new_h)))
        if new_w == self.w and new_h == self.h:
            return False, "Dimensions unchanged"
        self.push_undo()

        raw_src = (ctypes.c_uint8 * len(self.rgba)).from_buffer(self.rgba)
        src_s = self.sdl.SDL_CreateRGBSurfaceWithFormatFrom(
            ctypes.byref(raw_src), self.w, self.h, 32, self.w * 4, SDL_PIXELFORMAT_ABGR8888
        )
        dst_s = self.sdl.SDL_CreateRGBSurfaceWithFormat(
            0, new_w, new_h, 32, SDL_PIXELFORMAT_ABGR8888
        )
        if not src_s or not dst_s:
            if src_s:
                self.sdl.SDL_FreeSurface(src_s)
            if dst_s:
                self.sdl.SDL_FreeSurface(dst_s)
            self.undo()
            return False, "Resize allocation failed"

        try:
            src_r = SDL_Rect(0, 0, self.w, self.h)
            dst_r = SDL_Rect(0, 0, new_w, new_h)
            self.sdl.SDL_UpperBlitScaled(src_s, ctypes.byref(src_r), dst_s, ctypes.byref(dst_r))
            ds = ctypes.cast(dst_s, ctypes.POINTER(SDL_Surface)).contents
            row_b = new_w * 4
            if ds.pitch == row_b:
                new_buf = bytearray(ctypes.string_at(ds.pixels, row_b * new_h))
            else:
                new_buf = bytearray(row_b * new_h)
                for y in range(new_h):
                    new_buf[y * row_b:(y + 1) * row_b] = ctypes.string_at(ds.pixels + y * ds.pitch, row_b)
        finally:
            self.sdl.SDL_FreeSurface(src_s)
            self.sdl.SDL_FreeSurface(dst_s)

        self.w = new_w
        self.h = new_h
        self.rgba = new_buf
        self.dirty = True
        self._rebuild_texture()
        return True, f"Resized to {new_w}x{new_h}"

    # ---- Crop (fast row-slice copy) ----
    def crop(self, cx: int, cy: int, cw: int, ch: int) -> tuple[bool, str]:
        cx = max(0, min(self.w - 1, int(cx)))
        cy = max(0, min(self.h - 1, int(cy)))
        cw = max(1, min(self.w - cx, int(cw)))
        ch = max(1, min(self.h - cy, int(ch)))
        if cx == 0 and cy == 0 and cw == self.w and ch == self.h:
            return False, "Crop matches full image"
        self.push_undo()
        row_b = cw * 4
        stride = self.w * 4
        off_x = cx * 4
        new_buf = bytearray(row_b * ch)
        for r in range(ch):
            src_i = (cy + r) * stride + off_x
            new_buf[r * row_b:(r + 1) * row_b] = self.rgba[src_i:src_i + row_b]
        self.w = cw
        self.h = ch
        self.rgba = new_buf
        self.dirty = True
        self._rebuild_texture()
        return True, f"Cropped to {cw}x{ch}"

    # ---- Pencil with Anti-Aliasing & Configurable Size (1..32px) ----
    def draw_stroke(self, x0: float, y0: float, x1: float, y1: float,
                    rgb: tuple[int, int, int], size: int = 3, aa: bool = True):
        """
        Draw a smooth continuous stroke from (x0, y0) to (x1, y1) in image pixels.
        Uses exact point-to-segment distance field for buttery-smooth anti-aliasing
        (or crisp hard edges when aa=False) and uploads only the dirty bounding box.
        """
        if self.w <= 0 or self.h <= 0:
            return
        rad = max(0.5, size * 0.5)
        pad = int(math.ceil(rad + (1.5 if aa else 0.5)))
        min_x = max(0, int(math.floor(min(x0, x1))) - pad)
        max_x = min(self.w - 1, int(math.ceil(max(x0, x1))) + pad)
        min_y = max(0, int(math.floor(min(y0, y1))) - pad)
        max_y = min(self.h - 1, int(math.ceil(max(y0, y1))) + pad)
        if min_x > max_x or min_y > max_y:
            return

        dx = x1 - x0
        dy = y1 - y0
        seg_len2 = dx * dx + dy * dy
        sr, sg, sb = rgb
        rgba = self.rgba
        w = self.w
        outer_r = rad + (0.65 if aa else 0.0)
        outer_r2 = outer_r * outer_r
        inner_r = max(0.0, rad - 0.65)
        inner_r2 = inner_r * inner_r
        aa_span = max(0.001, outer_r - inner_r)

        for py in range(min_y, max_y + 1):
            row_off = py * w * 4
            py_c = py + 0.5
            for px in range(min_x, max_x + 1):
                px_c = px + 0.5
                if seg_len2 <= 1e-6:
                    ddx = px_c - x0
                    ddy = py_c - y0
                else:
                    t = ((px_c - x0) * dx + (py_c - y0) * dy) / seg_len2
                    if t < 0.0:
                        t = 0.0
                    elif t > 1.0:
                        t = 1.0
                    ddx = px_c - (x0 + t * dx)
                    ddy = py_c - (y0 + t * dy)
                d2 = ddx * ddx + ddy * ddy
                if d2 > outer_r2:
                    continue
                off = row_off + px * 4
                if not aa or d2 <= inner_r2:
                    rgba[off] = sr
                    rgba[off + 1] = sg
                    rgba[off + 2] = sb
                    rgba[off + 3] = 255
                else:
                    d = math.sqrt(d2)
                    cov = (outer_r - d) / aa_span
                    if cov <= 0.0:
                        continue
                    if cov >= 1.0:
                        rgba[off] = sr
                        rgba[off + 1] = sg
                        rgba[off + 2] = sb
                        rgba[off + 3] = 255
                    else:
                        inv = 1.0 - cov
                        rgba[off] = int(sr * cov + rgba[off] * inv + 0.5)
                        rgba[off + 1] = int(sg * cov + rgba[off + 1] * inv + 0.5)
                        rgba[off + 2] = int(sb * cov + rgba[off + 2] * inv + 0.5)
                        rgba[off + 3] = min(255, int(255 * cov + rgba[off + 3] * inv + 0.5))

        self.dirty = True
        self.upload_rect(min_x, min_y, max_x - min_x + 1, max_y - min_y + 1)

    # ---- Save & Save As (PNG / JPG / BMP) ----
    def save(self, target_path: str = None) -> tuple[bool, str]:
        out_path = target_path or self.path
        if not out_path:
            return False, "No output path"
        ext = os.path.splitext(out_path)[1].lower()
        if ext not in (".png", ".jpg", ".jpeg", ".bmp"):
            out_path += ".png"
            ext = ".png"

        raw = (ctypes.c_uint8 * len(self.rgba)).from_buffer(self.rgba)
        surf = self.sdl.SDL_CreateRGBSurfaceWithFormatFrom(
            ctypes.byref(raw), self.w, self.h, 32, self.w * 4, SDL_PIXELFORMAT_ABGR8888
        )
        if not surf:
            return False, "Surface creation failed"

        tmp_path = out_path + ".fe_tmp"
        rc = -1
        try:
            def _write(p: str) -> int:
                bp = p.encode("utf-8", "ignore")
                if ext in (".jpg", ".jpeg"):
                    return self.img.IMG_SaveJPG(surf, bp, 92)
                if ext == ".bmp":
                    rw = self.sdl.SDL_RWFromFile(bp, b"wb")
                    if not rw:
                        return -1
                    return self.sdl.SDL_SaveBMP_RW(surf, rw, 1)
                return self.img.IMG_SavePNG(surf, bp)

            rc = _write(tmp_path)
            if rc == 0:
                try:
                    os.replace(tmp_path, out_path)
                except OSError:
                    if os.path.exists(tmp_path):
                        os.remove(tmp_path)
                    rc = _write(out_path)
            else:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
                rc = _write(out_path)
        finally:
            self.sdl.SDL_FreeSurface(surf)

        if rc != 0:
            return False, f"Failed to save {os.path.basename(out_path)}"
        self.path = out_path
        self.dirty = False
        return True, f"Saved {os.path.basename(out_path)}"
