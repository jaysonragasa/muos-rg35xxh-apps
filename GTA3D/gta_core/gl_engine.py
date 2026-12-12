#!/usr/bin/env python3
"""Mali-G31 Hardware OpenGL ES 2.0 Renderer: Lit 3D World/Entity Pipeline + 2D HUD/Text Pipeline."""

from array import array
from collections import OrderedDict
import ctypes
import math
import os

from gta_core.constants import SCREEN_H, SCREEN_W
from gta_core.math3d import Mat4, mat4_identity, mat4_mul, mat4_trs_yaw, mat4_trs_yaw_pitch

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


# SDL2 prototypes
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
sdl.SDL_JoystickGetButton.argtypes = [ctypes.c_void_p, ctypes.c_int]
sdl.SDL_JoystickGetButton.restype = ctypes.c_uint8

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

# GLES2 prototypes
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
gles.glUniformMatrix4fv.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_ubyte, ctypes.c_void_p]
gles.glActiveTexture.argtypes = [ctypes.c_uint]
gles.glViewport.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
gles.glClearColor.argtypes = [ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float]
gles.glClear.argtypes = [ctypes.c_uint]
gles.glEnable.argtypes = [ctypes.c_uint]
gles.glDisable.argtypes = [ctypes.c_uint]
gles.glBlendFunc.argtypes = [ctypes.c_uint, ctypes.c_uint]
gles.glCullFace.argtypes = [ctypes.c_uint]
gles.glDepthFunc.argtypes = [ctypes.c_uint]
gles.glDrawArrays.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.c_int]
gles.glLineWidth.argtypes = [ctypes.c_float]

# GL constants
GL_DEPTH_BUFFER_BIT = 0x0100
GL_COLOR_BUFFER_BIT = 0x4000
GL_LINES            = 0x0001
GL_TRIANGLES        = 0x0004
GL_TRIANGLE_STRIP   = 0x0005
GL_VERTEX_SHADER    = 0x8B31
GL_FRAGMENT_SHADER  = 0x8B30
GL_COMPILE_STATUS   = 0x8B81
GL_LINK_STATUS      = 0x8B82
GL_ARRAY_BUFFER     = 0x8892
GL_STATIC_DRAW      = 0x88E4
GL_DYNAMIC_DRAW     = 0x88E8
GL_FLOAT            = 0x1406
GL_UNSIGNED_BYTE    = 0x1401
GL_RGBA             = 0x1908
GL_TEXTURE_2D       = 0x0DE1
GL_TEXTURE0         = 0x84C0
GL_TEXTURE_MIN_FILTER = 0x2801
GL_TEXTURE_MAG_FILTER = 0x2800
GL_TEXTURE_WRAP_S   = 0x2802
GL_TEXTURE_WRAP_T   = 0x2803
GL_LINEAR           = 0x2601
GL_CLAMP_TO_EDGE    = 0x812F
GL_UNPACK_ALIGNMENT = 0x0CF5
GL_BLEND            = 0x0BE2
GL_SRC_ALPHA        = 0x0302
GL_ONE_MINUS_SRC_ALPHA = 0x0303
GL_DEPTH_TEST       = 0x0B71
GL_LEQUAL           = 0x0203
GL_CULL_FACE        = 0x0B44
GL_BACK             = 0x0405

SDL_PIXELFORMAT_ABGR8888 = 0x16762004

# ── Lit 3D Low-Poly Shader (Directional Sun + Hemisphere Ambient + Distance Fog + Tint) ──
LIT3D_VS = b"""
precision mediump float;
attribute vec3 a_pos;
attribute vec3 a_norm;
attribute vec3 a_col;

uniform mat4 u_vp;
uniform mat4 u_model;
uniform vec3 u_cam_pos;
uniform vec3 u_sun_dir;
uniform vec3 u_sun_col;
uniform vec3 u_amb_col;
uniform vec3 u_tint;

varying vec3 v_col;
varying float v_fog;

void main() {
    vec4 wp = u_model * vec4(a_pos, 1.0);
    gl_Position = u_vp * wp;

    vec3 wn = normalize((u_model * vec4(a_norm, 0.0)).xyz);
    float ndl = max(dot(wn, u_sun_dir), 0.0);
    float hemi = 0.55 + 0.45 * wn.y;
    vec3 lit = a_col * u_tint * (u_amb_col * hemi + u_sun_col * ndl * 0.85);
    v_col = lit;

    float dist = length(wp.xyz - u_cam_pos);
    v_fog = clamp((dist - 75.0) / 145.0, 0.0, 1.0);
}
"""

