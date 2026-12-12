#!/usr/bin/env python3
"""SDL2 / TTF / IMG / OpenGL ES2 Bindings, GLSL Shaders, Texture Upload & Hardware Controls."""

import ctypes
import os
import re
import subprocess

from earth_radio.constants import *  # noqa: F401,F403

# ---------------------------------------------------------------------------
# SDL2 / SDL2_ttf / SDL2_image / OpenGL ES 2.0 CTypes Bindings
# ---------------------------------------------------------------------------
sdl = ctypes.CDLL("libSDL2-2.0.so.0")
ttf = ctypes.CDLL("libSDL2_ttf-2.0.so.0")
img = ctypes.CDLL("libSDL2_image-2.0.so.0")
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
img.IMG_Load.argtypes = [ctypes.c_char_p]
img.IMG_Load.restype = ctypes.c_void_p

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
gles.glActiveTexture.argtypes = [ctypes.c_uint]
gles.glViewport.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
gles.glClearColor.argtypes = [ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float]
gles.glClear.argtypes = [ctypes.c_uint]
gles.glEnable.argtypes = [ctypes.c_uint]
gles.glDisable.argtypes = [ctypes.c_uint]
gles.glBlendFunc.argtypes = [ctypes.c_uint, ctypes.c_uint]
gles.glDrawArrays.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.c_int]
gles.glLineWidth.argtypes = [ctypes.c_float]
gles.glReadPixels.argtypes = [
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p,
]

# GL constants
GL_COLOR_BUFFER_BIT = 0x4000
GL_LINES            = 0x0001
GL_TRIANGLES        = 0x0004
GL_TRIANGLE_STRIP   = 0x0005
GL_POINTS           = 0x0000
GL_VERTEX_SHADER    = 0x8B31
GL_FRAGMENT_SHADER  = 0x8B30
GL_COMPILE_STATUS   = 0x8B81
GL_LINK_STATUS      = 0x8B82
GL_ARRAY_BUFFER     = 0x8892
GL_STATIC_DRAW      = 0x88E4
GL_DYNAMIC_DRAW     = 0x88E8
GL_FLOAT            = 0x1406
GL_UNSIGNED_BYTE    = 0x1401
GL_TEXTURE_2D       = 0x0DE1
GL_TEXTURE0         = 0x84C0
GL_RGBA             = 0x1908
GL_LINEAR           = 0x2601
GL_CLAMP_TO_EDGE    = 0x812F
GL_REPEAT           = 0x2901
GL_TEXTURE_MIN_FILTER = 0x2801
GL_TEXTURE_MAG_FILTER = 0x2800
GL_TEXTURE_WRAP_S   = 0x2802
GL_TEXTURE_WRAP_T   = 0x2803
GL_UNPACK_ALIGNMENT = 0x0CF5
GL_BLEND            = 0x0BE2
GL_SRC_ALPHA        = 0x0302
GL_ONE_MINUS_SRC_ALPHA = 0x0303
GL_ONE              = 0x0001

SDL_PIXELFORMAT_ABGR8888 = 0x16762004


# ---------------------------------------------------------------------------
# GLSL ES 2.0 Shaders (Ray-Cast 3D Earth + 12,845 Glowing City Beacons + UI)
# ---------------------------------------------------------------------------
EARTH_VS = b"""
attribute vec2 aPos;
varying vec2 vNdc;
void main() {
    vNdc = aPos;
    gl_Position = vec4(aPos, 0.0, 1.0);
}
"""

