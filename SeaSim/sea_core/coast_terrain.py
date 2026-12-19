#!/usr/bin/env python3
"""
Procedural Top-Down Tropical Coastline Terrain Generator (Fast Cached 400x300 Dual RGBA Maps).

Generates & caches once (~1.0s first boot on ARM64 Cortex-A53, <5ms subsequent boots):
  - col_bytes  (400x300 RGBA):
      RGB = Warm apricot-cream beach sand, jagged 3D-lit coastal boulders with tight contact shadows,
            exposed craggy grey-white limestone cliff ledges, and multi-layered tropical jungle canopy.
      A   = Normalized terrain elevation (0.0=deep ocean .. 0.50=mean waterline .. 1.0=high cliff).
  - mask_bytes (400x300 RGBA):
      R   = Smooth signed shore height (for scalloped swash wave run-up & glistening wet sand)
      G   = Coastal boulder / cliff rock mask (drives frothy rock-splash surf collars & 640x480 rock grain)
      B   = Tropical foliage canopy mask (drives live ocean-breeze leaf sway & 640x480 botanical leaf detail)
      A   = Cast shadow & ambient occlusion factor
"""

import math
import os
import random
import zlib

from sea_core.constants import APP_DIR

COAST_W = 400
COAST_H = 300
COAST_CACHE_PATH = os.path.join(APP_DIR, "coast_terrain_v2.bin.z")

_N_SZ = 64
_N_MASK = _N_SZ - 1


def _build_noise_grid(seed: int = 2026) -> list[float]:
    rng = random.Random(seed)
    return [rng.random() for _ in range(_N_SZ * _N_SZ)]


def _vnoise_lut(x: float, y: float, grid: list[float]) -> float:
    ix = int(x) if x >= 0.0 else int(x) - 1
    iy = int(y) if y >= 0.0 else int(y) - 1
    fx = x - ix
    fy = y - iy
    sx = fx * fx * (3.0 - 2.0 * fx)
    sy = fy * fy * (3.0 - 2.0 * fy)
    x0 = ix & _N_MASK
    y0 = (iy & _N_MASK) << 6
    x1 = (ix + 1) & _N_MASK
    y1 = ((iy + 1) & _N_MASK) << 6
    a = grid[y0 | x0]
    b = grid[y0 | x1]
    c = grid[y1 | x0]
    d = grid[y1 | x1]
    ab = a + (b - a) * sx
    return ab + (c + (d - c) * sx - ab) * sy


def _fbm2_lut(x: float, y: float, grid: list[float]) -> float:
    return (
        _vnoise_lut(x, y, grid) * 0.58
        + _vnoise_lut(x * 2.13 + 11.7, y * 2.13 + 5.3, grid) * 0.28
        + _vnoise_lut(x * 4.31 + 3.1, y * 4.31 + 19.9, grid) * 0.14
    )


def _clamp01(x: float) -> float:
    return 0.0 if x <= 0.0 else (1.0 if x >= 1.0 else x)


def _smoothstep(e0: float, e1: float, x: float) -> float:
    t = (x - e0) / (e1 - e0)
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0
    return t * t * (3.0 - 2.0 * t)


def _shore_x(v: float, g: list[float]) -> float:
    """Gentle natural crescent cove shoreline matching aerial tropical beach photography."""
    # Upper rocky headland slightly left, broad sweeping middle cove, lower beach curves gently left
    cove = 0.568 + 0.036 * math.sin(v * math.pi * 1.12 - 0.18) - 0.024 * math.sin(v * math.pi * 2.35 + 0.45)
    wiggle = (_vnoise_lut(v * 5.2, 1.7, g) - 0.5) * 0.036 + (_vnoise_lut(v * 11.5, 4.9, g) - 0.5) * 0.012
    return cove + wiggle