LIT3D_FS = b"""
precision mediump float;
uniform vec3 u_fog_col;
varying vec3 v_col;
varying float v_fog;

void main() {
    vec3 final_col = mix(v_col, u_fog_col, v_fog);
    gl_FragColor = vec4(final_col, 1.0);
}
"""

# ── 2D Colored Primitives Shader (HUD boxes, minimap, health bars, stars) ──
HUD2D_VS = b"""
precision mediump float;
attribute vec2 a_pos;
uniform vec2 u_res;
void main() {
    vec2 ndc = (a_pos / u_res) * 2.0 - 1.0;
    gl_Position = vec4(ndc.x, -ndc.y, 0.0, 1.0);
}
"""

HUD2D_FS = b"""
precision mediump float;
uniform vec4 u_col;
void main() {
    gl_FragColor = u_col;
}
"""

# ── 2D Textured Quad Shader (Cached TTF Text labels) ──
TEX2D_VS = b"""
precision mediump float;
attribute vec2 a_pos;
attribute vec2 a_uv;
uniform vec2 u_res;
varying vec2 v_uv;
void main() {
    vec2 ndc = (a_pos / u_res) * 2.0 - 1.0;
    gl_Position = vec4(ndc.x, -ndc.y, 0.0, 1.0);
    v_uv = a_uv;
}
"""

TEX2D_FS = b"""
precision mediump float;
uniform sampler2D u_tex;
varying vec2 v_uv;
void main() {
    gl_FragColor = texture2D(u_tex, v_uv);
}
"""