EARTH_FS = b"""
precision highp float;
varying vec2 vNdc;

uniform sampler2D uEarthTex;
uniform vec3 uCamPos;
uniform vec3 uCamR;
uniform vec3 uCamU;
uniform vec3 uCamF;
uniform float uAspect;
uniform float uTanFov;
uniform float uCamDist;
uniform float uTime;
uniform int uStyle; // 0 = Vector Outline (default), 1 = Satellite, 2 = Satellite Dusk

const float PI = 3.14159265359;

float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

void main() {
    vec3 rd = normalize(uCamF + uCamR * (vNdc.x * uAspect * uTanFov) + uCamU * (vNdc.y * uTanFov));
    float b = dot(uCamPos, rd);
    float c = (uCamDist - 1.0) * (uCamDist + 1.0);
    float disc = b * b - c;

    // Deep space background with crisp pinpoint twinkling stars
    vec3 bg = vec3(0.012, 0.020, 0.038);
    vec2 sp = (rd.xy / (abs(rd.z) + 0.45)) * 95.0;
    vec2 starCell = floor(sp);
    vec2 starF = fract(sp) - vec2(0.5);
    float h = hash21(starCell);
    if (h > 0.965) {
        vec2 jitter = vec2(hash21(starCell + 7.1), hash21(starCell + 19.3)) * 0.5 - 0.25;
        float distS = length(starF - jitter);
        float pt = smoothstep(0.16, 0.02, distS);
        float tw = 0.65 + 0.35 * sin(uTime * 2.4 + h * 100.0);
        bg += vec3(0.76, 0.88, 1.0) * pt * tw * smoothstep(0.965, 0.998, h);
    }

    if (disc >= 0.0) {
        float t = -b - sqrt(disc);
        vec3 p = normalize(uCamPos + t * rd);

        float lon = atan(p.x, p.z);
        float lat = asin(clamp(p.y, -1.0, 1.0));
        vec3 viewDir = normalize(uCamPos - p);
        float fresnel = pow(1.0 - max(0.0, dot(p, viewDir)), 3.0);

        // Adaptive lat/lon tactical wireframe grid
        float alt = max(0.005, uCamDist - 1.0);
        float gFreq = alt < 0.08 ? 180.0 : (alt < 0.35 ? 60.0 : 18.0);
        float gLat = abs(fract(lat * gFreq / PI + 0.5) - 0.5);
        float gLon = abs(fract(lon * gFreq / PI + 0.5) - 0.5);
        float grid = (1.0 - smoothstep(0.0, 0.016, gLat)) + (1.0 - smoothstep(0.0, 0.016, gLon));

        if (uStyle == 0) {
            // Sleek dark holographic sphere so crisp vector continent outlines & cities pop
            float ndv = max(0.0, dot(p, viewDir));
            vec3 sphereCol = mix(vec3(0.020, 0.048, 0.090), vec3(0.036, 0.072, 0.125), ndv);
            sphereCol += vec3(0.06, 0.26, 0.24) * clamp(grid, 0.0, 1.0) * 0.18;
            vec3 rimCol = mix(vec3(0.08, 0.62, 0.88), vec3(0.12, 0.92, 0.58), 0.52);
            gl_FragColor = vec4(sphereCol + rimCol * fresnel * 0.72, 1.0);
        } else {
            vec2 uv = vec2(lon / (2.0 * PI) + 0.5, 0.5 - lat / PI);
            vec3 tex = texture2D(uEarthTex, uv).rgb;

            float luma = dot(tex, vec3(0.299, 0.587, 0.114));
            vec3 col = mix(vec3(luma), tex, 1.24);
            float isOcean = clamp((col.b - max(col.r, col.g) * 0.92) * 3.8, 0.0, 1.0);
            col = mix(col * vec3(1.02, 1.08, 0.96), col * vec3(0.72, 0.88, 1.08), isOcean);

            vec3 lightDir = normalize(-uCamF * 0.82 + uCamR * 0.36 + uCamU * 0.44);
            float ndl = max(0.0, dot(p, lightDir));
            float dusk = (uStyle == 2) ? 1.0 : 0.0;
            float diffuse = mix(0.42 + 0.68 * ndl, 0.14 + 0.96 * pow(ndl, 0.85), dusk);

            vec3 halfV = normalize(lightDir + viewDir);
            float spec = pow(max(0.0, dot(p, halfV)), 28.0) * isOcean * 0.24;
            col += vec3(0.08, 0.34, 0.24) * clamp(grid, 0.0, 1.0) * 0.12;

            vec3 atmos = mix(vec3(0.16, 0.58, 0.96), vec3(0.14, 0.88, 0.54), 0.35);
            vec3 finalCol = col * diffuse + vec3(spec) + atmos * fresnel * 0.62;
            gl_FragColor = vec4(finalCol, 1.0);
        }
    } else {
        // Outer atmospheric limb halo around the Earth in deep space
        if (b < 0.0) {
            float closest = sqrt(max(0.0, uCamDist * uCamDist - b * b));
            float rimDist = max(0.0, closest - 1.0);
            float halo = exp(-rimDist * 13.5) * 0.72 + exp(-rimDist * 4.5) * 0.18;
            vec3 haloCol = mix(vec3(0.10, 0.46, 0.88), vec3(0.12, 0.84, 0.52), uStyle == 0 ? 0.55 : 0.32);
            bg += haloCol * halo;
        }
        gl_FragColor = vec4(bg, 1.0);
    }
}
"""

