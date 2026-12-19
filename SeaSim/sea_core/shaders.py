#!/usr/bin/env python3
"""
Photorealistic Top-Down Ocean GLSL ES 1.00 Shaders & Seamless Multi-Channel Noise LUT Generator.

Pre-bakes a tileable 128x128 RGBA lookup texture once (cached on disk for <5ms subsequent boots):
  - R: Smooth periodic 4-octave Value FBM (fluid domain warping & deep water depth)
  - G: High-frequency periodic ridged capillary ripples (micro-normals & sunlit sparkle)
  - B: Periodic Voronoi cellular bubble-web (inverted F2-F1 cell walls -> lacy sea foam!)
  - A: Periodic fine aerated froth & wispy spray mottling
"""

import math
import os
import random

from sea_core.constants import LUT_CACHE_PATH

LUT_SIZE = 128


def _periodic_value_grid(grid_n: int, rng: random.Random) -> list[float]:
    return [rng.random() for _ in range(grid_n * grid_n)]


def _sample_periodic_smooth(grid: list[float], grid_n: int, u: float, v: float) -> float:
    fx = (u * grid_n) % grid_n
    fy = (v * grid_n) % grid_n
    x0 = int(fx)
    y0 = int(fy)
    tx = fx - x0
    ty = fy - y0
    # Quintic smoothstep for C2-continuous flow derivatives
    sx = tx * tx * tx * (tx * (tx * 6.0 - 15.0) + 10.0)
    sy = ty * ty * ty * (ty * (ty * 6.0 - 15.0) + 10.0)
    x1 = (x0 + 1) % grid_n
    y1 = (y0 + 1) % grid_n
    r0 = y0 * grid_n
    r1 = y1 * grid_n
    a = grid[r0 + x0]
    b = grid[r0 + x1]
    c = grid[r1 + x0]
    d = grid[r1 + x1]
    return (a + (b - a) * sx) + ((c + (d - c) * sx) - (a + (b - a) * sx)) * sy


def _build_voronoi_pts(cells: int, rng: random.Random) -> list[tuple[float, float]]:
    pts = []
    for cy in range(cells):
        for cx in range(cells):
            pts.append((cx + 0.14 + rng.random() * 0.72, cy + 0.14 + rng.random() * 0.72))
    return pts


def _sample_voronoi_web(pts: list[tuple[float, float]], cells: int, u: float, v: float) -> float:
    """Periodic Voronoi cell-wall web (high along thin lacy walls, 0 inside bubble holes)."""
    gx = u * cells
    gy = v * cells
    cx0 = int(gx) % cells
    cy0 = int(gy) % cells
    d1 = 99.0
    d2 = 99.0
    for oy in (-1, 0, 1):
        ny = cy0 + oy
        wy = ny % cells
        y_wrap = (ny - wy)
        row = wy * cells
        for ox in (-1, 0, 1):
            nx = cx0 + ox
            wx = nx % cells
            x_wrap = (nx - wx)
            px, py = pts[row + wx]
            dx = (px + x_wrap) - gx
            dy = (py + y_wrap) - gy
            d2_sq = dx * dx + dy * dy
            if d2_sq < d1:
                d2 = d1
                d1 = d2_sq
            elif d2_sq < d2:
                d2 = d2_sq
    edge = math.sqrt(d2) - math.sqrt(d1)
    # Sharp bright lacy filament on cell boundary, dark open water inside bubble holes!
    w = max(0.0, min(1.0, 1.0 - edge * 4.4))
    return w * w * (3.0 - 2.0 * w)


def build_or_load_noise_lut(cache_path: str = LUT_CACHE_PATH) -> bytes:
    """Load cached 128x128 RGBA seamless ocean LUT, or generate & cache it once (~0.35s)."""
    expected = LUT_SIZE * LUT_SIZE * 4
    try:
        if os.path.isfile(cache_path) and os.path.getsize(cache_path) == expected:
            with open(cache_path, "rb") as f:
                data = f.read()
            if len(data) == expected:
                return data
    except OSError:
        pass

    rng = random.Random(202604)
    # Multi-octave periodic value grids
    g4  = _periodic_value_grid(4, rng)
    g8  = _periodic_value_grid(8, rng)
    g16 = _periodic_value_grid(16, rng)
    g32 = _periodic_value_grid(32, rng)
    g64 = _periodic_value_grid(64, rng)

    # Two-scale periodic Voronoi bubble webs for hyper-realistic lacy sea foam
    v8 = _build_voronoi_pts(8, rng)
    v16 = _build_voronoi_pts(16, rng)

    buf = bytearray(expected)
    inv_n = 1.0 / LUT_SIZE
    for y in range(LUT_SIZE):
        v = y * inv_n
        row_off = y * LUT_SIZE * 4
        for x in range(LUT_SIZE):
            u = x * inv_n

            n4  = _sample_periodic_smooth(g4,  4,  u, v)
            n8  = _sample_periodic_smooth(g8,  8,  u, v)
            n16 = _sample_periodic_smooth(g16, 16, u, v)
            n32 = _sample_periodic_smooth(g32, 32, u, v)
            n64 = _sample_periodic_smooth(g64, 64, u, v)

            # R: Smooth 4-octave Value FBM (organic flow & swells)
            r_val = n4 * 0.48 + n8 * 0.28 + n16 * 0.15 + n32 * 0.09

            # G: Smooth silky ocean wave-fold & capillary surface texture (zero harsh speckle)
            rg8  = 1.0 - abs(n8  * 2.0 - 1.0)
            rg16 = 1.0 - abs(n16 * 2.0 - 1.0)
            rg32 = 1.0 - abs(n32 * 2.0 - 1.0)
            g_val = rg8 * 0.42 + rg16 * 0.36 + rg32 * 0.22

            # B: Crisp lacy cellular Voronoi sea-foam web (Swiss-cheese dark-teal bubble holes!)
            w_big = _sample_voronoi_web(v8, 8, u, v)
            w_sml = _sample_voronoi_web(v16, 16, u, v)
            b_val = min(1.0, max(w_big, w_sml * 0.78) + w_big * w_sml * 0.35)

            # A: Aerated fine froth & wispy spray mottling
            a_val = min(1.0, max(0.0, (n8 * 0.28 + n16 * 0.34 + n32 * 0.24 + n64 * 0.14) * (0.55 + 0.65 * w_sml)))

            off = row_off + x * 4
            buf[off]     = int(max(0.0, min(1.0, r_val)) * 255.0)
            buf[off + 1] = int(max(0.0, min(1.0, g_val)) * 255.0)
            buf[off + 2] = int(max(0.0, min(1.0, b_val)) * 255.0)
            buf[off + 3] = int(max(0.0, min(1.0, a_val)) * 255.0)

    out = bytes(buf)
    try:
        tmp = cache_path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(out)
        os.replace(tmp, cache_path)
    except OSError:
        pass
    return out