def append_box(verts: array, cx: float, cy: float, cz: float,
               sx: float, sy: float, sz: float,
               r: float, g: float, b: float, top_tint: float = 1.08):
    """Append a 36-vertex outward-facing shaded box to interleaved float array (x,y,z,nx,ny,nz,r,g,b)."""
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    x0, x1 = cx - hx, cx + hx
    y0, y1 = cy - hy, cy + hy
    z0, z1 = cz - hz, cz + hz

    tr, tg, tb = min(1.0, r * top_tint), min(1.0, g * top_tint), min(1.0, b * top_tint)
    br, bg, bb = r * 0.72, g * 0.72, b * 0.72

    # 6 faces (CCW outward)
    faces = (
        # +Y top
        ((x0, y1, z1), (x1, y1, z1), (x1, y1, z0), (x0, y1, z0), (0.0, 1.0, 0.0), (tr, tg, tb)),
        # -Y bottom
        ((x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1), (0.0, -1.0, 0.0), (br, bg, bb)),
        # +Z front
        ((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1), (0.0, 0.0, 1.0), (r, g, b)),
        # -Z back
        ((x1, y0, z0), (x0, y0, z0), (x0, y1, z0), (x1, y1, z0), (0.0, 0.0, -1.0), (r, g, b)),
        # +X right
        ((x1, y0, z1), (x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (1.0, 0.0, 0.0), (r * 0.94, g * 0.94, b * 0.94)),
        # -X left
        ((x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0), (-1.0, 0.0, 0.0), (r * 0.90, g * 0.90, b * 0.90)),
    )
    ext = verts.extend
    for p0, p1, p2, p3, (nx, ny, nz), (cr, cg, cb) in faces:
        ext((
            p0[0], p0[1], p0[2], nx, ny, nz, cr, cg, cb,
            p1[0], p1[1], p1[2], nx, ny, nz, cr, cg, cb,
            p2[0], p2[1], p2[2], nx, ny, nz, cr, cg, cb,
            p0[0], p0[1], p0[2], nx, ny, nz, cr, cg, cb,
            p2[0], p2[1], p2[2], nx, ny, nz, cr, cg, cb,
            p3[0], p3[1], p3[2], nx, ny, nz, cr, cg, cb,
        ))


def append_quad_y(verts: array, x0: float, z0: float, x1: float, z1: float, y: float,
                  r: float, g: float, b: float):
    """Append a flat upward-facing ground/road/sidewalk quad (6 verts)."""
    verts.extend((
        x0, y, z1, 0.0, 1.0, 0.0, r, g, b,
        x1, y, z1, 0.0, 1.0, 0.0, r, g, b,
        x1, y, z0, 0.0, 1.0, 0.0, r, g, b,
        x0, y, z1, 0.0, 1.0, 0.0, r, g, b,
        x1, y, z0, 0.0, 1.0, 0.0, r, g, b,
        x0, y, z0, 0.0, 1.0, 0.0, r, g, b,
    ))


def _compile_program(vs_src: bytes, fs_src: bytes) -> int:
    def _mk(stype, src):
        sh = gles.glCreateShader(stype)
        ptr = ctypes.c_char_p(src)
        gles.glShaderSource(sh, 1, ctypes.byref(ptr), None)
        gles.glCompileShader(sh)
        ok = ctypes.c_int(0)
        gles.glGetShaderiv(sh, GL_COMPILE_STATUS, ctypes.byref(ok))
        if not ok.value:
            buf = ctypes.create_string_buffer(512)
            gles.glGetShaderInfoLog(sh, 512, None, buf)
            raise RuntimeError(f"Shader compile error: {buf.value.decode('utf-8', 'ignore')}")
        return sh

    vs = _mk(GL_VERTEX_SHADER, vs_src)
    fs = _mk(GL_FRAGMENT_SHADER, fs_src)
    prog = gles.glCreateProgram()
    gles.glAttachShader(prog, vs)
    gles.glAttachShader(prog, fs)
    gles.glLinkProgram(prog)
    ok = ctypes.c_int(0)
    gles.glGetProgramiv(prog, GL_LINK_STATUS, ctypes.byref(ok))
    gles.glDeleteShader(vs)
    gles.glDeleteShader(fs)
    if not ok.value:
        buf = ctypes.create_string_buffer(512)
        gles.glGetProgramInfoLog(prog, 512, None, buf)
        raise RuntimeError(f"Program link error: {buf.value.decode('utf-8', 'ignore')}")
    return prog


FONT_BOLD_CANDS = [
    "/usr/share/fonts/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/opt/muos/share/emulator/mreader/resources/fonts/DejaVuSans.ttf",
    "/usr/share/fonts/liberation/LiberationSerif-Bold.ttf",
]
FONT_REG_CANDS = [
    "/usr/share/fonts/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/opt/muos/share/emulator/mreader/resources/fonts/DejaVuSans.ttf",
    "/usr/share/fonts/liberation/LiberationSerif-Regular.ttf",
]


def _pick_font(cands: list[str]) -> bytes:
    for p in cands:
        if os.path.isfile(p):
            return p.encode("utf-8")
    return cands[-1].encode("utf-8")


class GLEngine:
    """Hardware OpenGL ES 2.0 renderer with zero-allocation dynamic transforms & cached HUD text."""

    STRIDE = 9 * 4  # 9 floats: pos(3) + norm(3) + col(3)

    def __init__(self):
        sdl.SDL_Init(0x20 | 0x200)  # VIDEO | JOYSTICK
        ttf.TTF_Init()
        # Request OpenGL ES 2.0 + >=16-bit depth buffer (guaranteed on Mali-G31 KMSDRM)
        sdl.SDL_GL_SetAttribute(21, 0x0004)  # SDL_GL_CONTEXT_PROFILE_MASK = ES
        sdl.SDL_GL_SetAttribute(17, 2)       # SDL_GL_CONTEXT_MAJOR_VERSION = 2
        sdl.SDL_GL_SetAttribute(18, 0)       # SDL_GL_CONTEXT_MINOR_VERSION = 0
        sdl.SDL_GL_SetAttribute(5, 1)        # SDL_GL_DOUBLEBUFFER = 1
        sdl.SDL_GL_SetAttribute(6, 16)       # SDL_GL_DEPTH_SIZE >= 16

        self.win = sdl.SDL_CreateWindow(
            b"Vice Blocks 3D", 0, 0, SCREEN_W, SCREEN_H, 0x00000003  # FULLSCREEN | OPENGL
        )
        self.ctx = sdl.SDL_GL_CreateContext(self.win)
        sdl.SDL_GL_SetSwapInterval(1)
        sdl.SDL_ShowCursor(0)
        gles.glViewport(0, 0, SCREEN_W, SCREEN_H)

        # Compile shaders
        self.p3d = _compile_program(LIT3D_VS, LIT3D_FS)
        self.p2d = _compile_program(HUD2D_VS, HUD2D_FS)
        self.ptex = _compile_program(TEX2D_VS, TEX2D_FS)

        # Cache locations
        self.a3_pos = gles.glGetAttribLocation(self.p3d, b"a_pos")
        self.a3_nrm = gles.glGetAttribLocation(self.p3d, b"a_norm")
        self.a3_col = gles.glGetAttribLocation(self.p3d, b"a_col")
        self.u3_vp      = gles.glGetUniformLocation(self.p3d, b"u_vp")
        self.u3_model   = gles.glGetUniformLocation(self.p3d, b"u_model")
        self.u3_cam_pos = gles.glGetUniformLocation(self.p3d, b"u_cam_pos")
        self.u3_sun_dir = gles.glGetUniformLocation(self.p3d, b"u_sun_dir")
        self.u3_sun_col = gles.glGetUniformLocation(self.p3d, b"u_sun_col")
        self.u3_amb_col = gles.glGetUniformLocation(self.p3d, b"u_amb_col")
        self.u3_fog_col = gles.glGetUniformLocation(self.p3d, b"u_fog_col")
        self.u3_tint    = gles.glGetUniformLocation(self.p3d, b"u_tint")

        self.a2_pos = gles.glGetAttribLocation(self.p2d, b"a_pos")
        self.u2_res = gles.glGetUniformLocation(self.p2d, b"u_res")
        self.u2_col = gles.glGetUniformLocation(self.p2d, b"u_col")

        self.at_pos = gles.glGetAttribLocation(self.ptex, b"a_pos")
        self.at_uv  = gles.glGetAttribLocation(self.ptex, b"a_uv")
        self.ut_res = gles.glGetUniformLocation(self.ptex, b"u_res")
        self.ut_tex = gles.glGetUniformLocation(self.ptex, b"u_tex")

        # Reusable matrices & dynamic buffers (zero per-frame allocations!)
        self._m_ident = Mat4()
        mat4_identity(self._m_ident)
        self._m_tmp = Mat4()
        self._quad2d_buf = (ctypes.c_float * 8)()
        self._tex2d_buf = (ctypes.c_float * 16)()

        # Allocate reusable VBOs
        self.vbo_cube = self._upload_static_floats(self._make_unit_cube())
        self.vbo_car_body, self.car_body_n = self._make_car_body_mesh()
        self.vbo_car_trim, self.car_trim_n = self._make_car_trim_mesh()
        self.vbo_city = 0
        self.city_verts_n = 0

        self.vbo_2d = ctypes.c_uint(0)
        gles.glGenBuffers(1, ctypes.byref(self.vbo_2d))
        gles.glBindBuffer(GL_ARRAY_BUFFER, self.vbo_2d.value)
        gles.glBufferData(GL_ARRAY_BUFFER, 16 * 4, None, GL_DYNAMIC_DRAW)

        # Fonts + LRU GL text cache
        fb = _pick_font(FONT_BOLD_CANDS)
        fr = _pick_font(FONT_REG_CANDS)
        self.f_big   = ttf.TTF_OpenFont(fb, 34)
        self.f_title = ttf.TTF_OpenFont(fb, 20)
        self.f_h2    = ttf.TTF_OpenFont(fb, 15)
        self.f_body  = ttf.TTF_OpenFont(fr, 13)
        self.f_micro = ttf.TTF_OpenFont(fb, 11)
        self._fonts = [self.f_big, self.f_title, self.f_h2, self.f_body, self.f_micro]
        self._text_cache: OrderedDict[tuple, tuple[int, int, int]] = OrderedDict()
        self._bound_vbo = -1

    def _upload_static_floats(self, arr: array) -> int:
        vbo = ctypes.c_uint(0)
        gles.glGenBuffers(1, ctypes.byref(vbo))
        gles.glBindBuffer(GL_ARRAY_BUFFER, vbo.value)
        ptr, length = arr.buffer_info()
        gles.glBufferData(GL_ARRAY_BUFFER, length * arr.itemsize, ctypes.c_void_p(ptr), GL_STATIC_DRAW)
        return vbo.value

    def _make_unit_cube(self) -> array:
        arr = array("f")
        append_box(arr, 0.0, 0.0, 0.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, top_tint=1.06)
        return arr

    def _make_car_body_mesh(self) -> tuple[int, int]:
        """Paintable car chassis + roof (centered at local y=0 ground, facing +Z)."""
        arr = array("f")
        # Lower sleek chassis
        append_box(arr, 0.0, 0.62, 0.0, 1.88, 0.68, 4.10, 1.0, 1.0, 1.0, top_tint=1.08)
        # Upper cabin roof
        append_box(arr, 0.0, 1.24, -0.22, 1.56, 0.56, 2.05, 0.94, 0.94, 0.94, top_tint=1.10)
        return self._upload_static_floats(arr), len(arr) // 9

    def _make_car_trim_mesh(self) -> tuple[int, int]:
        """Non-tinted car details: windshields, 4 dark tires, chrome bumpers, headlights, taillights."""
        arr = array("f")
        # Front & Rear windshields (tinted glass)
        append_box(arr, 0.0, 1.22, 0.82, 1.46, 0.44, 0.08, 0.14, 0.22, 0.32)
        append_box(arr, 0.0, 1.22, -1.26, 1.44, 0.42, 0.08, 0.14, 0.22, 0.32)
        # Side windows
        append_box(arr, 0.79, 1.22, -0.22, 0.06, 0.40, 1.72, 0.16, 0.24, 0.34)
        append_box(arr, -0.79, 1.22, -0.22, 0.06, 0.40, 1.72, 0.16, 0.24, 0.34)
        # 4 Wheels (tires + silver hubcap accents)
        for wx in (-0.92, 0.92):
            for wz in (-1.28, 1.28):
                append_box(arr, wx, 0.36, wz, 0.28, 0.72, 0.72, 0.12, 0.13, 0.15)
                append_box(arr, wx * 1.06, 0.36, wz, 0.06, 0.36, 0.36, 0.72, 0.76, 0.80)
        # Front & Rear bumpers
        append_box(arr, 0.0, 0.36, 2.08, 1.84, 0.20, 0.14, 0.24, 0.26, 0.30)
        append_box(arr, 0.0, 0.36, -2.08, 1.84, 0.20, 0.14, 0.24, 0.26, 0.30)
        # Glowing headlights (+Z)
        append_box(arr, -0.64, 0.66, 2.07, 0.36, 0.18, 0.08, 1.0, 0.96, 0.72)
        append_box(arr,  0.64, 0.66, 2.07, 0.36, 0.18, 0.08, 1.0, 0.96, 0.72)
        # Glowing red taillights (-Z)
        append_box(arr, -0.66, 0.68, -2.07, 0.38, 0.18, 0.08, 1.0, 0.14, 0.12)
        append_box(arr,  0.66, 0.68, -2.07, 0.38, 0.18, 0.08, 1.0, 0.14, 0.12)
        return self._upload_static_floats(arr), len(arr) // 9

    def upload_city_mesh(self, verts: array):
        if self.vbo_city:
            b = ctypes.c_uint(self.vbo_city)
            gles.glDeleteBuffers(1, ctypes.byref(b))
        self.vbo_city = self._upload_static_floats(verts)
        self.city_verts_n = len(verts) // 9

    def begin_3d(self, vp_mat: Mat4, cam_pos: tuple[float, float, float], preset: dict):
        sky = preset["sky"]
        fog = preset["fog"]
        sd = preset["sun_dir"]
        sl = math.sqrt(sd[0] * sd[0] + sd[1] * sd[1] + sd[2] * sd[2]) or 1.0
        sc = preset["sun_col"]
        ac = preset["amb_col"]

        gles.glClearColor(sky[0], sky[1], sky[2], 1.0)
        gles.glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        gles.glEnable(GL_DEPTH_TEST)
        gles.glDepthFunc(GL_LEQUAL)
        gles.glEnable(GL_CULL_FACE)
        gles.glCullFace(GL_BACK)
        gles.glDisable(GL_BLEND)

        gles.glUseProgram(self.p3d)
        gles.glUniformMatrix4fv(self.u3_vp, 1, 0, ctypes.byref(vp_mat))
        gles.glUniform3f(self.u3_cam_pos, cam_pos[0], cam_pos[1], cam_pos[2])
        gles.glUniform3f(self.u3_sun_dir, sd[0] / sl, sd[1] / sl, sd[2] / sl)
        gles.glUniform3f(self.u3_sun_col, sc[0], sc[1], sc[2])
        gles.glUniform3f(self.u3_amb_col, ac[0], ac[1], ac[2])
        gles.glUniform3f(self.u3_fog_col, fog[0], fog[1], fog[2])
        gles.glEnableVertexAttribArray(self.a3_pos)
        gles.glEnableVertexAttribArray(self.a3_nrm)
        gles.glEnableVertexAttribArray(self.a3_col)
        self._bound_vbo = -1

    def _bind_3d_vbo(self, vbo: int):
        if self._bound_vbo != vbo:
            gles.glBindBuffer(GL_ARRAY_BUFFER, vbo)
            gles.glVertexAttribPointer(self.a3_pos, 3, GL_FLOAT, 0, self.STRIDE, ctypes.c_void_p(0))
            gles.glVertexAttribPointer(self.a3_nrm, 3, GL_FLOAT, 0, self.STRIDE, ctypes.c_void_p(12))
            gles.glVertexAttribPointer(self.a3_col, 3, GL_FLOAT, 0, self.STRIDE, ctypes.c_void_p(24))
            self._bound_vbo = vbo

    def draw_city(self):
        if not self.vbo_city or self.city_verts_n <= 0:
            return
        self._bind_3d_vbo(self.vbo_city)
        gles.glUniformMatrix4fv(self.u3_model, 1, 0, ctypes.byref(self._m_ident))
        gles.glUniform3f(self.u3_tint, 1.0, 1.0, 1.0)
        gles.glDrawArrays(GL_TRIANGLES, 0, self.city_verts_n)

    def draw_box(self, x: float, y: float, z: float, yaw: float,
                 sx: float, sy: float, sz: float,
                 r: float, g: float, b: float, pitch: float = 0.0):
        self._bind_3d_vbo(self.vbo_cube)
        if pitch != 0.0:
            mat4_trs_yaw_pitch(x, y, z, yaw, pitch, sx, sy, sz, self._m_tmp)
        else:
            mat4_trs_yaw(x, y, z, yaw, sx, sy, sz, self._m_tmp)
        gles.glUniformMatrix4fv(self.u3_model, 1, 0, ctypes.byref(self._m_tmp))
        gles.glUniform3f(self.u3_tint, r, g, b)
        gles.glDrawArrays(GL_TRIANGLES, 0, 36)

    def draw_car(self, x: float, y: float, z: float, yaw: float,
                 sx: float, sy: float, sz: float,
                 col: tuple[float, float, float], is_police: bool = False,
                 is_taxi: bool = False, siren_t: float = 0.0):
        mat4_trs_yaw(x, y, z, yaw, sx, sy, sz, self._m_tmp)
        gles.glUniformMatrix4fv(self.u3_model, 1, 0, ctypes.byref(self._m_tmp))

        # Tinted body
        self._bind_3d_vbo(self.vbo_car_body)
        gles.glUniform3f(self.u3_tint, col[0], col[1], col[2])
        gles.glDrawArrays(GL_TRIANGLES, 0, self.car_body_n)

        # Un-tinted wheels, windows, lights
        self._bind_3d_vbo(self.vbo_car_trim)
        gles.glUniform3f(self.u3_tint, 1.0, 1.0, 1.0)
        gles.glDrawArrays(GL_TRIANGLES, 0, self.car_trim_n)

        # Police white roof + flashing red/blue lightbar or Taxi sign
        if is_police:
            c, s = math.cos(yaw), math.sin(yaw)
            # White doors stripe / roof top
            self.draw_box(x - s * 0.22 * sz, y + 1.54 * sy, z - c * 0.22 * sz, yaw, 1.42 * sx, 0.08, 1.85 * sz, 0.94, 0.96, 1.0)
            flash = int(siren_t * 10.0) % 2
            lcol = (1.0, 0.12, 0.12) if flash == 0 else (0.12, 0.45, 1.0)
            rcol = (0.12, 0.45, 1.0) if flash == 0 else (1.0, 0.12, 0.12)
            ox = 0.36 * sx
            self.draw_box(x + c * ox, y + 1.66 * sy, z - s * ox, yaw, 0.52 * sx, 0.18, 0.24, lcol[0], lcol[1], lcol[2])
            self.draw_box(x - c * ox, y + 1.66 * sy, z + s * ox, yaw, 0.52 * sx, 0.18, 0.24, rcol[0], rcol[1], rcol[2])
        elif is_taxi:
            self.draw_box(x, y + 1.62 * sy, z, yaw, 0.62 * sx, 0.22, 0.26, 1.0, 0.92, 0.25)

    # ── 2D HUD & Minimap Overlay Pipeline ──────────────────────────────────
    def begin_2d(self):
        gles.glDisable(GL_DEPTH_TEST)
        gles.glDisable(GL_CULL_FACE)
        gles.glEnable(GL_BLEND)
        gles.glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        gles.glDisableVertexAttribArray(self.a3_pos)
        gles.glDisableVertexAttribArray(self.a3_nrm)
        gles.glDisableVertexAttribArray(self.a3_col)
        self._bound_vbo = -1

    def fill_rect_2d(self, x: float, y: float, w: float, h: float,
                     r: float, g: float, b: float, a: float = 1.0):
        if w <= 0 or h <= 0 or a <= 0:
            return
        gles.glUseProgram(self.p2d)
        gles.glUniform2f(self.u2_res, float(SCREEN_W), float(SCREEN_H))
        gles.glUniform4f(self.u2_col, r, g, b, a)
        buf = self._quad2d_buf
        buf[0], buf[1] = x, y
        buf[2], buf[3] = x + w, y
        buf[4], buf[5] = x, y + h
        buf[6], buf[7] = x + w, y + h
        gles.glBindBuffer(GL_ARRAY_BUFFER, self.vbo_2d.value)
        gles.glBufferSubData(GL_ARRAY_BUFFER, 0, 8 * 4, ctypes.byref(buf))
        gles.glEnableVertexAttribArray(self.a2_pos)
        gles.glVertexAttribPointer(self.a2_pos, 2, GL_FLOAT, 0, 0, ctypes.c_void_p(0))
        gles.glDrawArrays(GL_TRIANGLE_STRIP, 0, 4)
        gles.glDisableVertexAttribArray(self.a2_pos)

    def draw_rect_2d(self, x: float, y: float, w: float, h: float,
                     r: float, g: float, b: float, a: float = 1.0, t: float = 1.5):
        self.fill_rect_2d(x, y, w, t, r, g, b, a)
        self.fill_rect_2d(x, y + h - t, w, t, r, g, b, a)
        self.fill_rect_2d(x, y, t, h, r, g, b, a)
        self.fill_rect_2d(x + w - t, y, t, h, r, g, b, a)

    def draw_line_2d(self, x1: float, y1: float, x2: float, y2: float,
                     r: float, g: float, b: float, a: float = 1.0, width: float = 2.0):
        gles.glUseProgram(self.p2d)
        gles.glUniform2f(self.u2_res, float(SCREEN_W), float(SCREEN_H))
        gles.glUniform4f(self.u2_col, r, g, b, a)
        gles.glLineWidth(width)
        buf = self._quad2d_buf
        buf[0], buf[1] = x1, y1
        buf[2], buf[3] = x2, y2
        gles.glBindBuffer(GL_ARRAY_BUFFER, self.vbo_2d.value)
        gles.glBufferSubData(GL_ARRAY_BUFFER, 0, 4 * 4, ctypes.byref(buf))
        gles.glEnableVertexAttribArray(self.a2_pos)
        gles.glVertexAttribPointer(self.a2_pos, 2, GL_FLOAT, 0, 0, ctypes.c_void_p(0))
        gles.glDrawArrays(GL_LINES, 0, 2)
        gles.glDisableVertexAttribArray(self.a2_pos)

    def draw_text_2d(self, text: str, x: float, y: float, font,
                     col: tuple[int, int, int] = (255, 255, 255), align: str = "left"):
        if not text or not font:
            return
        key = (font, text, col)
        entry = self._text_cache.get(key)
        if entry is not None:
            self._text_cache.move_to_end(key)
            tex_id, tw, th = entry
        else:
            surf_p = ttf.TTF_RenderUTF8_Blended(
                font, text.encode("utf-8", "ignore"), SDL_Color(col[0], col[1], col[2], 255)
            )
            if not surf_p:
                return
            conv_p = sdl.SDL_ConvertSurfaceFormat(surf_p, SDL_PIXELFORMAT_ABGR8888, 0)
            sdl.SDL_FreeSurface(surf_p)
            if not conv_p:
                return
            surf = ctypes.cast(conv_p, ctypes.POINTER(SDL_Surface)).contents
            tw, th = surf.w, surf.h
            tex = ctypes.c_uint(0)
            gles.glGenTextures(1, ctypes.byref(tex))
            gles.glBindTexture(GL_TEXTURE_2D, tex.value)
            gles.glPixelStorei(GL_UNPACK_ALIGNMENT, 4)
            gles.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR)
            gles.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
            gles.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE)
            gles.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)
            gles.glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, tw, th, 0, GL_RGBA, GL_UNSIGNED_BYTE, surf.pixels)
            sdl.SDL_FreeSurface(conv_p)
            tex_id = tex.value
            self._text_cache[key] = (tex_id, tw, th)
            while len(self._text_cache) > 180:
                _, (old_t, _, _) = self._text_cache.popitem(last=False)
                t_c = ctypes.c_uint(old_t)
                gles.glDeleteTextures(1, ctypes.byref(t_c))

        dx, dy = float(x), float(y)
        if align == "right":
            dx -= tw
        elif align == "center":
            dx -= tw * 0.5
        elif align == "center_both":
            dx -= tw * 0.5
            dy -= th * 0.5

        gles.glUseProgram(self.ptex)
        gles.glUniform2f(self.ut_res, float(SCREEN_W), float(SCREEN_H))
        gles.glActiveTexture(GL_TEXTURE0)
        gles.glBindTexture(GL_TEXTURE_2D, tex_id)
        gles.glUniform1i(self.ut_tex, 0)

        buf = self._tex2d_buf
        buf[0],  buf[1],  buf[2],  buf[3]  = dx,      dy,      0.0, 0.0
        buf[4],  buf[5],  buf[6],  buf[7]  = dx + tw, dy,      1.0, 0.0
        buf[8],  buf[9],  buf[10], buf[11] = dx,      dy + th, 0.0, 1.0
        buf[12], buf[13], buf[14], buf[15] = dx + tw, dy + th, 1.0, 1.0
        gles.glBindBuffer(GL_ARRAY_BUFFER, self.vbo_2d.value)
        gles.glBufferSubData(GL_ARRAY_BUFFER, 0, 16 * 4, ctypes.byref(buf))
        gles.glEnableVertexAttribArray(self.at_pos)
        gles.glEnableVertexAttribArray(self.at_uv)
        gles.glVertexAttribPointer(self.at_pos, 2, GL_FLOAT, 0, 16, ctypes.c_void_p(0))
        gles.glVertexAttribPointer(self.at_uv,  2, GL_FLOAT, 0, 16, ctypes.c_void_p(8))
        gles.glDrawArrays(GL_TRIANGLE_STRIP, 0, 4)
        gles.glDisableVertexAttribArray(self.at_pos)
        gles.glDisableVertexAttribArray(self.at_uv)

    def swap(self):
        sdl.SDL_GL_SwapWindow(self.win)

    def shutdown(self):
        for _, (tid, _, _) in list(self._text_cache.items()):
            t_c = ctypes.c_uint(tid)
            gles.glDeleteTextures(1, ctypes.byref(t_c))
        self._text_cache.clear()
        for vbo in (self.vbo_cube, self.vbo_car_body, self.vbo_car_trim, self.vbo_city, self.vbo_2d.value):
            if vbo:
                b = ctypes.c_uint(vbo)
                gles.glDeleteBuffers(1, ctypes.byref(b))
        for p in (self.p3d, self.p2d, self.ptex):
            if p:
                gles.glDeleteProgram(p)
        for f in self._fonts:
            if f:
                ttf.TTF_CloseFont(f)
        if self.ctx:
            sdl.SDL_GL_DeleteContext(self.ctx)
        if self.win:
            sdl.SDL_DestroyWindow(self.win)
        ttf.TTF_Quit()
        sdl.SDL_Quit()
