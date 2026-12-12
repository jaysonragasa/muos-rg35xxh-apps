#!/usr/bin/env python3
"""Procedural Open-World 3D Vice City Generator: Roads, Sidewalks, Skyscrapers, Parks, Ocean Beach & Colliders."""

from array import array
import random

from gta_core.constants import (
    BEACH_X,
    BLOCK_STRIDE,
    GRID_MAX,
    GRID_MIN,
    ROAD_WIDTH,
    SIDEWALK_W,
    WORLD_MAX,
    WORLD_MIN,
)
from gta_core.gl_engine import append_box, append_quad_y
from gta_core.math3d import circle_aabb_push


BUILDING_PALETTES = [
    # (wall_rgb, trim_rgb, window_rgb) — vibrant Vice City pastel/modern tones
    ((0.92, 0.85, 0.78), (0.98, 0.36, 0.62), (0.20, 0.34, 0.46)),  # Art Deco Pink
    ((0.76, 0.86, 0.92), (0.14, 0.86, 0.92), (0.16, 0.28, 0.42)),  # Glass Tower Cyan
    ((0.94, 0.80, 0.64), (0.96, 0.56, 0.18), (0.24, 0.32, 0.40)),  # Sunset Plaza
    ((0.80, 0.82, 0.86), (0.36, 0.58, 0.94), (0.18, 0.24, 0.36)),  # Downtown Office
    ((0.86, 0.76, 0.88), (0.72, 0.36, 0.96), (0.22, 0.26, 0.44)),  # Neon Club
    ((0.88, 0.90, 0.82), (0.24, 0.78, 0.52), (0.20, 0.34, 0.38)),  # Palm Hotel
    ((0.72, 0.66, 0.62), (0.92, 0.30, 0.28), (0.22, 0.26, 0.30)),  # Brick Lofts
]