# ---------------------------------------------------------------------------
# OpenGL ES 2.0 Ocean Full-Screen Shaders (GLSL ES 1.00)
# ---------------------------------------------------------------------------
OCEAN_VERT_SRC = b"""
attribute vec2 a_pos;
varying vec2 v_uv;
void main() {
    v_uv = a_pos * 0.5 + 0.5;
    gl_Position = vec4(a_pos, 0.0, 1.0);
}
"""

OCEAN_FRAG_SRC = b"""
precision highp float;

varying vec2 v_uv;

uniform sampler2D u_noise_tex;
uniform vec2 u_res;
uniform float u_time;
uniform float u_chop;
uniform float u_rogue;
uniform float u_pixel_scale;
uniform float u_foam_bias;
uniform float u_biolum;

uniform vec3 u_col_deep;
uniform vec3 u_col_mid;
uniform vec3 u_col_sub;
uniform vec3 u_col_foam;
uniform vec3 u_col_spec;
uniform vec3 u_sun_dir;

uniform vec4 u_eddies[3];    // (cx, cy, radius, spin)
uniform vec4 u_ripples[6];   // (cx, cy, birth_t, amp)
uniform vec3 u_cursor;       // (cx, cy, active_alpha)

const mat2 ROT37 = mat2(0.7986, -0.6018, 0.6018, 0.7986);
const mat2 ROT23 = mat2(0.9205,  0.3907, -0.3907, 0.9205);

// Apply smooth fluid vortex swirl around ocean eddies
vec2 apply_eddies(vec2 p, float aspect, out float eddy_shear) {
    eddy_shear = 0.0;
    vec2 out_p = p;
    for (int i = 0; i < 3; i++) {
        vec4 e = u_eddies[i];
        float spin = e.w;
        if (abs(spin) > 0.01) {
            vec2 d = out_p - e.xy;
            d.x *= aspect;
            float r2 = dot(d, d);
            float rad2 = e.z * e.z;
            float fall = exp(-r2 / max(0.002, rad2));
            float ang = spin * fall * 1.15;
            float ca = cos(ang);
            float sa = sin(ang);
            vec2 rd = vec2(d.x * ca - d.y * sa, d.x * sa + d.y * ca);
            rd.x /= aspect;
            out_p = e.xy + rd;
            // Ring shear creates delicate spiraling foam tendrils around the eddy!
            float ring = fall * sqrt(r2 / max(0.001, rad2)) * 1.9;
            eddy_shear += ring * abs(spin) * 0.26;
        }
    }
    return out_p;
}

void main() {
    // Optional crisp pixelation (1x native 640x480 up to 4x stylized retro pixel sea)
    vec2 frag_px = gl_FragCoord.xy;
    if (u_pixel_scale > 1.05) {
        frag_px = floor(frag_px / u_pixel_scale) * u_pixel_scale + 0.5 * u_pixel_scale;
    }
    vec2 uv = frag_px / u_res;
    float aspect = u_res.x / u_res.y;

    float t = u_time;

    // 1. Compact swirling ocean eddies (subtle natural left eddy + interactive user whirlpool)
    float eddy_shear = 0.0;
    vec2 p = apply_eddies(uv, aspect, eddy_shear);
    vec2 pa = vec2(p.x * aspect, p.y);

    // 2. Interactive expanding liquid ripple rings (physical wave refraction + delicate lacy spray)
    float rip_h = 0.0;
    vec2 rip_grad = vec2(0.0);
    float rip_foam = 0.0;
    for (int i = 0; i < 6; i++) {
        vec4 rp = u_ripples[i];
        float age = t - rp.z;
        if (age > 0.0 && age < 4.5 && rp.w > 0.01) {
            vec2 d = uv - rp.xy;
            d.x *= aspect;
            float dist = length(d) + 0.0001;
            float front = age * 0.24;
            float env = exp(-abs(dist - front) * 16.0) * exp(-age * 0.90) * rp.w;
            float phase = dist * 62.0 - age * 15.0;
            float wv = sin(phase) * env;
            rip_h += wv;
            rip_grad += (d / dist) * (cos(phase) * env * 2.2);
            rip_foam += max(0.0, wv) * exp(-age * 1.35) * 0.42;
        }
    }

    // 3. Multi-pass diagonal fluid advection (NE -> SW sweeping ocean surf current)
    vec2 flow_dir = vec2(-0.54, -0.84);
    vec4 n_macro = texture2D(u_noise_tex, pa * 0.62 + flow_dir * (t * 0.048));
    vec4 n_med   = texture2D(u_noise_tex, (ROT37 * pa) * 1.25 + vec2(-0.32, -0.58) * (t * 0.072));

    // Gentle organic domain warp so diagonal wave crests bend naturally without marble smearing!
    vec2 warp1 = (vec2(n_macro.r, n_med.r) - 0.5) * (0.16 + 0.08 * u_chop);
    vec2 pw = pa + warp1 + rip_grad * 0.014;

    // Fine turbulent shear warp for feathery foam curtains
    vec4 n_turb = texture2D(u_noise_tex, pw * 1.90 + flow_dir * (t * 0.095) + vec2(0.17, -0.23));
    vec2 warp_foam = (vec2(n_turb.r, n_turb.a) - 0.5) * (0.075 + 0.045 * u_chop);
    vec2 pf = pw + warp_foam;

    // 4. Sweeping Diagonal Ocean Swells & Breaking Surf Curtains (exact ~30 deg aerial diagonal!)
    float diag1 = dot(pw, vec2(0.86, -0.51));
    float diag2 = dot(pw, vec2(0.74, -0.67));
    float diag3 = dot(pw, vec2(0.93, -0.37));

    float sw1 = sin(diag1 * 7.2 + t * 0.85 + n_macro.r * 3.1);
    float sw2 = sin(diag2 * 12.4 + t * 1.28 + n_med.r * 2.6);
    float sw3 = sin(diag3 * 19.5 + t * 1.72 + n_turb.g * 2.2);

    // Sharp breaking wave ridges (ridged wave fronts -> crisp bright white breaking surf lines!)
    float ridge1 = pow(clamp(1.0 - abs(sw1), 0.0, 1.0), 2.4);
    float ridge2 = pow(clamp(1.0 - abs(sw2), 0.0, 1.0), 2.8);
    float swell_peak = pow(clamp((sw1 * 0.52 + sw2 * 0.30 + sw3 * 0.18) * 0.5 + 0.5, 0.0, 1.0), 1.35);

    // Rogue swell surge sweeps an extra dramatic breaking wave crest across the sea
    float rogue_band = exp(-pow(fract(diag1 * 0.45 + t * 0.15) - 0.5, 2.0) * 20.0) * u_rogue;

    // Organic surf intensity combining diagonal swells, breaking ridges, eddy shear & macro variation
    float surf_curtain = clamp(
        swell_peak * (0.50 + 0.34 * u_chop)
        + (ridge1 * 0.34 + ridge2 * 0.22) * (0.55 + 0.55 * u_chop)
        + (n_macro.r - 0.46) * 0.42
        + (n_med.a - 0.45) * 0.26
        + eddy_shear
        + rogue_band * 0.52
        + u_foam_bias,
        0.0, 1.30
    );

    // 5. Razor-Sharp Lacy Cellular Voronoi Sea-Foam Webbing (Swiss-Cheese Bubble Holes!)
    vec4 f_coarse = texture2D(u_noise_tex, pf * 1.55 + flow_dir * (t * 0.105));
    vec4 f_fine   = texture2D(u_noise_tex, (ROT23 * pf) * 3.15 + flow_dir * (t * 0.140) + vec2(0.41, 0.19));
    vec4 f_micro  = texture2D(u_noise_tex, (ROT37 * pf) * 6.20 + flow_dir * (t * 0.165) + vec2(0.13, 0.71));

    // Crisp interconnected foam web preserving dark-teal open bubble pockets!
    float cell_web = clamp(f_coarse.b * 0.68 + f_fine.b * 0.54 + f_micro.b * 0.24, 0.0, 1.0);
    float froth    = clamp(f_coarse.a * 0.45 + f_fine.a * 0.50 + f_micro.a * 0.30, 0.0, 1.0);

    // (a) Delicate lacy foam tendrils drifting in deep/mid troughs & spiraling around eddies
    float foam_wisps = smoothstep(0.28, 0.64, surf_curtain) * smoothstep(0.42, 0.86, cell_web) * 0.68;
    // (b) Iconic Swiss-cheese lacy bubble curtain across churning diagonal wave shoulders
    float foam_lacy  = smoothstep(0.40, 0.78, surf_curtain) * smoothstep(0.24, 0.72, cell_web * 0.82 + froth * 0.32);
    // (c) Bright aerated frothy breaking lip right along sharp crest ridges (still perforated by fine froth!)
    float foam_lip   = smoothstep(0.66, 0.96, surf_curtain + ridge1 * 0.18) * smoothstep(0.12, 0.56, cell_web * 0.65 + froth * 0.58);
    // (d) Interactive ripple lacy spray (modulated by cellular web so it never looks like a solid circle!)
    float foam_rip   = rip_foam * smoothstep(0.20, 0.72, cell_web * 0.78 + froth * 0.42);

    float foam = clamp(max(max(foam_wisps, foam_lacy), foam_lip) + foam_rip, 0.0, 1.0);

    // 6. Smooth Silky Liquid Surface Normals (zero speckled grain!)
    float eps = 0.016;
    float h_c = n_med.g * 0.48 + f_coarse.g * 0.34 + f_fine.g * 0.18;
    float h_x = texture2D(u_noise_tex, (ROT37 * (pa + vec2(eps, 0.0))) * 1.25 + vec2(-0.32, -0.58) * (t * 0.072)).g * 0.48
              + texture2D(u_noise_tex, pf * 1.55 + flow_dir * (t * 0.105) + vec2(eps, 0.0)).g * 0.34
              + texture2D(u_noise_tex, (ROT23 * pf) * 3.15 + flow_dir * (t * 0.140) + vec2(0.41 + eps, 0.19)).g * 0.18;
    float h_y = texture2D(u_noise_tex, (ROT37 * (pa + vec2(0.0, eps))) * 1.25 + vec2(-0.32, -0.58) * (t * 0.072)).g * 0.48
              + texture2D(u_noise_tex, pf * 1.55 + flow_dir * (t * 0.105) + vec2(0.0, eps)).g * 0.34
              + texture2D(u_noise_tex, (ROT23 * pf) * 3.15 + flow_dir * (t * 0.140) + vec2(0.41, 0.19 + eps)).g * 0.18;

    vec2 slope = vec2(h_x - h_c, h_y - h_c) * (2.2 + 1.2 * u_chop) + rip_grad * 0.34;
    slope += vec2(0.86, -0.51) * (cos(diag1 * 7.2 + t * 0.85 + n_macro.r * 3.1) * 0.28);
    vec3 N = normalize(vec3(-slope.x, -slope.y, 1.0));
    vec3 L = normalize(u_sun_dir);
    vec3 V = vec3(0.0, 0.0, 1.0);
    vec3 H = normalize(L + V);

    // 7. 4-Layer Photorealistic Ocean Shading
    float depth_mix = clamp(swell_peak * 0.54 + n_macro.r * 0.48 + n_med.g * 0.16 - 0.14 + rip_h * 0.16, 0.0, 1.0);
    vec3 water_col = mix(u_col_deep, u_col_mid, depth_mix);

    // Vibrant turquoise subsurface bubble scattering glowing beneath & around churning foam!
    float sub_mask = smoothstep(0.28, 0.80, surf_curtain + froth * 0.18 - 0.04);
    water_col = mix(water_col, u_col_sub, sub_mask * (0.58 + 0.20 * f_coarse.g));

    // Smooth liquid fold relief across wave troughs & eddy rings
    float diff = clamp(dot(N, L), 0.0, 1.0);
    water_col *= (0.78 + 0.34 * diff);

    // Deep trough contrast right next to churning crests
    float trough_ao = smoothstep(0.28, 0.06, surf_curtain) * 0.18;
    water_col *= (1.0 - trough_ao);

    // Silky Fresnel sky sheen + clean sunlit liquid highlights (zero noisy grain)
    float fres = pow(1.0 - clamp(N.z, 0.0, 1.0), 2.2) * 0.34;
    float spec = pow(max(dot(N, H), 0.0), 24.0) * (0.40 + 0.32 * u_chop);
    water_col += u_col_spec * (fres + spec) * (1.0 - foam * 0.78);

    // Crisp multi-tone snow-white sea foam (soft cool-white underside -> crisp bright white crests!)
    vec3 foam_shaded = mix(u_col_sub * 0.40 + vec3(0.54), u_col_foam, clamp(0.50 + 0.55 * diff + foam_lip * 0.35, 0.0, 1.0));
    vec3 col = mix(water_col, foam_shaded, foam);

    // Optional Bioluminescent Night glow on breaking foam & interactive wakes!
    if (u_biolum > 0.01) {
        float bio = clamp(foam * 0.90 + foam_rip * 1.65 + eddy_shear * 0.70, 0.0, 1.0);
        col += vec3(0.05, 0.84, 1.0) * pow(bio, 1.45) * u_biolum * 0.75;
    }

    // Subtle interactive pointer ring when user moves Left Stick / D-Pad to stir the sea
    if (u_cursor.z > 0.01) {
        vec2 cd = uv - u_cursor.xy;
        cd.x *= aspect;
        float cr = length(cd);
        float ring = exp(-pow((cr - 0.024) * 180.0, 2.0)) * 0.85;
        float dot_c = exp(-pow(cr * 220.0, 2.0)) * 0.55;
        col = mix(col, vec3(0.95, 1.0, 1.0), clamp((ring + dot_c) * u_cursor.z, 0.0, 0.85));
    }

    // Very subtle natural aerial lens vignette
    vec2 vc = uv - 0.5;
    col *= (1.0 - dot(vc, vc) * 0.24);

    gl_FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
"""

