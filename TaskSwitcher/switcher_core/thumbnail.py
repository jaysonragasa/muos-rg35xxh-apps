#!/usr/bin/env python3
"""
Fast zero-GPU-stall /dev/fb0 thumbnail capture for ALT+TAB Task Switcher cards.

Reads directly from Allwinner H700 /dev/fb0 (skipping Mali-G31 SDL_RenderReadPixels
completely so the GLES2 driver state is never disturbed!) and writes a compact 320x240 BMP.
"""

import os
import re
import struct

_CROP_RE = re.compile(r"crop\[\s*\d+,\s*(\d+),")


def _active_fb0_y_offset() -> int:
    try:
        with open("/sys/class/disp/disp/attr/sys", "r", encoding="utf-8", errors="ignore") as f:
            m = _CROP_RE.search(f.read())
            if m:
                return int(m.group(1))
    except OSError:
        pass
    return 0


def capture_fb0_thumbnail(thumb_path: str) -> bool:
    """Capture active 640x480 /dev/fb0 frame -> 320x240 BGR24 BMP (<6ms, zero Mali touch)."""
    if not thumb_path or not os.path.exists("/dev/fb0"):
        return False
    try:
        os.makedirs(os.path.dirname(thumb_path), exist_ok=True)
        y_off = _active_fb0_y_offset()
        byte_off = (480 if y_off >= 480 else 0) * 640 * 4
        with open("/dev/fb0", "rb") as fb:
            fb.seek(byte_off)
            raw = fb.read(640 * 480 * 4)
        if len(raw) < 640 * 480 * 4:
            return False

        # Fast 2x2 subsampled 320x240 bottom-up BGR24 BMP (stride 960, already 4-byte aligned!)
        tw, th = 320, 240
        img_sz = tw * th * 3
        pixels = bytearray(img_sz)
        dst = 0
        for ty in range(th - 1, -1, -1):
            row_start = (ty * 2) * 640 * 4
            row = raw[row_start : row_start + 640 * 4]
            # Every 2nd pixel (step 8 bytes): B, G, R are bytes 0, 1, 2 in BGRA
            pixels[dst : dst + tw * 3 : 3] = row[0::8]
            pixels[dst + 1 : dst + tw * 3 : 3] = row[1::8]
            pixels[dst + 2 : dst + tw * 3 : 3] = row[2::8]
            dst += tw * 3

        hdr = struct.pack(
            "<2sIHHI IIIHHIIIIII",
            b"BM", 54 + img_sz, 0, 0, 54,
            40, tw, th, 1, 24, 0, img_sz, 2835, 2835, 0, 0,
        )
        tmp = thumb_path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(hdr)
            f.write(pixels)
        os.replace(tmp, thumb_path)
        return True
    except Exception:
        return False