LINES_VS = b"""
precision highp float;
attribute vec4 aVert; // xyz = unit sphere pos, w = kind (1.0=coastline, 0.35=border)

uniform vec3 uCamPos;
uniform vec3 uCamR;
uniform vec3 uCamU;
uniform vec3 uCamF;
uniform float uAspect;
uniform float uTanFov;
uniform float uCamDist;

varying float vDepth;
varying float vKind;

void main() {
    vec3 p = aVert.xyz;
    vec3 cDir = -uCamF;
    float horizon = 1.0 / uCamDist;
    float dProd = dot(p, cDir);
    vDepth = (dProd - horizon) / max(0.002, 1.0 - horizon);
    vKind = aVert.w;

    vec3 v = p - uCamPos;
    float vx = dot(v, uCamR);
    float vy = dot(v, uCamU);
    float vz = max(0.004, dot(v, uCamF));

    float ndcX = vx / (vz * uAspect * uTanFov);
    float ndcY = vy / (vz * uTanFov);
    gl_Position = vec4(ndcX, ndcY, 0.0, 1.0);
}
"""

LINES_FS = b"""
precision mediump float;
varying float vDepth;
varying float vKind;

void main() {
    if (vDepth <= 0.006) discard;
    float fade = smoothstep(0.006, 0.16, vDepth);
    float isCoast = smoothstep(0.4, 0.9, vKind);
    vec3 col = mix(vec3(0.14, 0.46, 0.54), vec3(0.22, 0.88, 0.78), isCoast);
    float alpha = mix(0.36, 0.92, isCoast) * fade;
    gl_FragColor = vec4(col, alpha);
}
"""

DOTS_VS = b"""
precision highp float;
attribute vec4 aCity; // xyz = unit sphere pos, w = size weight (0..1)

uniform vec3 uCamPos;
uniform vec3 uCamR;
uniform vec3 uCamU;
uniform vec3 uCamF;
uniform float uAspect;
uniform float uTanFov;
uniform float uCamDist;
uniform float uPointScale;

varying float vVis;
varying float vWeight;

void main() {
    vec3 p = aCity.xyz;
    vec3 cDir = -uCamF;
    float horizon = 1.0 / uCamDist;
    float margin = (1.0 - horizon) * 0.03;
    float dProd = dot(p, cDir);

    if (dProd <= horizon + margin) {
        gl_Position = vec4(2.5, 2.5, 2.5, 1.0);
        gl_PointSize = 1.0;
        vVis = 0.0;
        vWeight = 0.0;
        return;
    }

    vec3 v = p - uCamPos;
    float vx = dot(v, uCamR);
    float vy = dot(v, uCamU);
    float vz = dot(v, uCamF);

    float ndcX = vx / (vz * uAspect * uTanFov);
    float ndcY = vy / (vz * uTanFov);

    gl_Position = vec4(ndcX, ndcY, 0.0, 1.0);
    float edgeFade = smoothstep(horizon + margin, horizon + (1.0 - horizon) * 0.22, dProd);
    vVis = edgeFade;
    vWeight = aCity.w;
    float sz = (2.8 + aCity.w * 6.4) * uPointScale;
    gl_PointSize = clamp(sz, 2.5, 14.0);
}
"""