# ---------------------------------------------------------------------------
# OpenGL ES 2.0 Top-Down Coastal Cove Shader (Living Surf, Swash, Wet Sand,
# Coastal Boulders & Ocean-Breeze Jungle Foliage Canopy)
# ---------------------------------------------------------------------------
COAST_FRAG_SRC = b"""
precision highp float;

varying vec2 v_uv;

uniform sampler2D u_noise_tex;
uniform sampler2D u_land_col;
uniform sampler2D u_land_mask;

uniform vec2 u_res;
uniform float u_time;
uniform float u_chop;
uniform float u_rogue;
uniform float u_pixel_scale;
uniform float u_foam_bias;
uniform float u_biolum;

uniform vec3 u_col_deep;
uniform vec3 u_col_mid;
uniform vec3 u_col_sub;
uniform vec3 u_col_foam;
uniform vec3 u_col_spec;
uniform vec3 u_sun_dir;
uniform vec3 u_land_tint;

uniform vec4 u_eddies[3];
uniform vec4 u_ripples[6];
uniform vec3 u_cursor;

const mat2 ROT37 = mat2(0.7986, -0.6018, 0.6018, 0.7986);
const mat2 ROT23 = mat2(0.9205,  0.3907, -0.3907, 0.9205);

void main() {
    // Crisp pixel quantization (1x native 640x480 .. 4x stylized retro pixel beach)
    vec2 frag_px = gl_FragCoord.xy;
    if (u_pixel_scale > 1.05) {
        frag_px = floor(frag_px / u_pixel_scale) * u_pixel_scale + 0.5 * u_pixel_scale;
    }
    vec2 uv = frag_px / u_res;
    // Flip Y for top-down terrain textures (row 0 = top of screen)
    vec2 tuv = vec2(uv.x, 1.0 - uv.y);
    float aspect = u_res.x / u_res.y;
    float t = u_time;

    // 1. Sample terrain mask & apply subtle live ocean-breeze sway to tropical jungle foliage!
    vec4 m_raw = texture2D(u_land_mask, tuv);
    float fol_m = m_raw.b;
    vec2 sway = vec2(0.0);
    if (fol_m > 0.05) {
        sway = vec2(
            sin(t * 2.0 + uv.y * 20.0 + uv.x * 11.0),
            cos(t * 1.6 + uv.y * 17.0 - uv.x * 13.0)
        ) * (0.0022 * fol_m * (0.65 + 0.55 * u_chop));
    }

    vec4 l_col = texture2D(u_land_col, clamp(tuv + sway, 0.001, 0.999));
    vec4 l_msk = texture2D(u_land_mask, clamp(tuv + sway * 0.5, 0.001, 0.999));
    float rock_m = l_msk.g;

    // Signed inland distance from mean waterline (negative = ocean, 0 = shore, positive = beach/cliff)
    float sd = (m_raw.r - 0.50) / 1.15;

    // Full-resolution 640x480 GPU micro-detail: razor-crisp botanical leaf clusters, fractured rock & fine sand!
    vec2 pa = vec2(uv.x * aspect, uv.y);
    vec4 n_rock = texture2D(u_noise_tex, pa * 11.5);
    vec4 n_fine = texture2D(u_noise_tex, (ROT37 * pa) * 24.0);
    vec3 land_rgb = l_col.rgb * u_land_tint;

    if (fol_m > 0.10) {
        // High-frequency multi-scale aerial jungle leaf clusters with crisp dark needle crevices!
        vec2 fp = pa + sway * 1.4;
        vec4 lf1 = texture2D(u_noise_tex, fp * 16.5);
        vec4 lf2 = texture2D(u_noise_tex, (ROT23 * fp) * 34.0);
        float leaf_clump = lf1.a * 0.56 + lf2.g * 0.44;
        float leaf_tip   = smoothstep(0.58, 0.92, lf2.a * 0.65 + lf1.g * 0.35);
        float shade = 0.50 + 0.78 * smoothstep(0.18, 0.86, leaf_clump);
        land_rgb = land_rgb * shade + vec3(0.11, 0.16, 0.01) * leaf_tip * u_land_tint;
    } else if (rock_m > 0.10) {
        // Sharp weathered limestone crags, dark basalt crevices & bright chalky rock grit
        float crag = n_rock.g * 0.58 + n_fine.a * 0.42;
        float fissure = smoothstep(0.18, 0.36, n_rock.a) * 0.25 + 0.75;
        land_rgb *= (0.72 + 0.52 * crag) * fissure;
    } else {
        // Smooth sunlit warm apricot-cream sand with ultra-fine natural beach grain
        float grain = (n_fine.r - 0.5) * 0.032 + (n_rock.g - 0.5) * 0.022;
        land_rgb += vec3(grain, grain * 0.92, grain * 0.80);
    }

    // 2. Interactive water ripples & whirlpool vortex (in ocean & shallow surf)
    vec2 p_sea = uv;
    float eddy_foam = 0.0;
    vec4 ue = u_eddies[2];
    if (abs(ue.w) > 0.01 && sd < 0.08) {
        vec2 ed = p_sea - ue.xy;
        ed.x *= aspect;
        float r2 = dot(ed, ed);
        float fall = exp(-r2 / max(0.002, ue.z * ue.z));
        float ang = ue.w * fall * 1.25;
        float ca = cos(ang), sa = sin(ang);
        vec2 rd = vec2(ed.x * ca - ed.y * sa, ed.x * sa + ed.y * ca);
        rd.x /= aspect;
        p_sea = ue.xy + rd;
        eddy_foam = fall * sqrt(r2 / max(0.001, ue.z * ue.z)) * abs(ue.w) * 0.55;
    }

    float rip_h = 0.0;
    vec2 rip_grad = vec2(0.0);
    float rip_foam = 0.0;
    for (int i = 0; i < 6; i++) {
        vec4 rp = u_ripples[i];
        float age = t - rp.z;
        if (age > 0.0 && age < 4.5 && rp.w > 0.01) {
            vec2 d = uv - rp.xy;
            d.x *= aspect;
            float dist = length(d) + 0.0001;
            float front = age * 0.22;
            float env = exp(-abs(dist - front) * 16.0) * exp(-age * 0.90) * rp.w;
            float phase = dist * 60.0 - age * 14.5;
            float wv = sin(phase) * env;
            rip_h += wv;
            rip_grad += (d / dist) * (cos(phase) * env * 1.9);
            rip_foam += max(0.0, wv) * exp(-age * 1.3) * 0.48;
        }
    }

    // 3. Animated Shoreward Wave Trains & Scalloped Beach Swash Run-Up!
    vec2 pas = vec2(p_sea.x * aspect, p_sea.y);
    // Smooth shoreward onshore ocean drift (moving left -> right toward the golden beach)
    vec4 n_mac = texture2D(u_noise_tex, pas * 0.58 + vec2(-t * 0.042, t * 0.010));
    vec4 n_med = texture2D(u_noise_tex, (ROT37 * pas) * 1.25 + vec2(-t * 0.070, -t * 0.016));
    vec2 warp = (vec2(n_mac.r, n_med.r) - 0.5) * (0.095 + 0.045 * u_chop);
    vec2 pw = pas + warp + rip_grad * 0.014;

    // Gentle organic scalloped wave lobes washing up & receding smoothly on the golden beach
    float scallop = sin(uv.y * 8.5 + n_mac.r * 2.8) * 0.022
                  + sin(uv.y * 16.5 - t * 0.40 + n_med.r * 2.1) * 0.010;

    // Dual rolling swash wave set (swift smooth rush up the sand, lingering retreat)
    float s1 = sin(t * 0.78 - uv.y * 2.1 + n_mac.r * 1.5);
    float s2 = sin(t * 1.22 + uv.y * 3.8 + 1.4);
    float swash_pulse = clamp(s1 * 0.64 + s2 * 0.36, -1.0, 1.0);
    float swash_up = pow(clamp(swash_pulse * 0.5 + 0.5, 0.0, 1.0), 1.30);

    // Current shoreline reach on the beach (extends further on higher chop or rogue swell!)
    float max_reach = 0.064 + 0.032 * u_chop + 0.052 * u_rogue;
    float cur_shore = -0.022 + swash_up * max_reach + scallop;
    // Boulders partially deflect shallow swash
    float water_depth = cur_shore - sd - rock_m * 0.032;

    // Soft glistening darkened wet-sand band left smoothly above the receding waterline!
    float wet_reach = 0.052 + 0.030 * u_chop + 0.045 * u_rogue + scallop * 0.80;
    float wetness = smoothstep(wet_reach + 0.030, wet_reach - 0.048, sd) * (1.0 - rock_m * 0.72) * (1.0 - fol_m);

    // Smooth matte caramel-taupe wet sand darkening with delicate sky sheen near waterline
    vec3 sand_wet = land_rgb * vec3(0.75, 0.71, 0.66);
    float sheen_band = smoothstep(0.055, 0.0, max(0.0, sd - cur_shore)) * wetness;
    sand_wet += u_col_spec * (0.075 * sheen_band * (0.75 + 0.25 * n_med.g));
    vec3 dry_or_wet_land = mix(land_rgb, sand_wet, wetness * 0.90);

    // 4. High-Altitude Aerial Ocean Bathymetry: Deep Sapphire Reef Trough + Radiant Electric-Cyan Shallows!
    vec4 f_coarse = texture2D(u_noise_tex, pw * 1.75 + vec2(-t * 0.105, t * 0.012));
    vec4 f_fine   = texture2D(u_noise_tex, (ROT23 * pw) * 3.65 + vec2(-t * 0.145, -t * 0.018));
    vec4 f_micro  = texture2D(u_noise_tex, (ROT37 * pw) * 7.40 + vec2(-t * 0.175, 0.17));
    float cell_web = clamp(f_coarse.b * 0.62 + f_fine.b * 0.56 + f_micro.b * 0.28, 0.0, 1.0);
    float froth    = clamp(f_coarse.a * 0.52 + f_fine.a * 0.54 + f_micro.a * 0.26, 0.0, 1.0);

    // Sweeping organic underwater bathymetry matching the aerial reference photo:
    // - Deep sapphire reef canyon across upper-mid left (uv.x ~ 0.0..0.34, uv.y ~ 0.44..0.84)
    // - Glowing bright electric-cyan shoal at top-left (uv.x ~ 0.18, uv.y ~ 0.92)
    // - Wide luminous turquoise-cyan shallow shelf across bottom-left & approaching shore!
    vec2 b_uv = uv + (vec2(n_mac.r, n_med.r) - 0.5) * 0.13;
    float reef_trough = exp(-pow((b_uv.x - 0.11) / 0.24, 2.0) - pow((b_uv.y - 0.65) / 0.23, 2.0));
    float top_shoal   = exp(-pow((b_uv.x - 0.19) / 0.13, 2.0) - pow((b_uv.y - 0.93) / 0.16, 2.0));
    float bot_shoal   = exp(-pow((b_uv.x - 0.18) / 0.30, 2.0) - pow((b_uv.y - 0.16) / 0.34, 2.0));
    float shore_shelf = smoothstep(-0.36, -0.02, sd);

    float shallow_f = clamp(
        shore_shelf * 0.80
        + bot_shoal * 0.78
        + top_shoal * 0.86
        - reef_trough * 0.92
        + (n_mac.r - 0.48) * 0.24,
        0.0, 1.0
    );

    // Rich 3-stop tropical ocean gradient: Abyssal Sapphire -> Vivid Cerulean -> Electric Glowing Cyan!
    vec3 sea_col = mix(u_col_deep, u_col_mid, smoothstep(0.06, 0.54, shallow_f));
    sea_col = mix(sea_col, u_col_sub, smoothstep(0.34, 0.90, shallow_f));
    // Luminous sun-soaked shallow turquoise bloom in the brightest shoals (top-left, bottom-left & near-surf)
    float glow_bloom = smoothstep(0.64, 1.0, shallow_f + (n_med.a - 0.5) * 0.20);
    sea_col = mix(sea_col, mix(u_col_sub, vec3(0.58, 0.98, 1.0), 0.36), glow_bloom * 0.44);

    // Incoming shoreward wave trains rolling left -> right toward the beach!
    float wave_x = sd * 21.0 - t * 2.05 + n_mac.r * 2.8 + sin(uv.y * 6.8 + n_med.r * 1.9) * 0.95;
    float wt1 = sin(wave_x);
    float wt2 = sin(wave_x * 1.68 + 1.3 - t * 0.55 + n_med.g * 1.6);
    float breaker_crest = pow(clamp(wt1 * 0.62 + wt2 * 0.38, 0.0, 1.0), 1.55);

    // Crisp aerial ocean surface ripples (velvety deep-water wave creases, NO harsh noisy static!)
    float eps = 0.015;
    float hc = n_mac.g * 0.35 + n_med.g * 0.40 + f_coarse.g * 0.25;
    float hx = texture2D(u_noise_tex, (pas + vec2(eps, 0.0)) * 0.58 + vec2(-t * 0.042, t * 0.010)).g * 0.35
             + texture2D(u_noise_tex, (ROT37 * (pas + vec2(eps, 0.0))) * 1.25 + vec2(-t * 0.070, -t * 0.016)).g * 0.40
             + texture2D(u_noise_tex, pw * 1.75 + vec2(-t * 0.105 + eps, t * 0.012)).g * 0.25;
    float hy = texture2D(u_noise_tex, (pas + vec2(0.0, eps)) * 0.58 + vec2(-t * 0.042, t * 0.010)).g * 0.35
             + texture2D(u_noise_tex, (ROT37 * (pas + vec2(0.0, eps))) * 1.25 + vec2(-t * 0.070, -t * 0.016)).g * 0.40
             + texture2D(u_noise_tex, pw * 1.75 + vec2(-t * 0.105, t * 0.012 + eps)).g * 0.25;
    vec2 slope = vec2(hx - hc, hy - hc) * (1.75 + 0.75 * u_chop) + rip_grad * 0.36;
    slope.x += cos(wave_x) * 0.26 * shore_shelf;
    vec3 N = normalize(vec3(-slope.x, -slope.y, 1.0));
    vec3 L = normalize(u_sun_dir);
    vec3 H = normalize(L + vec3(0.0, 0.0, 1.0));
    float diff = clamp(dot(N, L), 0.0, 1.0);

    // Organic sunlit ocean wave texture across both sapphire troughs & turquoise shallows!
    float wave_tex = (f_coarse.g - 0.5) * 0.16 + (f_fine.g - 0.5) * 0.08;
    sea_col *= (0.78 + 0.36 * diff + wave_tex);
    float fres = pow(1.0 - clamp(N.z, 0.0, 1.0), 2.6) * 0.15;
    float spec = pow(max(dot(N, H), 0.0), 34.0) * (0.14 + 0.10 * u_chop);
    sea_col += u_col_spec * (fres + spec);

    // 5. Realistic Multi-Zone Breaking Whitewater Surf & Glassy Scalloped Swash (NEVER bleeds onto dry sand!)
    // Smooth water mask (0 on exposed sand, 1 inside water/swash)
    float water_alpha = smoothstep(-0.002, 0.014, water_depth);

    // (a) Thick billowing aerated whitewater surf plume behind the breaking wave front (water_depth 0.02..0.24)
    float surf_band = exp(-pow((water_depth - 0.085) / (0.105 + 0.032 * u_chop), 2.0));
    float soft_cloud = smoothstep(0.18, 0.80, froth * 0.66 + f_coarse.r * 0.42);
    float surf_plume = surf_band * (0.56 + 0.52 * breaker_crest + 0.34 * u_rogue)
                     * clamp(soft_cloud * 0.68 + smoothstep(0.16, 0.70, cell_web) * 0.64, 0.0, 1.0);

    // (b) Dense snowy crashing breaker front rolling right along the beach curve (water_depth 0.01..0.09)
    float crash_band = exp(-pow((water_depth - 0.040) / 0.046, 2.0));
    float crash_foam = crash_band * (0.68 + 0.42 * swash_up + 0.30 * breaker_crest)
                     * smoothstep(0.08, 0.58, froth * 0.58 + cell_web * 0.72);

    // (c) Translucent milky-lacy swash tongue sliding over the wet sand (water_depth 0.0..0.068)
    float in_swash  = smoothstep(0.0, 0.012, water_depth) * smoothstep(0.095, 0.008, water_depth);
    float swash_web = in_swash * (0.34 + 0.66 * smoothstep(0.20, 0.76, cell_web * 0.78 + froth * 0.44))
                    * (0.58 + 0.38 * swash_up);

    // (d) Crisp snowy bubble rim hugging the exact curved swash leading edge!
    float swash_lip = exp(-pow((water_depth - 0.006) / 0.009, 2.0))
                    * smoothstep(0.08, 0.50, cell_web * 0.60 + froth * 0.62) * 1.04;

    // (e) Compact wispy offshore foam clusters drifting organically in the turquoise shallows (like the photo!)
    vec2 w_off = b_uv + (vec2(f_coarse.r, f_fine.r) - 0.5) * 0.06;
    float off_ring1 = exp(-pow((w_off.x - 0.23) / 0.055, 2.0) - pow((w_off.y - 0.36) / 0.070, 2.0));
    float off_wisp2 = exp(-pow((w_off.x - 0.11) / 0.032, 2.0) - pow((w_off.y - 0.93) / 0.038, 2.0)) * 0.85;
    float off_wisp3 = exp(-pow((w_off.x - 0.38) / 0.085, 2.0) - pow((w_off.y - 0.05) / 0.075, 2.0)) * 0.90;
    float off_patch = clamp(off_ring1 + off_wisp2 + off_wisp3, 0.0, 1.0);
    float off_foam = off_patch * smoothstep(0.46, 0.88, cell_web * 0.72 + froth * 0.48) * 0.78;

    // (f) White surf splash collars wrapping around rocks & boulders in the wash zone (top headland & center!)
    float rock_splash = smoothstep(0.08, 0.55, rock_m) * smoothstep(0.065, -0.04, sd)
                      * smoothstep(0.18, 0.72, cell_web * 0.78 + froth * 0.45) * (0.65 + 0.35 * swash_up);

    // (g) Interactive user ripples & vortex spray
    float inter_foam = (rip_foam + eddy_foam) * smoothstep(0.18, 0.70, cell_web * 0.75 + froth * 0.45);

    // Strictly gate ocean/surf foam inside water_alpha so ZERO foam artifacts ever appear on dry sand!
    float wet_foam = max(max(surf_plume, crash_foam), max(swash_web, swash_lip)) * water_alpha;
    float total_foam = clamp(
        max(max(wet_foam, off_foam * water_alpha), rock_splash)
        + inter_foam * water_alpha + u_foam_bias * surf_band * water_alpha,
        0.0, 1.0
    );

    // 6. Composite Crystal-Clear Shallow Water over Golden Sand + Airy Snowy Surf Foam!
    float clarity = smoothstep(0.0, 0.095, water_depth);
    // Warm wet sand glows softly through crystal-clear shallow turquoise swash!
    vec3 shallow_water = mix(sand_wet, sea_col, clamp(0.24 + 0.76 * clarity, 0.0, 1.0));
    // Subtle milky aerated turquoise tint in active surf zone
    shallow_water = mix(shallow_water, mix(u_col_sub, u_col_foam, 0.45), surf_band * 0.28 * water_alpha);
    vec3 base_col = mix(dry_or_wet_land, shallow_water, water_alpha);

    // Pure luminous airy snow-white foam (never darkens sand or water!)
    float foam_allow = (1.0 - smoothstep(0.05, 0.35, fol_m));
    float f_final = total_foam * foam_allow;
    vec3 foam_under = mix(u_col_sub, u_col_foam, 0.76);
    vec3 foam_col = mix(foam_under, u_col_foam, clamp(0.45 + 0.50 * diff + swash_lip * 0.40 + crash_foam * 0.30, 0.0, 1.0));
    vec3 col = mix(base_col, foam_col, f_final);

    // Optional Bioluminescent Night glow on breaking waves, swash lips & ripples!
    if (u_biolum > 0.01) {
        float bio = clamp(f_final * 1.15 + swash_lip * water_alpha * 0.85 + inter_foam * 1.60, 0.0, 1.0);
        col += vec3(0.05, 0.86, 1.0) * pow(bio, 1.35) * u_biolum * 0.85;
    }

    // Subtle interactive pointer ring when user stirs the ocean
    if (u_cursor.z > 0.01) {
        vec2 cd = uv - u_cursor.xy;
        cd.x *= aspect;
        float cr = length(cd);
        float ring = exp(-pow((cr - 0.022) * 185.0, 2.0)) * 0.85;
        float dot_c = exp(-pow(cr * 225.0, 2.0)) * 0.55;
        col = mix(col, vec3(0.95, 1.0, 1.0), clamp((ring + dot_c) * u_cursor.z, 0.0, 0.85));
    }

    // Very subtle natural aerial lens vignette
    vec2 vc = uv - 0.5;
    col *= (1.0 - dot(vc, vc) * 0.14);

    gl_FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
"""

# ---------------------------------------------------------------------------
# Crisp 2D HUD Overlay Shaders (Flat Rects + SDL_ttf Text Quads)
# ---------------------------------------------------------------------------
HUD_VERT_SRC = b"""
attribute vec2 a_pos;
attribute vec2 a_uv;
varying vec2 v_uv;
uniform vec2 u_res;
void main() {
    v_uv = a_uv;
    vec2 ndc = (a_pos / u_res) * 2.0 - 1.0;
    gl_Position = vec4(ndc.x, -ndc.y, 0.0, 1.0);
}
"""

HUD_FRAG_SRC = b"""
precision mediump float;
varying vec2 v_uv;
uniform sampler2D u_tex;
uniform vec4 u_col;
uniform float u_use_tex;
void main() {
    if (u_use_tex > 0.5) {
        vec4 s = texture2D(u_tex, v_uv);
        gl_FragColor = vec4(s.rgb * u_col.rgb, s.a * u_col.a);
    } else {
        gl_FragColor = u_col;
    }
}
"""
