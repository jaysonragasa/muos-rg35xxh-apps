#!/usr/bin/env python3
"""Mali-G31 OpenGL ES 2.0 Full-Screen Ocean & Auto-Hiding HUD Renderer (Zero Per-Frame Allocations)."""

from array import array
from collections import OrderedDict
import ctypes
import os

from sea_core.coast_terrain import COAST_H, COAST_W, build_or_load_coast_maps
from sea_core.constants import MAX_EDDIES, MAX_RIPPLES, SCREEN_H, SCREEN_W
from sea_core.shaders import (
    COAST_FRAG_SRC,
    HUD_FRAG_SRC,
    HUD_VERT_SRC,
    LUT_SIZE,
    OCEAN_FRAG_SRC,
    OCEAN_VERT_SRC,
    build_or_load_noise_lut,
)

sdl = ctypes.CDLL("libSDL2-2.0.so.0")
ttf = ctypes.CDLL("libSDL2_ttf-2.0.so.0")
gles = ctypes.CDLL("libGLESv2.so.2")


class SDL_Color(ctypes.Structure):
    _fields_ = [("r", ctypes.c_uint8), ("g", ctypes.c_uint8),
                ("b", ctypes.c_uint8), ("a", ctypes.c_uint8)]


class SDL_Surface(ctypes.Structure):
    _fields_ = [
        ("flags", ctypes.c_uint32),
        ("format", ctypes.c_void_p),
        ("w", ctypes.c_int),
        ("h", ctypes.c_int),
        ("pitch", ctypes.c_int),
        ("pixels", ctypes.c_void_p),
        ("userdata", ctypes.c_void_p),
        ("locked", ctypes.c_int),
        ("list_blitmap", ctypes.c_void_p),
        ("clip_rect", ctypes.c_int * 4),
        ("map", ctypes.c_void_p),
        ("refcount", ctypes.c_int),
    ]


class SDL_Event(ctypes.Structure):
    _fields_ = [("raw", ctypes.c_uint8 * 64)]


# SDL2 bindings
sdl.SDL_Init.argtypes = [ctypes.c_uint32]
sdl.SDL_Init.restype = ctypes.c_int
sdl.SDL_Quit.restype = None
sdl.SDL_GL_SetAttribute.argtypes = [ctypes.c_int, ctypes.c_int]
sdl.SDL_GL_SetSwapInterval.argtypes = [ctypes.c_int]
sdl.SDL_GL_CreateContext.argtypes = [ctypes.c_void_p]
sdl.SDL_GL_CreateContext.restype = ctypes.c_void_p
sdl.SDL_GL_DeleteContext.argtypes = [ctypes.c_void_p]
sdl.SDL_GL_SwapWindow.argtypes = [ctypes.c_void_p]
sdl.SDL_CreateWindow.argtypes = [
    ctypes.c_char_p, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, ctypes.c_int, ctypes.c_uint32,
]
sdl.SDL_CreateWindow.restype = ctypes.c_void_p
sdl.SDL_DestroyWindow.argtypes = [ctypes.c_void_p]
sdl.SDL_ShowCursor.argtypes = [ctypes.c_int]
sdl.SDL_PollEvent.argtypes = [ctypes.c_void_p]
sdl.SDL_PollEvent.restype = ctypes.c_int
sdl.SDL_FreeSurface.argtypes = [ctypes.c_void_p]
sdl.SDL_ConvertSurfaceFormat.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32]
sdl.SDL_ConvertSurfaceFormat.restype = ctypes.c_void_p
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