DOTS_FS = b"""
precision mediump float;
varying float vVis;
varying float vWeight;

void main() {
    if (vVis <= 0.01) discard;
    vec2 d = gl_PointCoord - vec2(0.5);
    float r = length(d) * 2.0;
    if (r > 1.0) discard;

    float core = smoothstep(0.58, 0.14, r);
    float halo = pow(1.0 - r, 2.2) * 0.55;
    vec3 col = mix(vec3(0.06, 0.86, 0.40), vec3(0.68, 1.0, 0.82), core * (0.42 + 0.45 * vWeight));
    float alpha = clamp((core * 0.92 + halo) * vVis, 0.0, 0.95);
    gl_FragColor = vec4(col, alpha);
}
"""

UI_VS = b"""
attribute vec2 aPos;
attribute vec2 aUv;
varying vec2 vUv;
void main() {
    vUv = aUv;
    gl_Position = vec4(aPos, 0.0, 1.0);
}
"""

UI_FS = b"""
precision mediump float;
varying vec2 vUv;
uniform sampler2D uTex;
uniform vec4 uColor;
uniform int uMode; // 0 = solid rect, 1 = textured quad, 2 = smooth ring, 3 = filled disc
uniform float uRingInner;

void main() {
    if (uMode == 0) {
        gl_FragColor = uColor;
    } else if (uMode == 1) {
        vec4 t = texture2D(uTex, vUv);
        gl_FragColor = t * uColor;
    } else if (uMode == 2) {
        float r = length(vUv - vec2(0.5)) * 2.0;
        float outer = 1.0 - smoothstep(0.92, 1.0, r);
        float inner = smoothstep(uRingInner - 0.06, uRingInner, r);
        float a = outer * inner * uColor.a;
        if (a < 0.01) discard;
        gl_FragColor = vec4(uColor.rgb, a);
    } else {
        float r = length(vUv - vec2(0.5)) * 2.0;
        float a = (1.0 - smoothstep(0.82, 1.0, r)) * uColor.a;
        if (a < 0.01) discard;
        gl_FragColor = vec4(uColor.rgb, a);
    }
}
"""



# ---------------------------------------------------------------------------
# System Helpers
# ---------------------------------------------------------------------------
def get_battery_percent() -> int:
    try:
        with open(BATTERY_PATH, "r") as f:
            return max(0, min(100, int(f.read().strip())))
    except Exception:
        return -1


def get_system_volume() -> int:
    try:
        out = subprocess.check_output(
            ["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"],
            stderr=subprocess.DEVNULL, timeout=1.0,
        ).decode("utf-8", "ignore").strip()
        m = re.search(r"Volume:\s*([0-9.]+)", out)
        if m:
            return 0 if "[MUTED]" in out else int(round(float(m.group(1)) * 100))
    except Exception:
        pass
    return -1


