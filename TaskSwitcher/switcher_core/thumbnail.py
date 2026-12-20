#!/usr/bin/env python3
"""Fast zero-dependency SDL2 thumbnail capture helper for ALT+TAB Task Switcher cards."""

import ctypes
import os


def capture_sdl_thumbnail(sdl_lib, renderer, thumb_path: str, w: int = 640, h: int = 480) -> bool:
    """
    Capture the current SDL2 renderer backbuffer into a compact BMP file (<10ms on RG35XX H).
    Safe no-op if anything fails; never blocks app teardown.
    """
    if not renderer or not thumb_path:
        return False
    try:
        os.makedirs(os.path.dirname(thumb_path), exist_ok=True)
        # SDL_PIXELFORMAT_ABGR8888 = 0x16762004, RGB24 = 0x17101803 (smaller & faster BMP!)
        SDL_PIXELFORMAT_RGB24 = 0x17101803
        sdl_lib.SDL_CreateRGBSurfaceWithFormat.argtypes = [
            ctypes.c_uint32, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint32
        ]
        sdl_lib.SDL_CreateRGBSurfaceWithFormat.restype = ctypes.c_void_p
        sdl_lib.SDL_RenderReadPixels.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_int
        ]
        sdl_lib.SDL_RenderReadPixels.restype = ctypes.c_int
        sdl_lib.SDL_RWFromFile.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
        sdl_lib.SDL_RWFromFile.restype = ctypes.c_void_p
        sdl_lib.SDL_SaveBMP_RW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int]
        sdl_lib.SDL_SaveBMP_RW.restype = ctypes.c_int
        sdl_lib.SDL_FreeSurface.argtypes = [ctypes.c_void_p]

        class _SurfHead(ctypes.Structure):
            _fields_ = [
                ("flags", ctypes.c_uint32), ("format", ctypes.c_void_p),
                ("w", ctypes.c_int), ("h", ctypes.c_int), ("pitch", ctypes.c_int),
                ("pixels", ctypes.c_void_p),
            ]

        surf = sdl_lib.SDL_CreateRGBSurfaceWithFormat(0, w, h, 24, SDL_PIXELFORMAT_RGB24)
        if not surf:
            return False
        sh = ctypes.cast(surf, ctypes.POINTER(_SurfHead)).contents
        rc = sdl_lib.SDL_RenderReadPixels(renderer, None, SDL_PIXELFORMAT_RGB24, sh.pixels, sh.pitch)
        ok = False
        if rc == 0:
            tmp = thumb_path + ".tmp"
            rw = sdl_lib.SDL_RWFromFile(tmp.encode("utf-8"), b"wb")
            if rw and sdl_lib.SDL_SaveBMP_RW(surf, rw, 1) == 0:
                os.replace(tmp, thumb_path)
                ok = True
        sdl_lib.SDL_FreeSurface(surf)
        return ok
    except Exception:
        return False