# GLES2 bindings
gles.glCreateShader.argtypes = [ctypes.c_uint]
gles.glCreateShader.restype = ctypes.c_uint
gles.glShaderSource.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.POINTER(ctypes.c_char_p), ctypes.c_void_p]
gles.glCompileShader.argtypes = [ctypes.c_uint]
gles.glGetShaderiv.argtypes = [ctypes.c_uint, ctypes.c_uint, ctypes.POINTER(ctypes.c_int)]
gles.glGetShaderInfoLog.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.POINTER(ctypes.c_int), ctypes.c_char_p]
gles.glDeleteShader.argtypes = [ctypes.c_uint]
gles.glCreateProgram.restype = ctypes.c_uint
gles.glAttachShader.argtypes = [ctypes.c_uint, ctypes.c_uint]
gles.glLinkProgram.argtypes = [ctypes.c_uint]
gles.glGetProgramiv.argtypes = [ctypes.c_uint, ctypes.c_uint, ctypes.POINTER(ctypes.c_int)]
gles.glGetProgramInfoLog.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.POINTER(ctypes.c_int), ctypes.c_char_p]
gles.glDeleteProgram.argtypes = [ctypes.c_uint]
gles.glUseProgram.argtypes = [ctypes.c_uint]
gles.glGenBuffers.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_uint)]
gles.glDeleteBuffers.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_uint)]
gles.glBindBuffer.argtypes = [ctypes.c_uint, ctypes.c_uint]
gles.glBufferData.argtypes = [ctypes.c_uint, ctypes.c_ssize_t, ctypes.c_void_p, ctypes.c_uint]
gles.glBufferSubData.argtypes = [ctypes.c_uint, ctypes.c_ssize_t, ctypes.c_ssize_t, ctypes.c_void_p]
gles.glGenTextures.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_uint)]
gles.glDeleteTextures.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_uint)]
gles.glBindTexture.argtypes = [ctypes.c_uint, ctypes.c_uint]
gles.glTexImage2D.argtypes = [
    ctypes.c_uint, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p,
]
gles.glTexParameteri.argtypes = [ctypes.c_uint, ctypes.c_uint, ctypes.c_int]
gles.glPixelStorei.argtypes = [ctypes.c_uint, ctypes.c_int]
gles.glGetAttribLocation.argtypes = [ctypes.c_uint, ctypes.c_char_p]
gles.glGetAttribLocation.restype = ctypes.c_int
gles.glEnableVertexAttribArray.argtypes = [ctypes.c_uint]
gles.glDisableVertexAttribArray.argtypes = [ctypes.c_uint]
gles.glVertexAttribPointer.argtypes = [
    ctypes.c_uint, ctypes.c_int, ctypes.c_uint, ctypes.c_ubyte, ctypes.c_int, ctypes.c_void_p
]
gles.glGetUniformLocation.argtypes = [ctypes.c_uint, ctypes.c_char_p]
gles.glGetUniformLocation.restype = ctypes.c_int
gles.glUniform1i.argtypes = [ctypes.c_int, ctypes.c_int]
gles.glUniform1f.argtypes = [ctypes.c_int, ctypes.c_float]
gles.glUniform2f.argtypes = [ctypes.c_int, ctypes.c_float, ctypes.c_float]
gles.glUniform3f.argtypes = [ctypes.c_int, ctypes.c_float, ctypes.c_float, ctypes.c_float]
gles.glUniform4f.argtypes = [ctypes.c_int, ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float]
gles.glUniform4fv.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
gles.glActiveTexture.argtypes = [ctypes.c_uint]
gles.glViewport.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
gles.glClearColor.argtypes = [ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float]
gles.glClear.argtypes = [ctypes.c_uint]
gles.glEnable.argtypes = [ctypes.c_uint]
gles.glDisable.argtypes = [ctypes.c_uint]
gles.glBlendFunc.argtypes = [ctypes.c_uint, ctypes.c_uint]
gles.glDrawArrays.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.c_int]