def adjust_system_volume(delta_pct: int):
    try:
        sign = "+" if delta_pct > 0 else "-"
        subprocess.Popen(
            ["wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", f"{abs(delta_pct)}%{sign}"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass


def get_saved_brightness() -> int:
    try:
        with open(BRIGHT_CONF, "r") as f:
            return max(20, min(255, int(f.read().strip())))
    except Exception:
        return 120


def set_screen_backlight(on: bool, restore_val: int = 120):
    """Toggle Allwinner H700 LCD backlight directly via /sys/kernel/debug/dispdbg (0..255).
    Avoids muOS bright.sh's LCD_DISABLE / CURR_BRIGHT==NEW_BRIGHT wake-skip bugs."""
    val = max(20, min(255, int(restore_val))) if on else 0
    try:
        if on:
            for p in ("/sys/class/graphics/fb0/blank", "/tmp/fb_blank"):
                if os.path.exists(p):
                    try:
                        with open(p, "w") as f:
                            f.write("0\n")
                    except OSError:
                        pass
            try:
                if os.path.exists("/tmp/mux_blank"):
                    os.unlink("/tmp/mux_blank")
            except OSError:
                pass
        if os.path.exists("/sys/kernel/debug/dispdbg/start"):
            with open("/sys/kernel/debug/dispdbg/name", "w") as f:
                f.write("lcd0")
            with open("/sys/kernel/debug/dispdbg/command", "w") as f:
                f.write("setbl")
            with open("/sys/kernel/debug/dispdbg/param", "w") as f:
                f.write(str(val))
            with open("/sys/kernel/debug/dispdbg/start", "w") as f:
                f.write("1")
            return
        if os.path.exists(BRIGHT_SCRIPT):
            subprocess.Popen(
                [BRIGHT_SCRIPT, "R" if on else "0"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
    except Exception:
        pass



# ---------------------------------------------------------------------------
# OpenGL ES 2.0 Helper Utilities
# ---------------------------------------------------------------------------
def compile_program(vs_src: bytes, fs_src: bytes) -> int:
    def _compile(stype, src):
        sh = gles.glCreateShader(stype)
        c_src = ctypes.c_char_p(src)
        gles.glShaderSource(sh, 1, ctypes.byref(c_src), None)
        gles.glCompileShader(sh)
        ok = ctypes.c_int(0)
        gles.glGetShaderiv(sh, GL_COMPILE_STATUS, ctypes.byref(ok))
        if not ok.value:
            buf = ctypes.create_string_buffer(1024)
            gles.glGetShaderInfoLog(sh, 1024, None, buf)
            raise RuntimeError(f"Shader compile error: {buf.value.decode('utf-8', 'ignore')}")
        return sh

    vs = _compile(GL_VERTEX_SHADER, vs_src)
    fs = _compile(GL_FRAGMENT_SHADER, fs_src)
    prog = gles.glCreateProgram()
    gles.glAttachShader(prog, vs)
    gles.glAttachShader(prog, fs)
    gles.glLinkProgram(prog)
    ok = ctypes.c_int(0)
    gles.glGetProgramiv(prog, GL_LINK_STATUS, ctypes.byref(ok))
    gles.glDeleteShader(vs)
    gles.glDeleteShader(fs)
    if not ok.value:
        buf = ctypes.create_string_buffer(1024)
        gles.glGetProgramInfoLog(prog, 1024, None, buf)
        raise RuntimeError(f"Program link error: {buf.value.decode('utf-8', 'ignore')}")
    return prog


def upload_sdl_surface_to_gl(surf_ptr, wrap_s=GL_CLAMP_TO_EDGE, wrap_t=GL_CLAMP_TO_EDGE) -> tuple[int, int, int]:
    conv = sdl.SDL_ConvertSurfaceFormat(surf_ptr, SDL_PIXELFORMAT_ABGR8888, 0)
    if not conv:
        return 0, 0, 0
    s = ctypes.cast(conv, ctypes.POINTER(SDL_Surface)).contents
    w, h = s.w, s.h
    tex = ctypes.c_uint(0)
    gles.glGenTextures(1, ctypes.byref(tex))
    gles.glBindTexture(GL_TEXTURE_2D, tex.value)
    gles.glPixelStorei(GL_UNPACK_ALIGNMENT, 4)
    gles.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR)
    gles.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
    gles.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, wrap_s)
    gles.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, wrap_t)
    gles.glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, s.pixels)
    sdl.SDL_FreeSurface(conv)
    return tex.value, w, h