class CityWorld:
    """Open-world 3D city geometry + fast spatial AABB colliders + road/sidewalk navigation graph."""

    def __init__(self, seed: int = 1986):
        self.rng = random.Random(seed)
        self.colliders: list[tuple[float, float, float, float]] = []  # (x0, z0, x1, z1)
        self.buildings_2d: list[tuple[float, float, float, float, tuple[float, float, float]]] = []
        self.road_coords = [i * BLOCK_STRIDE for i in range(GRID_MIN, GRID_MAX + 1)]
        self.spawn_points: list[tuple[float, float]] = []
        self.park_blocks = {(-1, 0), (1, -1)}
        self.verts = array("f")
        self._build()

    def _build(self):
        v = self.verts
        half_r = ROAD_WIDTH * 0.5
        pad = 22.0

        # 1. Base asphalt ground plane across entire city
        append_quad_y(v, WORLD_MIN - pad, WORLD_MIN - pad, BEACH_X + 6.0, WORLD_MAX + pad, 0.0, 0.19, 0.20, 0.23)

        # 2. East Coast Sandy Beach & Turquoise Vice Ocean!
        append_quad_y(v, BEACH_X + 6.0, WORLD_MIN - 80.0, BEACH_X + 44.0, WORLD_MAX + 80.0, 0.02, 0.90, 0.82, 0.62)
        append_quad_y(v, BEACH_X + 44.0, WORLD_MIN - 140.0, BEACH_X + 260.0, WORLD_MAX + 140.0, -0.05, 0.10, 0.58, 0.78)
        # Palm trees along the beach boardwalk!
        for bz in range(int(WORLD_MIN), int(WORLD_MAX), 22):
            self._add_palm_tree(BEACH_X + 12.0, float(bz))

        # 3. Road dashed yellow centerlines & white crosswalk stripes
        for rc in self.road_coords:
            # Horizontal road (along X at Z=rc)
            for bx in range(GRID_MIN, GRID_MAX):
                x_start = bx * BLOCK_STRIDE + half_r + 2.5
                x_end = (bx + 1) * BLOCK_STRIDE - half_r - 2.5
                # Crosswalks at both ends
                for s in range(-2, 3):
                    append_quad_y(v, x_start - 2.2, rc + s * 2.2 - 0.45, x_start - 0.3, rc + s * 2.2 + 0.45, 0.03, 0.88, 0.88, 0.90)
                    append_quad_y(v, x_end + 0.3, rc + s * 2.2 - 0.45, x_end + 2.2, rc + s * 2.2 + 0.45, 0.03, 0.88, 0.88, 0.90)
                # Center dashed yellow line
                x = x_start + 1.0
                while x + 3.2 < x_end:
                    append_quad_y(v, x, rc - 0.16, x + 3.2, rc + 0.16, 0.025, 0.95, 0.78, 0.18)
                    x += 6.5

            # Vertical road (along Z at X=rc)
            for bz in range(GRID_MIN, GRID_MAX):
                z_start = bz * BLOCK_STRIDE + half_r + 2.5
                z_end = (bz + 1) * BLOCK_STRIDE - half_r - 2.5
                for s in range(-2, 3):
                    append_quad_y(v, rc + s * 2.2 - 0.45, z_start - 2.2, rc + s * 2.2 + 0.45, z_start - 0.3, 0.03, 0.88, 0.88, 0.90)
                    append_quad_y(v, rc + s * 2.2 - 0.45, z_end + 0.3, rc + s * 2.2 + 0.45, z_end + 2.2, 0.03, 0.88, 0.88, 0.90)
                z = z_start + 1.0
                while z + 3.2 < z_end:
                    append_quad_y(v, rc - 0.16, z, rc + 0.16, z + 3.2, 0.025, 0.95, 0.78, 0.18)
                    z += 6.5

        # 4. City Blocks (Sidewalk slabs, Parks, Varied Multi-Story Buildings, Lampposts)
        for gx in range(GRID_MIN, GRID_MAX):
            for gz in range(GRID_MIN, GRID_MAX):
                x0 = gx * BLOCK_STRIDE + half_r
                x1 = (gx + 1) * BLOCK_STRIDE - half_r
                z0 = gz * BLOCK_STRIDE + half_r
                z1 = (gz + 1) * BLOCK_STRIDE - half_r
                bw = x1 - x0
                bd = z1 - z0
                cx = (x0 + x1) * 0.5
                cz = (z0 + z1) * 0.5

                # Raised concrete sidewalk slab
                append_box(v, cx, 0.11, cz, bw, 0.22, bd, 0.62, 0.64, 0.67, top_tint=1.06)

                # Corner lampposts
                for lx, lz in ((x0 + 1.1, z0 + 1.1), (x1 - 1.1, z1 - 1.1)):
                    append_box(v, lx, 2.7, lz, 0.22, 5.2, 0.22, 0.30, 0.34, 0.40)
                    append_box(v, lx, 5.35, lz, 0.65, 0.26, 0.65, 1.0, 0.94, 0.70)

                # Sidewalk NPC spawn candidates
                self.spawn_points.append((x0 + 1.6, cz))
                self.spawn_points.append((x1 - 1.6, cz))

                if (gx, gz) in self.park_blocks:
                    self._build_park_block(x0, z0, x1, z1)
                else:
                    self._build_urban_block(gx, gz, x0, z0, x1, z1)

        # 5. Low Perimeter Seawall / Highway Barriers around West/North/South edges
        wall_col = (0.48, 0.50, 0.54)
        append_box(v, WORLD_MIN - 2.0, 0.9, 0.0, 1.5, 1.8, (WORLD_MAX - WORLD_MIN) + 8.0, *wall_col)
        append_box(v, 0.0, 0.9, WORLD_MIN - 2.0, (WORLD_MAX - WORLD_MIN) + 8.0, 1.8, 1.5, *wall_col)
        append_box(v, 0.0, 0.9, WORLD_MAX + 2.0, (WORLD_MAX - WORLD_MIN) + 8.0, 1.8, 1.5, *wall_col)

    def _add_palm_tree(self, x: float, z: float, collider: bool = True):
        v = self.verts
        h = self.rng.uniform(5.2, 7.6)
        append_box(v, x, h * 0.5, z, 0.48, h, 0.48, 0.48, 0.35, 0.24)
        # Crown fronds (layered cross blocks)
        append_box(v, x, h + 0.25, z, 3.4, 0.45, 0.9, 0.16, 0.62, 0.24)
        append_box(v, x, h + 0.25, z, 0.9, 0.45, 3.4, 0.18, 0.66, 0.26)
        append_box(v, x, h + 0.65, z, 1.9, 0.55, 1.9, 0.22, 0.72, 0.30)
        if collider:
            self.colliders.append((x - 0.35, z - 0.35, x + 0.35, z + 0.35))

    def _build_park_block(self, x0: float, z0: float, x1: float, z1: float):
        v = self.verts
        cx, cz = (x0 + x1) * 0.5, (z0 + z1) * 0.5
        pw = (x1 - x0) - SIDEWALK_W * 2.0
        pd = (z1 - z0) - SIDEWALK_W * 2.0
        # Lush grass park
        append_box(v, cx, 0.24, cz, pw, 0.08, pd, 0.22, 0.64, 0.28, top_tint=1.05)
        # Cross footpaths
        append_quad_y(v, cx - 1.4, cz - pd * 0.5, cx + 1.4, cz + pd * 0.5, 0.29, 0.74, 0.72, 0.66)
        append_quad_y(v, cx - pw * 0.5, cz - 1.4, cx + pw * 0.5, cz + 1.4, 0.29, 0.74, 0.72, 0.66)
        # Central fountain plaza
        append_box(v, cx, 0.55, cz, 4.4, 0.65, 4.4, 0.78, 0.78, 0.80)
        append_quad_y(v, cx - 1.8, cz - 1.8, cx + 1.8, cz + 1.8, 0.90, 0.16, 0.72, 0.92)
        self.colliders.append((cx - 2.2, cz - 2.2, cx + 2.2, cz + 2.2))
        self.buildings_2d.append((x0 + SIDEWALK_W, z0 + SIDEWALK_W, x1 - SIDEWALK_W, z1 - SIDEWALK_W, (0.20, 0.58, 0.28)))
        # Park trees in 4 quadrants
        for sx in (-1, 1):
            for sz in (-1, 1):
                self._add_palm_tree(cx + sx * 7.2, cz + sz * 7.2)

    def _build_urban_block(self, gx: int, gz: int, x0: float, z0: float, x1: float, z1: float):
        v = self.verts
        ix0, iz0 = x0 + SIDEWALK_W, z0 + SIDEWALK_W
        ix1, iz1 = x1 - SIDEWALK_W, z1 - SIDEWALK_W
        iw = ix1 - ix0
        id_ = iz1 - iz0
        downtown = (abs(gx) <= 1 and abs(gz) <= 1)

        # Split block into 2x2 building plots with alleyways between them!
        alley = 2.0
        half_w = (iw - alley) * 0.5
        half_d = (id_ - alley) * 0.5
        for px in range(2):
            for pz in range(2):
                bx0 = ix0 + px * (half_w + alley)
                bz0 = iz0 + pz * (half_d + alley)
                bx1 = bx0 + half_w
                bz1 = bz0 + half_d
                bw = bx1 - bx0
                bd = bz1 - bz0
                bcx = (bx0 + bx1) * 0.5
                bcz = (bz0 + bz1) * 0.5

                wall_col, trim_col, win_col = self.rng.choice(BUILDING_PALETTES)
                if downtown:
                    bh = self.rng.uniform(16.0, 36.0)
                else:
                    bh = self.rng.uniform(8.0, 20.0)

                # Main tower body
                append_box(v, bcx, 0.22 + bh * 0.5, bcz, bw, bh, bd, *wall_col)

                # Illuminated horizontal window bands (fast & crisp low-poly look!)
                wy = 3.2
                while wy + 1.4 < bh - 1.2:
                    append_box(v, bcx, 0.22 + wy, bcz, bw + 0.14, 1.15, bd + 0.14, *win_col, top_tint=1.0)
                    wy += 3.2

                # Ground-floor shopfront awning / neon band
                append_box(v, bcx, 2.2, bcz, bw + 0.28, 0.42, bd + 0.28, *trim_col)

                # Rooftop neon trim + penthouse / AC unit
                append_box(v, bcx, 0.22 + bh + 0.28, bcz, bw + 0.24, 0.56, bd + 0.24, *trim_col)
                if bh > 14.0:
                    append_box(v, bcx, 0.22 + bh + 1.5, bcz, bw * 0.55, 2.2, bd * 0.55,
                               wall_col[0] * 0.85, wall_col[1] * 0.85, wall_col[2] * 0.85)

                self.colliders.append((bx0, bz0, bx1, bz1))
                self.buildings_2d.append((bx0, bz0, bx1, bz1, wall_col))

    def resolve_circle(self, x: float, z: float, radius: float) -> tuple[float, float, bool]:
        """Push an entity/vehicle out of buildings & city world boundaries."""
        hit = False
        # World perimeter clamps (allow walking onto sandy beach, stop before deep water!)
        if x < WORLD_MIN + radius:
            x = WORLD_MIN + radius; hit = True
        elif x > BEACH_X + 38.0 - radius:
            x = BEACH_X + 38.0 - radius; hit = True
        if z < WORLD_MIN + radius:
            z = WORLD_MIN + radius; hit = True
        elif z > WORLD_MAX - radius:
            z = WORLD_MAX - radius; hit = True

        for bx0, bz0, bx1, bz1 in self.colliders:
            if x + radius < bx0 or x - radius > bx1 or z + radius < bz0 or z - radius > bz1:
                continue
            x, z, h = circle_aabb_push(x, z, radius, bx0, bz0, bx1, bz1)
            if h:
                hit = True
        return x, z, hit

    def raycast_buildings(self, ox: float, oz: float, dx: float, dz: float, max_dist: float) -> float:
        """Fast 2D slab raycast against building AABBs so bullets don't shoot through skyscrapers."""
        best = max_dist
        inv_x = (1.0 / dx) if abs(dx) > 1e-6 else 1e12
        inv_z = (1.0 / dz) if abs(dz) > 1e-6 else 1e12
        for bx0, bz0, bx1, bz1 in self.colliders:
            t1 = (bx0 - ox) * inv_x
            t2 = (bx1 - ox) * inv_x
            tmin = min(t1, t2)
            tmax = max(t1, t2)
            t3 = (bz0 - oz) * inv_z
            t4 = (bz1 - oz) * inv_z
            tmin = max(tmin, min(t3, t4))
            tmax = min(tmax, max(t3, t4))
            if tmax >= max(0.0, tmin) and tmin < best:
                best = max(0.0, tmin)
        return best