GL_COLOR_BUFFER_BIT   = 0x4000
GL_ARRAY_BUFFER       = 0x8892
GL_STATIC_DRAW        = 0x88E4
GL_DYNAMIC_DRAW       = 0x88E8
GL_FLOAT              = 0x1406
GL_UNSIGNED_BYTE      = 0x1401
GL_TRIANGLES          = 0x0004
GL_TRIANGLE_STRIP     = 0x0005
GL_VERTEX_SHADER      = 0x8B31
GL_FRAGMENT_SHADER    = 0x8B30
GL_COMPILE_STATUS     = 0x8B81
GL_LINK_STATUS        = 0x8B82
GL_BLEND              = 0x0BE2
GL_SRC_ALPHA          = 0x0302
GL_ONE_MINUS_SRC_ALPHA = 0x0303
GL_TEXTURE_2D         = 0x0DE1
GL_TEXTURE0           = 0x84C0
GL_TEXTURE1           = 0x84C1
GL_TEXTURE2           = 0x84C2
GL_RGBA               = 0x1908
GL_TEXTURE_MIN_FILTER = 0x2801
GL_TEXTURE_MAG_FILTER = 0x2800
GL_TEXTURE_WRAP_S     = 0x2802
GL_TEXTURE_WRAP_T     = 0x2803
GL_LINEAR             = 0x2601
GL_REPEAT             = 0x2901
GL_CLAMP_TO_EDGE      = 0x812F
GL_UNPACK_ALIGNMENT   = 0x0CF5

SDL_PIXELFORMAT_ABGR8888 = 0x16762004

FONT_BOLD_CANDS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/liberation/LiberationSans-Bold.ttf",
]
FONT_REG_CANDS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/liberation/LiberationSans-Regular.ttf",
]


def _pick_font(cands: list[str]) -> bytes:
    for p in cands:
        if os.path.isfile(p):
            return p.encode("utf-8")
    return cands[-1].encode("utf-8")


def _compile_shader(src: bytes, kind: int) -> int:
    sh = gles.glCreateShader(kind)
    ptr = ctypes.c_char_p(src)
    gles.glShaderSource(sh, 1, ctypes.byref(ptr), None)
    gles.glCompileShader(sh)
    ok = ctypes.c_int(0)
    gles.glGetShaderiv(sh, GL_COMPILE_STATUS, ctypes.byref(ok))
    if not ok.value:
        buf = ctypes.create_string_buffer(2048)
        gles.glGetShaderInfoLog(sh, 2048, None, buf)
        raise RuntimeError(f"Shader compile failed: {buf.value.decode('utf-8', 'ignore')}")
    return sh


def _link_program(vsrc: bytes, fsrc: bytes) -> int:
    vs = _compile_shader(vsrc, GL_VERTEX_SHADER)
    fs = _compile_shader(fsrc, GL_FRAGMENT_SHADER)
    prog = gles.glCreateProgram()
    gles.glAttachShader(prog, vs)
    gles.glAttachShader(prog, fs)
    gles.glLinkProgram(prog)
    ok = ctypes.c_int(0)
    gles.glGetProgramiv(prog, GL_LINK_STATUS, ctypes.byref(ok))
    gles.glDeleteShader(vs)
    gles.glDeleteShader(fs)
    if not ok.value:
        buf = ctypes.create_string_buffer(2048)
        gles.glGetProgramInfoLog(prog, 2048, None, buf)
        raise RuntimeError(f"Program link failed: {buf.value.decode('utf-8', 'ignore')}")
    return prog