def _cliff_x(v: float, g: list[float]) -> float:
    """Jagged limestone cliff & jungle border along the right side."""
    # Upper-right jungle starts ~0.77, mid-beach opens to ~0.83, lower-right rocky cliff juts out to ~0.75!
    base = 0.818 + 0.030 * math.sin(v * math.pi * 1.25)
    if v < 0.22:
        base -= (0.22 - v) * 0.32
    elif v > 0.68:
        base -= (v - 0.68) * 0.36
    jagged = (_fbm2_lut(v * 6.8, 2.3, g) - 0.5) * 0.085
    return base + jagged


def build_or_load_coast_maps(cache_path: str = COAST_CACHE_PATH) -> tuple[bytes, bytes]:
    """Return (col_rgba_bytes, mask_rgba_bytes) for 400x300 coastal terrain, zlib-cached."""
    plane_sz = COAST_W * COAST_H * 4
    total_sz = plane_sz * 2
    try:
        if os.path.isfile(cache_path):
            with open(cache_path, "rb") as f:
                blob = f.read()
            raw = zlib.decompress(blob) if cache_path.endswith(".z") else blob
            if len(raw) == total_sz:
                return raw[:plane_sz], raw[plane_sz:]
    except (OSError, zlib.error):
        pass

    rng = random.Random(20261221)
    grid = _build_noise_grid(4099)
    col = bytearray(plane_sz)
    msk = bytearray(plane_sz)

    w_f = float(COAST_W - 1)
    h_f = float(COAST_H - 1)
    shores = [_shore_x(y / h_f, grid) for y in range(COAST_H)]
    cliffs = [_cliff_x(y / h_f, grid) for y in range(COAST_H)]
    us = [x / w_f for x in range(COAST_W)]

    # 1. Base Pass: Fast ocean seabed skip + smooth apricot-cream beach sand + craggy grey limestone cliff
    for y in range(COAST_H):
        v = y / h_f
        sx = shores[y]
        cx = cliffs[y]
        row_off = y * COAST_W * 4
        # Pixels far left of shoreline are deep ocean; encode smooth signed shore distance cheaply!
        land_start_x = max(0, int((sx - 0.14) * w_f))
        for x in range(land_start_x):
            u = us[x]
            sd = u - sx
            off = row_off + x * 4
            col[off] = 195
            col[off + 1] = 166
            col[off + 2] = 134
            col[off + 3] = max(0, min(255, int((0.50 + sd * 0.92) * 255)))
            sh_enc = 0.50 + sd * 1.15
            msk[off] = 0 if sh_enc <= 0.0 else (255 if sh_enc >= 1.0 else int(sh_enc * 255))
            msk[off + 3] = 255

        for x in range(land_start_x, COAST_W):
            u = us[x]
            sd = u - sx
            n_c = _vnoise_lut(u * 9.0, v * 7.0, grid)
            n_f = _vnoise_lut(u * 44.0 + 7.1, v * 36.0 + 2.9, grid)

            # Photorealistic warm pale apricot-cream tropical dry sand (#F6DFC2) -> warm beige near wash
            grain = (n_f - 0.5) * 0.045 + (n_c - 0.5) * 0.055
            dry_f = _smoothstep(-0.01, 0.18, sd)
            r = 0.85 + 0.115 * dry_f + grain
            g = 0.72 + 0.145 * dry_f + grain * 0.92
            b = 0.57 + 0.165 * dry_f + grain * 0.82

            elev = _clamp01(0.50 + sd * 0.92 + (n_c - 0.5) * 0.025)
            rock_m = 0.0
            ao = 1.0

            # Craggy weathered grey-white limestone & dark basalt cliff ledge on right border
            cliff_d = u - cx
            if cliff_d > -0.045:
                cf = _smoothstep(-0.022, 0.018, cliff_d + (n_c - 0.5) * 0.040)
                if cf > 0.01:
                    crag = _fbm2_lut(u * 22.0 + 13.0, v * 17.0 + 9.0, grid)
                    crag2 = _vnoise_lut(u * 62.0 + 3.0, v * 52.0 + 17.0, grid)
                    # Sharp ridged limestone cracks & bright chalky rock ledges (just like lower-right photo!)
                    ridge = abs(crag - 0.48) * 2.0
                    rk_tone = 0.28 + 0.46 * crag + (crag2 - 0.5) * 0.22 - (1.0 - ridge) * 0.12
                    # Warm dusty limestone highlights with cool grey basalt crevices
                    rk_r = rk_tone * 1.04 + 0.03
                    rk_g = rk_tone * 1.01 + 0.02
                    rk_b = rk_tone * 0.96 + 0.01
                    if cliff_d < 0.012:
                        ao *= (1.0 - _smoothstep(-0.035, 0.004, cliff_d) * 0.22)
                    r = r + (rk_r - r) * cf
                    g = g + (rk_g - g) * cf
                    b = b + (rk_b - b) * cf
                    elev = max(elev, 0.70 + cf * 0.24 + crag * 0.06)
                    rock_m = max(rock_m, cf)

            off = row_off + x * 4
            col[off] = int(_clamp01(r) * 255)
            col[off + 1] = int(_clamp01(g) * 255)
            col[off + 2] = int(_clamp01(b) * 255)
            col[off + 3] = int(_clamp01(elev) * 255)

            sh_enc = _clamp01(0.50 + sd * 1.15)
            msk[off] = int(sh_enc * 255)
            msk[off + 1] = int(_clamp01(rock_m) * 255)
            msk[off + 2] = 0
            msk[off + 3] = int(_clamp01(ao) * 255)

    # 2. Jagged Coastal Boulders & Tide-Pool Rocks (matching the aerial photo's iconic rock placement!)
    # Format: (u, v, rx, ry, ang, tone_mult, is_dark)
    boulders = [
        # Top surf headland rocky outcrop (washed by crashing whitewater!)
        (0.545, 0.025, 0.044, 0.034, 0.25, 0.90, False),
        (0.610, 0.030, 0.034, 0.028, 1.30, 0.84, False),
        (0.648, 0.068, 0.028, 0.036, 0.85, 0.56, True),
        (0.565, 0.095, 0.034, 0.028, 2.15, 0.96, False),
        (0.608, 0.125, 0.020, 0.026, 0.40, 0.88, False),
        (0.568, 0.185, 0.034, 0.030, 0.72, 0.98, False),
        (0.672, 0.030, 0.015, 0.020, 0.10, 0.78, False),
        # Upper-mid scattered beach rocks & pale coral stones
        (0.706, 0.212, 0.024, 0.026, 0.45, 0.54, True),
        (0.668, 0.235, 0.015, 0.017, 1.10, 1.18, False),  # pale chalky limestone boulder
        (0.768, 0.235, 0.026, 0.025, 1.85, 0.82, False),
        (0.752, 0.282, 0.016, 0.015, 0.30, 0.68, True),
        (0.782, 0.295, 0.020, 0.022, 0.95, 0.78, False),
        (0.686, 0.342, 0.013, 0.016, 0.60, 0.66, True),
        (0.654, 0.340, 0.017, 0.015, 1.50, 0.86, False),
        (0.735, 0.382, 0.018, 0.022, 2.20, 0.74, False),
        (0.778, 0.378, 0.014, 0.015, 0.50, 0.62, True),
        # Iconic center-beach elongated dark olive-basalt hero boulder + cluster!
        (0.682, 0.495, 0.021, 0.048, 0.08, 0.44, True),
        (0.708, 0.482, 0.013, 0.017, 1.15, 0.66, True),
        (0.616, 0.422, 0.016, 0.018, 0.90, 0.72, False),
        (0.756, 0.462, 0.011, 0.011, 0.40, 0.42, True),
        (0.774, 0.495, 0.013, 0.017, 1.75, 0.60, True),
        (0.802, 0.525, 0.016, 0.022, 2.05, 0.74, False),
        (0.745, 0.602, 0.012, 0.014, 0.35, 0.42, True),
        (0.802, 0.615, 0.022, 0.026, 1.35, 0.56, True),
        # Lower beach solitary dark stone + rugged rocky lower-right promontory
        (0.658, 0.818, 0.014, 0.011, 0.15, 0.60, True),
        (0.790, 0.742, 0.030, 0.032, 0.85, 0.46, True),
        (0.755, 0.878, 0.024, 0.028, 1.70, 0.52, True),
        (0.748, 0.955, 0.038, 0.038, 0.45, 0.58, True),
        (0.822, 0.945, 0.048, 0.046, 2.15, 0.72, False),
        (0.682, 0.955, 0.016, 0.018, 0.95, 0.95, False),
    ]
    # Add 32 natural small coastal cobbles & pebbles along upper sand & cliff margin
    for _ in range(32):
        rv = rng.uniform(0.03, 0.97)
        sh = shores[int(rv * h_f)]
        cl = cliffs[int(rv * h_f)]
        ru = rng.uniform(sh + 0.04, min(0.86, cl + 0.03))
        rad = rng.uniform(0.005, 0.012)
        boulders.append((
            ru, rv, rad, rad * rng.uniform(0.75, 1.30),
            rng.uniform(0.0, 3.14), rng.uniform(0.42, 0.96), rng.random() < 0.50,
        ))

    aspect = COAST_W / float(COAST_H)
    for b_idx, (bu, bv, rx, ry, ang, tone, is_dark) in enumerate(boulders):
        ca, sa = math.cos(ang), math.sin(ang)
        p1, p2, p3 = rng.uniform(0, 6.28), rng.uniform(0, 6.28), rng.uniform(0, 6.28)
        pad_x = int((rx * 1.65 + 0.014) * COAST_W) + 2
        pad_y = int((ry * 1.65 + 0.014) * COAST_H) + 2
        cx_px, cy_px = int(bu * COAST_W), int(bv * COAST_H)
        x0, x1 = max(0, cx_px - pad_x), min(COAST_W, cx_px + pad_x)
        y0, y1 = max(0, cy_px - pad_y), min(COAST_H, cy_px + pad_y)
        seed_off = (b_idx * 7.3) % 41.0

        # Tight realistic contact shadow offset slightly toward bottom-right
        sh_du, sh_dv = 0.0055, 0.0065
        for y in range(y0, y1):
            v = y / h_f
            row_off = y * COAST_W * 4
            for x in range(x0, x1):
                u = us[x]
                sdu = u - (bu + sh_du)
                sdv = (v - (bv + sh_dv)) / aspect
                lsx = (sdu * ca + sdv * sa) / rx
                lsy = (-sdu * sa + sdv * ca) / ry
                sr2 = lsx * lsx + lsy * lsy
                if sr2 < 1.18:
                    sr = math.sqrt(sr2)
                    sf = (1.0 - _smoothstep(0.72, 1.08, sr)) * 0.36
                    off = row_off + x * 4
                    inv = 1.0 - sf
                    col[off] = int(col[off] * inv)
                    col[off + 1] = int(col[off + 1] * inv)
                    col[off + 2] = int(col[off + 2] * inv)
                    msk[off + 3] = int(msk[off + 3] * (1.0 - sf * 0.7))

                du = u - bu
                dv = (v - bv) / aspect
                lx = (du * ca + dv * sa) / rx
                ly = (-du * sa + dv * ca) / ry
                r2 = lx * lx + ly * ly
                if r2 > 1.75:
                    continue
                theta = math.atan2(ly, lx)
                # Craggy multi-faceted angular coastal rock silhouette
                lobe = (
                    1.0
                    + 0.17 * math.sin(theta * 3.0 + p1)
                    + 0.10 * math.cos(theta * 5.0 + p2)
                    + 0.05 * math.sin(theta * 7.0 + p3)
                )
                dist = math.sqrt(r2) / lobe
                if dist < 1.0:
                    # Sharp anti-aliased rock boundary (zero airbrushed halo!)
                    edge = 1.0 - _smoothstep(0.90, 1.0, dist)
                    nz = math.sqrt(max(0.05, 1.0 - dist * dist))
                    ndotl = _clamp01((-lx * 0.58 - ly * 0.42 + nz * 0.85) * 0.84)
                    tex = _fbm2_lut(u * 56.0 + seed_off, v * 56.0 + seed_off * 0.7, grid)
                    crack = _vnoise_lut(u * 120.0 + seed_off, v * 120.0, grid)
                    # Faceted rocky crevices & sunlit chalk highlights
                    facet = (tex - 0.48) * 0.34 + (crack - 0.5) * 0.16
                    base_lum = (0.17 if is_dark else 0.38) * tone
                    lum = base_lum + (0.46 * tone) * ndotl + facet
                    rr = _clamp01(lum * (1.06 if is_dark else 1.03))
                    gg = _clamp01(lum * (1.03 if is_dark else 1.01))
                    bb = _clamp01(lum * (0.88 if is_dark else 0.94))

                    off = row_off + x * 4
                    col[off] = int(col[off] + (rr * 255.0 - col[off]) * edge)
                    col[off + 1] = int(col[off + 1] + (gg * 255.0 - col[off + 1]) * edge)
                    col[off + 2] = int(col[off + 2] + (bb * 255.0 - col[off + 2]) * edge)
                    b_elev = min(255, int((0.68 + 0.24 * nz) * 255.0))
                    if b_elev > col[off + 3]:
                        col[off + 3] = b_elev
                    rm = int(edge * 255.0)
                    if rm > msk[off + 1]:
                        msk[off + 1] = rm

    # 3. Crisp Multi-Scale Tropical Jungle Foliage Canopy (Right Cliff Edge — Leaves & Dark Crevices!)
    # Leave iconic pale rocky limestone cliff exposed on the lower-right promontory (v = 0.72..0.90)
    # and along thin rocky hillside gaps, matching the aerial reference photo!
    canopy_clusters = []

    # (a) Dense upper-to-mid lush jungle ridge (v = 0.00 .. 0.75)
    for i in range(135):
        fv = rng.uniform(0.0, 0.76)
        cl = cliffs[int(fv * h_f)]
        # Keep a narrow pale limestone/soil hillside gap peeking around (u ~ 0.95, v ~ 0.22..0.28)
        if 0.18 < fv < 0.28 and rng.random() < 0.35:
            fu = rng.uniform(cl - 0.008, 0.91)
        else:
            fu = rng.uniform(cl - 0.008, 1.01)
        rad = rng.uniform(0.015, 0.036)
        # Upper-right top edge has a slightly deeper emerald tree shadow patch like the photo!
        hi_bias = -0.18 if (fv < 0.15 and fu > 0.88) else 0.0
        canopy_clusters.append((fu, fv, rad, _clamp01(rng.uniform(0.08, 0.98) + hi_bias)))

    # (b) Top-right overhanging lush branch tips
    for _ in range(22):
        canopy_clusters.append((
            rng.uniform(0.70, 0.92), rng.uniform(0.0, 0.07),
            rng.uniform(0.014, 0.028), rng.uniform(0.25, 0.95),
        ))

    # (c) Mid-lower lush green shelf above the exposed grey lower-right cliff (v = 0.55..0.77)
    for _ in range(36):
        fv = rng.uniform(0.55, 0.77)
        cl = cliffs[int(fv * h_f)]
        fu = rng.uniform(cl - 0.005, 0.98)
        canopy_clusters.append((fu, fv, rng.uniform(0.014, 0.032), rng.uniform(0.12, 0.92)))

    # (d) Bottom-right cliff-clinging bright lime scrub patches (leaving grey limestone rock exposed above!)
    for _ in range(32):
        canopy_clusters.append((
            rng.uniform(0.81, 1.01), rng.uniform(0.89, 1.01),
            rng.uniform(0.014, 0.032), rng.uniform(0.15, 0.95),
        ))

    # Layer deep shadow under-canopy first, then bright sunlit yellow-lime crowns on top
    canopy_clusters.sort(key=lambda c: c[3])

    for c_idx, (fu, fv, rad, crown_hi) in enumerate(canopy_clusters):
        pad_x = int((rad * 1.38 + 0.010) * COAST_W) + 2
        pad_y = int((rad * 1.38 + 0.010) * COAST_H) + 2
        cx_px, cy_px = int(fu * COAST_W), int(fv * COAST_H)
        x0, x1 = max(0, cx_px - pad_x), min(COAST_W, cx_px + pad_x)
        y0, y1 = max(0, cy_px - pad_y), min(COAST_H, cy_px + pad_y)
        p_off = (c_idx * 5.7) % 53.0

        for y in range(y0, y1):
            v = y / h_f
            row_off = y * COAST_W * 4
            for x in range(x0, x1):
                u = us[x]
                # Tight shadow cast onto sand/cliff beneath overhanging bushes
                sdu = u - (fu - 0.008)
                sdv = (v - (fv + 0.008)) / aspect
                sr2 = (sdu * sdu + sdv * sdv) / (rad * rad)
                if sr2 < 1.15:
                    off = row_off + x * 4
                    if msk[off + 2] < 90:
                        sr = math.sqrt(sr2)
                        sf = (1.0 - _smoothstep(0.62, 1.08, sr)) * 0.34
                        inv = 1.0 - sf
                        col[off] = int(col[off] * inv)
                        col[off + 1] = int(col[off + 1] * inv)
                        col[off + 2] = int(col[off + 2] * inv)

                du = u - fu
                dv = (v - fv) / aspect
                r_raw = math.hypot(du, dv)
                if r_raw > rad * 1.25:
                    continue

                # Jagged leafy silhouette with crisp botanical crevices (zero cotton-ball blur!)
                leaf_n = _vnoise_lut(u * 92.0 + p_off, v * 76.0 + p_off * 0.6, grid)
                leaf_m = _vnoise_lut(u * 175.0 + p_off * 1.3, v * 145.0, grid)
                d = r_raw / (rad * (0.72 + 0.48 * leaf_n))
                if d < 1.0:
                    alpha = 1.0 - _smoothstep(0.76, 1.0, d)
                    # Deep dark olive-pine shadow crevices + vibrant sunlit tropical lime-chartreuse tips!
                    sun = _clamp01(0.42 - (du / rad) * 0.48 - (dv / rad) * 0.36 + (1.0 - d) * 0.44)
                    # High contrast micro-leaf sparkle
                    lit = _clamp01(sun * 0.54 + leaf_m * 0.52 + crown_hi * 0.28 - 0.24)
                    # Authentic aerial tropical foliage palette:
                    # Shadow crevice (#102604) -> mid forest (#3D740B) -> sunlit chartreuse (#93CE19)
                    fr = 0.055 + 0.525 * (lit ** 1.35)
                    fg = 0.145 + 0.665 * (lit ** 0.96)
                    fb = 0.020 + 0.095 * (lit ** 1.50)

                    off = row_off + x * 4
                    col[off] = int(col[off] + (_clamp01(fr) * 255.0 - col[off]) * alpha)
                    col[off + 1] = int(col[off + 1] + (_clamp01(fg) * 255.0 - col[off + 1]) * alpha)
                    col[off + 2] = int(col[off + 2] + (_clamp01(fb) * 255.0 - col[off + 2]) * alpha)
                    fe = int((0.86 + 0.14 * lit) * 255.0)
                    if fe > col[off + 3]:
                        col[off + 3] = fe
                    fm = int(alpha * 255.0)
                    if fm > msk[off + 2]:
                        msk[off + 2] = fm

    cb = bytes(col)
    mb = bytes(msk)
    try:
        tmp = cache_path + ".tmp"
        payload = zlib.compress(cb + mb, 9) if cache_path.endswith(".z") else (cb + mb)
        with open(tmp, "wb") as f:
            f.write(payload)
        os.replace(tmp, cache_path)
    except OSError:
        pass
    return cb, mb