class SeaGLEngine:
    """Zero-allocation OpenGL ES 2.0 Ocean Simulator & HUD Renderer."""

    def __init__(self, create_window: bool = True):
        self.win = None
        self.gl_ctx = None
        self._owns_sdl = create_window

        if create_window:
            sdl.SDL_Init(0x20 | 0x200)  # VIDEO | JOYSTICK
            ttf.TTF_Init()
            sdl.SDL_GL_SetAttribute(21, 4)  # SDL_GL_CONTEXT_PROFILE_ES
            sdl.SDL_GL_SetAttribute(17, 2)  # MAJOR = 2
            sdl.SDL_GL_SetAttribute(18, 0)  # MINOR = 0
            sdl.SDL_GL_SetAttribute(5, 1)   # DOUBLEBUFFER
            self.win = sdl.SDL_CreateWindow(
                b"Sea Simulator", 0x1FFF0000, 0x1FFF0000, SCREEN_W, SCREEN_H, 0x00000002 | 0x00000004
            )
            self.gl_ctx = sdl.SDL_GL_CreateContext(self.win)
            sdl.SDL_GL_SetSwapInterval(1)
            sdl.SDL_ShowCursor(0)
        else:
            ttf.TTF_Init()

        # Fonts for sleek translucent HUD
        fb = _pick_font(FONT_BOLD_CANDS)
        fr = _pick_font(FONT_REG_CANDS)
        self.f_h1 = ttf.TTF_OpenFont(fb, 18)
        self.f_body = ttf.TTF_OpenFont(fr, 13)
        self.f_micro = ttf.TTF_OpenFont(fb, 11)
        self._fonts = [self.f_h1, self.f_body, self.f_micro]
        self._text_cache: OrderedDict[tuple[int, str], tuple[int, int, int]] = OrderedDict()

        # Compile Ocean, Coastal Cove & HUD shader programs
        self.ocean_prog = _link_program(OCEAN_VERT_SRC, OCEAN_FRAG_SRC)
        self.coast_prog = _link_program(OCEAN_VERT_SRC, COAST_FRAG_SRC)
        self.hud_prog = _link_program(HUD_VERT_SRC, HUD_FRAG_SRC)

        self._ocean_u = self._cache_sea_uniforms(self.ocean_prog, is_coast=False)
        self._coast_u = self._cache_sea_uniforms(self.coast_prog, is_coast=True)

        # Cache HUD shader locations
        self.a_hud_pos = gles.glGetAttribLocation(self.hud_prog, b"a_pos")
        self.a_hud_uv = gles.glGetAttribLocation(self.hud_prog, b"a_uv")
        self.u_hud_res = gles.glGetUniformLocation(self.hud_prog, b"u_res")
        self.u_hud_tex = gles.glGetUniformLocation(self.hud_prog, b"u_tex")
        self.u_hud_col = gles.glGetUniformLocation(self.hud_prog, b"u_col")
        self.u_hud_use_tex = gles.glGetUniformLocation(self.hud_prog, b"u_use_tex")

        # Persistent reusable VBOs (zero per-frame allocations!)
        vbos = (ctypes.c_uint * 2)()
        gles.glGenBuffers(2, vbos)
        self.quad_vbo = vbos[0]
        self.hud_vbo = vbos[1]

        quad_verts = (ctypes.c_float * 8)(-1.0, -1.0, 1.0, -1.0, -1.0, 1.0, 1.0, 1.0)
        gles.glBindBuffer(GL_ARRAY_BUFFER, self.quad_vbo)
        gles.glBufferData(GL_ARRAY_BUFFER, ctypes.sizeof(quad_verts), quad_verts, GL_STATIC_DRAW)

        self._hud_buf = (ctypes.c_float * 24)()
        gles.glBindBuffer(GL_ARRAY_BUFFER, self.hud_vbo)
        gles.glBufferData(GL_ARRAY_BUFFER, ctypes.sizeof(self._hud_buf), None, GL_DYNAMIC_DRAW)

        # Reusable uniform float arrays for eddies & ripples
        self._eddy_arr = (ctypes.c_float * (MAX_EDDIES * 4))()
        self._ripple_arr = (ctypes.c_float * (MAX_RIPPLES * 4))()

        # Upload seamless 128x128 RGBA Ocean Noise LUT + 320x240 Coastal Cove Terrain Maps
        tex_ids = (ctypes.c_uint * 3)()
        gles.glGenTextures(3, tex_ids)
        self.noise_tex = tex_ids[0]
        self.land_col_tex = tex_ids[1]
        self.land_msk_tex = tex_ids[2]

        lut_bytes = build_or_load_noise_lut()
        gles.glBindTexture(GL_TEXTURE_2D, self.noise_tex)
        gles.glPixelStorei(GL_UNPACK_ALIGNMENT, 1)
        gles.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR)
        gles.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
        gles.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_REPEAT)
        gles.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_REPEAT)
        gles.glTexImage2D(
            GL_TEXTURE_2D, 0, GL_RGBA, LUT_SIZE, LUT_SIZE, 0,
            GL_RGBA, GL_UNSIGNED_BYTE, lut_bytes,
        )

        coast_col_b, coast_msk_b = build_or_load_coast_maps()
        for tid, raw_b in ((self.land_col_tex, coast_col_b), (self.land_msk_tex, coast_msk_b)):
            gles.glBindTexture(GL_TEXTURE_2D, tid)
            gles.glPixelStorei(GL_UNPACK_ALIGNMENT, 1)
            gles.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR)
            gles.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
            gles.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE)
            gles.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)
            gles.glTexImage2D(
                GL_TEXTURE_2D, 0, GL_RGBA, COAST_W, COAST_H, 0,
                GL_RGBA, GL_UNSIGNED_BYTE, raw_b,
            )

        gles.glViewport(0, 0, SCREEN_W, SCREEN_H)
        gles.glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)

    def _cache_sea_uniforms(self, prog: int, is_coast: bool) -> dict:
        u = {
            "a_pos": gles.glGetAttribLocation(prog, b"a_pos"),
            "u_noise_tex": gles.glGetUniformLocation(prog, b"u_noise_tex"),
            "u_res": gles.glGetUniformLocation(prog, b"u_res"),
            "u_time": gles.glGetUniformLocation(prog, b"u_time"),
            "u_chop": gles.glGetUniformLocation(prog, b"u_chop"),
            "u_rogue": gles.glGetUniformLocation(prog, b"u_rogue"),
            "u_pixel_scale": gles.glGetUniformLocation(prog, b"u_pixel_scale"),
            "u_foam_bias": gles.glGetUniformLocation(prog, b"u_foam_bias"),
            "u_biolum": gles.glGetUniformLocation(prog, b"u_biolum"),
            "u_col_deep": gles.glGetUniformLocation(prog, b"u_col_deep"),
            "u_col_mid": gles.glGetUniformLocation(prog, b"u_col_mid"),
            "u_col_sub": gles.glGetUniformLocation(prog, b"u_col_sub"),
            "u_col_foam": gles.glGetUniformLocation(prog, b"u_col_foam"),
            "u_col_spec": gles.glGetUniformLocation(prog, b"u_col_spec"),
            "u_sun_dir": gles.glGetUniformLocation(prog, b"u_sun_dir"),
            "u_eddies": gles.glGetUniformLocation(prog, b"u_eddies"),
            "u_ripples": gles.glGetUniformLocation(prog, b"u_ripples"),
            "u_cursor": gles.glGetUniformLocation(prog, b"u_cursor"),
        }
        if is_coast:
            u["u_land_col"] = gles.glGetUniformLocation(prog, b"u_land_col")
            u["u_land_mask"] = gles.glGetUniformLocation(prog, b"u_land_mask")
            u["u_land_tint"] = gles.glGetUniformLocation(prog, b"u_land_tint")
        return u

    def render_ocean(self, sim, theme, pixel_scale: float):
        """Render one full 640x480 top-down Coastal Cove or Open-Ocean frame on Mali-G31."""
        # Always clear Mali-G31 tile buffer every frame (thermal & artifact safety!)
        gles.glClearColor(theme.col_deep[0], theme.col_deep[1], theme.col_deep[2], 1.0)
        gles.glClear(GL_COLOR_BUFFER_BIT)
        gles.glDisable(GL_BLEND)

        is_coast = bool(getattr(theme, "coast_mode", False))
        prog = self.coast_prog if is_coast else self.ocean_prog
        u = self._coast_u if is_coast else self._ocean_u

        gles.glUseProgram(prog)
        gles.glActiveTexture(GL_TEXTURE0)
        gles.glBindTexture(GL_TEXTURE_2D, self.noise_tex)
        gles.glUniform1i(u["u_noise_tex"], 0)
        if is_coast:
            gles.glActiveTexture(GL_TEXTURE1)
            gles.glBindTexture(GL_TEXTURE_2D, self.land_col_tex)
            gles.glUniform1i(u["u_land_col"], 1)
            gles.glActiveTexture(GL_TEXTURE2)
            gles.glBindTexture(GL_TEXTURE_2D, self.land_msk_tex)
            gles.glUniform1i(u["u_land_mask"], 2)
            gles.glUniform3f(u["u_land_tint"], *theme.land_tint)
            gles.glActiveTexture(GL_TEXTURE0)

        gles.glUniform2f(u["u_res"], float(SCREEN_W), float(SCREEN_H))
        gles.glUniform1f(u["u_time"], float(sim.t))
        gles.glUniform1f(u["u_chop"], float(sim.chop))
        gles.glUniform1f(u["u_rogue"], float(sim.rogue_energy))
        gles.glUniform1f(u["u_pixel_scale"], float(pixel_scale))
        gles.glUniform1f(u["u_foam_bias"], float(theme.foam_bias))
        gles.glUniform1f(u["u_biolum"], float(theme.biolum))

        gles.glUniform3f(u["u_col_deep"], *theme.col_deep)
        gles.glUniform3f(u["u_col_mid"], *theme.col_mid)
        gles.glUniform3f(u["u_col_sub"], *theme.col_sub)
        gles.glUniform3f(u["u_col_foam"], *theme.col_foam)
        gles.glUniform3f(u["u_col_spec"], *theme.col_spec)
        gles.glUniform3f(u["u_sun_dir"], *theme.sun_dir)

        ea = self._eddy_arr
        for i, e in enumerate(sim.eddies):
            b = i * 4
            ea[b], ea[b + 1], ea[b + 2], ea[b + 3] = e[0], e[1], e[2], e[3]
        gles.glUniform4fv(u["u_eddies"], MAX_EDDIES, ea)

        ra = self._ripple_arr
        for i, rp in enumerate(sim.ripples):
            b = i * 4
            ra[b], ra[b + 1], ra[b + 2], ra[b + 3] = rp[0], rp[1], rp[2], rp[3]
        gles.glUniform4fv(u["u_ripples"], MAX_RIPPLES, ra)

        cur_a = max(0.0, min(1.0, 1.0 - max(0.0, sim.cur_idle_t - 1.2))) if sim.cur_active else 0.0
        gles.glUniform3f(u["u_cursor"], float(sim.cur_x), float(sim.cur_y), float(cur_a))

        gles.glBindBuffer(GL_ARRAY_BUFFER, self.quad_vbo)
        gles.glEnableVertexAttribArray(u["a_pos"])
        gles.glVertexAttribPointer(u["a_pos"], 2, GL_FLOAT, 0, 8, ctypes.c_void_p(0))
        gles.glDrawArrays(GL_TRIANGLE_STRIP, 0, 4)
        gles.glDisableVertexAttribArray(u["a_pos"])

    # ---- Lightweight 2D HUD Pass ----
    def begin_hud(self):
        gles.glEnable(GL_BLEND)
        gles.glUseProgram(self.hud_prog)
        gles.glUniform2f(self.u_hud_res, float(SCREEN_W), float(SCREEN_H))
        gles.glUniform1i(self.u_hud_tex, 0)
        gles.glBindBuffer(GL_ARRAY_BUFFER, self.hud_vbo)
        gles.glEnableVertexAttribArray(self.a_hud_pos)
        gles.glEnableVertexAttribArray(self.a_hud_uv)
        gles.glVertexAttribPointer(self.a_hud_pos, 2, GL_FLOAT, 0, 16, ctypes.c_void_p(0))
        gles.glVertexAttribPointer(self.a_hud_uv, 2, GL_FLOAT, 0, 16, ctypes.c_void_p(8))

    def end_hud(self):
        gles.glDisableVertexAttribArray(self.a_hud_pos)
        gles.glDisableVertexAttribArray(self.a_hud_uv)
        gles.glDisable(GL_BLEND)

    def _draw_quad_2d(self, x: float, y: float, w: float, h: float):
        x2, y2 = x + w, y + h
        b = self._hud_buf
        b[0],  b[1],  b[2],  b[3]  = x,  y,  0.0, 0.0
        b[4],  b[5],  b[6],  b[7]  = x2, y,  1.0, 0.0
        b[8],  b[9],  b[10], b[11] = x2, y2, 1.0, 1.0
        b[12], b[13], b[14], b[15] = x,  y,  0.0, 0.0
        b[16], b[17], b[18], b[19] = x2, y2, 1.0, 1.0
        b[20], b[21], b[22], b[23] = x,  y2, 0.0, 1.0
        gles.glBufferSubData(GL_ARRAY_BUFFER, 0, ctypes.sizeof(b), b)
        gles.glDrawArrays(GL_TRIANGLES, 0, 6)

    def hud_rect(self, x: float, y: float, w: float, h: float, rgba: tuple[float, float, float, float]):
        gles.glUniform1f(self.u_hud_use_tex, 0.0)
        gles.glUniform4f(self.u_hud_col, *rgba)
        self._draw_quad_2d(x, y, w, h)

    def hud_text(self, text: str, x: float, y: float, font, rgba=(1.0, 1.0, 1.0, 1.0), align: str = "left"):
        if not text or not font:
            return
        key = (font, text)
        entry = self._text_cache.get(key)
        if entry is not None:
            self._text_cache.move_to_end(key)
            tex, tw, th = entry
        else:
            surf_p = ttf.TTF_RenderUTF8_Blended(font, text.encode("utf-8", "ignore"), SDL_Color(255, 255, 255, 255))
            if not surf_p:
                return
            conv_p = sdl.SDL_ConvertSurfaceFormat(surf_p, SDL_PIXELFORMAT_ABGR8888, 0)
            sdl.SDL_FreeSurface(surf_p)
            if not conv_p:
                return
            surf = ctypes.cast(conv_p, ctypes.POINTER(SDL_Surface)).contents
            tw, th = surf.w, surf.h
            tid = ctypes.c_uint(0)
            gles.glGenTextures(1, ctypes.byref(tid))
            tex = tid.value
            gles.glBindTexture(GL_TEXTURE_2D, tex)
            gles.glPixelStorei(GL_UNPACK_ALIGNMENT, 1)
            gles.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR)
            gles.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
            gles.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE)
            gles.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)
            gles.glTexImage2D(
                GL_TEXTURE_2D, 0, GL_RGBA, tw, th, 0,
                GL_RGBA, GL_UNSIGNED_BYTE, surf.pixels,
            )
            sdl.SDL_FreeSurface(conv_p)
            self._text_cache[key] = (tex, tw, th)
            while len(self._text_cache) > 80:
                _, (otex, _, _) = self._text_cache.popitem(last=False)
                t_del = ctypes.c_uint(otex)
                gles.glDeleteTextures(1, ctypes.byref(t_del))

        dx, dy = float(x), float(y)
        if align == "center":
            dx -= tw * 0.5
        elif align == "right":
            dx -= tw
        gles.glActiveTexture(GL_TEXTURE0)
        gles.glBindTexture(GL_TEXTURE_2D, tex)
        gles.glUniform1f(self.u_hud_use_tex, 1.0)
        gles.glUniform4f(self.u_hud_col, *rgba)
        self._draw_quad_2d(dx, dy, float(tw), float(th))

    def present(self):
        if self.win:
            sdl.SDL_GL_SwapWindow(self.win)

    def shutdown(self):
        for _, (tex, _, _) in list(self._text_cache.items()):
            t_del = ctypes.c_uint(tex)
            gles.glDeleteTextures(1, ctypes.byref(t_del))
        self._text_cache.clear()
        tex_del = (ctypes.c_uint * 3)(self.noise_tex, self.land_col_tex, self.land_msk_tex)
        gles.glDeleteTextures(3, tex_del)
        vbos = (ctypes.c_uint * 2)(self.quad_vbo, self.hud_vbo)
        gles.glDeleteBuffers(2, vbos)
        gles.glDeleteProgram(self.ocean_prog)
        gles.glDeleteProgram(self.coast_prog)
        gles.glDeleteProgram(self.hud_prog)
        for f in self._fonts:
            if f:
                ttf.TTF_CloseFont(f)
        if self.gl_ctx:
            sdl.SDL_GL_DeleteContext(self.gl_ctx)
        if self.win:
            sdl.SDL_DestroyWindow(self.win)
        ttf.TTF_Quit()
        if self._owns_sdl:
            sdl.SDL_Quit()
