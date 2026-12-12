#!/usr/bin/env python3
"""Dust2-inspired 3D Tactical Map (de_dustblocks): Zero-overlap geometry, Bombsites A/B, Mid & Waypoint Graph."""

from array import array
from collections import deque
import math

from cs_core.gl_engine import append_box, append_quad_y
from cs_core.math3d import circle_aabb_push, ray_aabb_3d

# Clean Dust2 desert palette
SAND_FLOOR  = (0.82, 0.72, 0.54)
SITE_FLOOR  = (0.76, 0.44, 0.36)
MID_FLOOR   = (0.74, 0.66, 0.52)
WALL_SAND   = (0.86, 0.76, 0.58)
WALL_TRIM   = (0.70, 0.58, 0.42)
WALL_STONE  = (0.64, 0.59, 0.50)
CRATE_WOOD  = (0.58, 0.40, 0.22)
CRATE_DARK  = (0.44, 0.30, 0.16)
DOOR_GREEN  = (0.28, 0.38, 0.30)


class DustMap:
    """3-Lane tactical Dust2-style arena (-34..+34 X, -34..+34 Z) with zero Z-fighting geometry."""

    MIN_X, MAX_X = -34.0, 34.0
    MIN_Z, MAX_Z = -34.0, 34.0

    def __init__(self):
        self.verts = array("f")
        # 3D solid AABBs: (x0, y0, z0, x1, y1, z1) for both bullets & player movement
        self.solids: list[tuple[float, float, float, float, float, float]] = []
        # 2D minimap wall shapes: (x0, z0, x1, z1, col)
        self.radar_walls: list[tuple[float, float, float, float, tuple[float, float, float]]] = []

        # Tactical locations
        self.t_spawns = [
            (-4.0, -29.0), (0.0, -29.5), (4.0, -29.0), (-2.0, -26.5), (2.0, -26.5),
        ]
        self.ct_spawns = [
            (-4.0, 29.0), (0.0, 29.5), (4.0, 29.0), (-2.0, 26.5), (2.0, 26.5),
        ]
        # Bombsite A (East +X) and Bombsite B (West -X)
        self.site_a = (22.0, 16.0, 7.0)   # (cx, cz, radius)
        self.site_b = (-22.0, 16.0, 7.0)

        # Connected tactical waypoint graph for smart bot pathfinding (zero wall-stuck bots!)
        self.waypoints: dict[str, tuple[float, float]] = {
            "t_spawn":  (0.0, -27.0),
            "t_mid":    (0.0, -16.0),
            "t_long":   (22.0, -22.0),
            "long_a":   (24.0, -4.0),
            "site_a":   (22.0, 16.0),
            "short_a":  (10.0, 6.0),
            "mid_low":  (0.0, -4.0),
            "mid_door": (0.0, 10.0),
            "ct_mid":   (0.0, 22.0),
            "ct_spawn": (0.0, 28.0),
            "t_b":      (-22.0, -22.0),
            "b_tun":    (-24.0, -4.0),
            "site_b":   (-22.0, 16.0),
            "b_door":   (-10.0, 16.0),
            "a_ct":     (12.0, 24.0),
            "b_ct":     (-12.0, 24.0),
        }
        self.graph: dict[str, list[str]] = {
            "t_spawn":  ["t_mid", "t_long", "t_b"],
            "t_mid":    ["t_spawn", "mid_low", "t_long", "t_b"],
            "t_long":   ["t_spawn", "t_mid", "long_a"],
            "long_a":   ["t_long", "site_a", "short_a"],
            "short_a":  ["mid_low", "long_a", "site_a", "mid_door"],
            "site_a":   ["long_a", "short_a", "a_ct"],
            "a_ct":     ["site_a", "ct_mid", "ct_spawn"],
            "mid_low":  ["t_mid", "mid_door", "short_a"],
            "mid_door": ["mid_low", "ct_mid", "short_a", "b_door"],
            "ct_mid":   ["mid_door", "ct_spawn", "a_ct", "b_ct"],
            "ct_spawn": ["ct_mid", "a_ct", "b_ct"],
            "t_b":      ["t_spawn", "t_mid", "b_tun"],
            "b_tun":    ["t_b", "site_b"],
            "site_b":   ["b_tun", "b_door", "b_ct"],
            "b_door":   ["site_b", "mid_door", "b_ct"],
            "b_ct":     ["site_b", "b_door", "ct_mid", "ct_spawn"],
        }
        self._build_map()

    def _add_solid(self, x0: float, y0: float, z0: float, x1: float, y1: float, z1: float,
                   col: tuple, radar: bool = True):
        cx, cy, cz = (x0 + x1) * 0.5, (y0 + y1) * 0.5, (z0 + z1) * 0.5
        sx, sy, sz = x1 - x0, y1 - y0, z1 - z0
        append_box(self.verts, cx, cy, cz, sx, sy, sz, *col)
        self.solids.append((x0, y0, z0, x1, y1, z1))
        if radar:
            self.radar_walls.append((x0, z0, x1, z1, col))

    def _add_crate(self, cx: float, cz: float, size: float = 2.0, h: float = 1.9, col=CRATE_WOOD, y0: float = 0.0):
        hs = size * 0.5
        self._add_solid(cx - hs, y0, cz - hs, cx + hs, y0 + h, cz + hs, col, radar=True)

    def _build_map(self):
        v = self.verts

        # ── 1. Non-overlapping tiled ground floor (ZERO Z-fighting!) ───────
        # Split floor cleanly into non-overlapping strips so Site A & Site B sit flush at y=0.0!
        # South strip (z: -34..10)
        append_quad_y(v, -34.0, -34.0, -8.0, 10.0, 0.0, *SAND_FLOOR)
        append_quad_y(v,  -8.0, -34.0,  8.0, 10.0, 0.0, *MID_FLOOR)
        append_quad_y(v,   8.0, -34.0, 34.0, 10.0, 0.0, *SAND_FLOOR)
        # Site strip (z: 10..22): Site B (-28..-16), Mid/Connectors (-16..16), Site A (16..28)
        append_quad_y(v, -34.0, 10.0, -28.0, 22.0, 0.0, *SAND_FLOOR)
        append_quad_y(v, -28.0, 10.0, -16.0, 22.0, 0.0, *SITE_FLOOR)   # Bombsite B red sandstone!
        append_quad_y(v, -16.0, 10.0,  16.0, 22.0, 0.0, *MID_FLOOR)
        append_quad_y(v,  16.0, 10.0,  28.0, 22.0, 0.0, *SITE_FLOOR)   # Bombsite A red sandstone!
        append_quad_y(v,  28.0, 10.0,  34.0, 22.0, 0.0, *SAND_FLOOR)
        # North CT strip (z: 22..34)
        append_quad_y(v, -34.0, 22.0,  34.0, 34.0, 0.0, *SAND_FLOOR)

        # ── 2. Outer Perimeter Fortress Walls (h = 6.5m) ───────────────────
        self._add_solid(-36.0, 0.0, -36.0, 36.0, 6.5, -34.0, WALL_SAND, radar=False)
        self._add_solid(-36.0, 0.0,  34.0, 36.0, 6.5,  36.0, WALL_SAND, radar=False)
        self._add_solid(-36.0, 0.0, -34.0, -34.0, 6.5, 34.0, WALL_SAND, radar=False)
        self._add_solid( 34.0, 0.0, -34.0,  36.0, 6.5, 34.0, WALL_SAND, radar=False)

        # Distant desert skyline towers OUTSIDE perimeter (pure visual atmosphere!)
        for tx, tz, tw, th in ((-46, -10, 12, 16), (48, 8, 14, 20), (-12, 46, 16, 15), (24, 48, 12, 18), (0, -48, 18, 14)):
            append_box(v, tx, th * 0.5, tz, tw, th, tw, 0.78, 0.68, 0.54)

        # ── 3. Main Lane Divider Walls (creating Long A, Mid, B Tunnels!) ──
        # East Mid/Long-A divider walls (leaving Short-A & T-Long openings)
        self._add_solid(9.0, 0.0, -21.0, 15.0, 5.2, -5.0, WALL_SAND)
        self._add_solid(13.0, 0.0, 0.0, 16.0, 5.2, 8.5, WALL_STONE)
        # Decorative sandstone lintel arch over Long A corridor (y=4.2..5.6, walkable underneath!)
        append_box(v, 24.5, 4.9, -12.0, 18.0, 1.4, 2.2, *WALL_TRIM)

        # West Mid/B-Tunnel divider walls (leaving B-Door & T-B openings)
        self._add_solid(-15.0, 0.0, -21.0, -9.0, 5.2, 11.5, WALL_SAND)
        # B-Tunnel ceiling arch over (-34..-15, z: -12..-2)
        append_box(v, -24.5, 4.8, -7.0, 19.0, 1.2, 10.0, *WALL_TRIM)

        # Classic Mid Double Doors (iconic narrow sniper gap in the center at z=10!)
        self._add_solid(-9.0, 0.0, 9.0, -1.6, 4.6, 10.6, DOOR_GREEN)
        self._add_solid( 1.6, 0.0, 9.0,  9.0, 4.6, 10.6, DOOR_GREEN)
        append_box(v, 0.0, 4.4, 9.8, 3.6, 0.9, 1.6, *WALL_TRIM)  # Top lintel over Mid Doors!

        # CT Spawn flank barrier walls (protecting CT spawn sightlines)
        self._add_solid(-9.0, 0.0, 23.0, -5.0, 4.4, 26.5, WALL_STONE)
        self._add_solid( 5.0, 0.0, 23.0,  9.0, 4.4, 26.5, WALL_STONE)

        # T Spawn sniper cover wall
        self._add_solid(-7.0, 0.0, -24.0, -2.5, 3.2, -22.5, WALL_STONE)
        self._add_solid( 2.5, 0.0, -24.0,  7.0, 3.2, -22.5, WALL_STONE)

        # ── 4. Iconic Tactical Cover Crates (Head-glitch, Site A, Site B, Mid) ──
        # Bombsite A double stack + cover boxes
        self._add_crate(21.5, 16.5, size=2.4, h=2.1, col=CRATE_WOOD)
        self._add_crate(21.5, 16.5, size=1.4, h=1.3, col=CRATE_DARK, y0=2.1)
        self._add_crate(27.0, 12.0, size=2.0, h=1.8, col=CRATE_WOOD)
        self._add_crate(17.5, 20.5, size=1.9, h=1.6, col=CRATE_DARK)
        # Site A tall painted beacon pillar so players immediately recognize A!
        self._add_solid(28.5, 0.0, 19.0, 30.2, 4.2, 20.7, (0.82, 0.26, 0.22))

        # Bombsite B cover boxes + sniper crate
        self._add_crate(-22.5, 16.0, size=2.5, h=2.1, col=CRATE_WOOD)
        self._add_crate(-27.5, 19.5, size=2.1, h=1.8, col=CRATE_DARK)
        self._add_crate(-17.5, 12.0, size=1.8, h=1.5, col=CRATE_WOOD)
        self._add_solid(-30.2, 0.0, 19.0, -28.5, 4.2, 20.7, (0.24, 0.44, 0.80))

        # Mid & Long A tactical boxes
        self._add_crate(-4.5, -5.0, size=2.2, h=1.9, col=CRATE_WOOD)  # Mid Xbox!
        self._add_crate(4.5, 1.5, size=1.9, h=1.6, col=CRATE_DARK)
        self._add_crate(24.0, -10.0, size=2.1, h=1.9, col=CRATE_WOOD)
        self._add_crate(28.5, 2.0, size=2.2, h=1.8, col=CRATE_DARK)
        self._add_crate(-24.0, -12.0, size=2.0, h=1.8, col=CRATE_WOOD)
        self._add_crate(0.0, 18.5, size=2.4, h=1.5, col=CRATE_DARK)

    def resolve_player(self, x: float, y: float, z: float, radius: float = 0.48) -> tuple[float, float, bool]:
        """Keep players & bots outside walls/crates and map bounds."""
        hit = False
        if x < self.MIN_X + radius:
            x = self.MIN_X + radius; hit = True
        elif x > self.MAX_X - radius:
            x = self.MAX_X - radius; hit = True
        if z < self.MIN_Z + radius:
            z = self.MIN_Z + radius; hit = True
        elif z > self.MAX_Z - radius:
            z = self.MAX_Z - radius; hit = True

        for x0, y0, z0, x1, y1, z1 in self.solids:
            if y >= y1 - 0.1 or y + 1.7 <= y0:
                continue
            if x + radius < x0 or x - radius > x1 or z + radius < z0 or z - radius > z1:
                continue
            x, z, h = circle_aabb_push(x, z, radius, x0, z0, x1, z1)
            if h:
                hit = True
        return x, z, hit

    def raycast_walls(self, ox: float, oy: float, oz: float,
                      dx: float, dy: float, dz: float, max_d: float) -> float:
        """Fast inline 3D slab raycast with precomputed inverse ray & 2D bounding reject."""
        best = max_d
        ix = (1.0 / dx) if abs(dx) > 1e-6 else 1e12
        iy = (1.0 / dy) if abs(dy) > 1e-6 else 1e12
        iz = (1.0 / dz) if abs(dz) > 1e-6 else 1e12

        ex = ox + dx * best
        ez = oz + dz * best
        rx0 = ox if ox < ex else ex
        rx1 = ex if ox < ex else ox
        rz0 = oz if oz < ez else ez
        rz1 = ez if oz < ez else oz

        for x0, y0, z0, x1, y1, z1 in self.solids:
            if rx1 < x0 or rx0 > x1 or rz1 < z0 or rz0 > z1:
                continue
            tx1 = (x0 - ox) * ix
            tx2 = (x1 - ox) * ix
            tmin = tx1 if tx1 < tx2 else tx2
            tmax = tx2 if tx1 < tx2 else tx1

            tz1 = (z0 - oz) * iz
            tz2 = (z1 - oz) * iz
            tzn = tz1 if tz1 < tz2 else tz2
            tzx = tz2 if tz1 < tz2 else tz1
            if tzn > tmin:
                tmin = tzn
            if tzx < tmax:
                tmax = tzx
            if tmax < 0.0 or tmin > tmax or tmin > best:
                continue

            ty1 = (y0 - oy) * iy
            ty2 = (y1 - oy) * iy
            tyn = ty1 if ty1 < ty2 else ty2
            tyx = ty2 if ty1 < ty2 else ty1
            if tyn > tmin:
                tmin = tyn
            if tyx < tmax:
                tmax = tyx
            if tmax >= 0.0 and tmin <= tmax and tmin < best:
                best = 0.0 if tmin < 0.0 else tmin

        if dy < -1e-5 and oy > 0.0:
            tf = -oy / dy
            if 0.0 < tf < best:
                best = tf
        return best

    def has_los(self, x1: float, y1: float, z1: float, x2: float, y2: float, z2: float) -> bool:
        """Early-out 3D line-of-sight check (returns False on FIRST blocking wall!)."""
        dx, dy, dz = x2 - x1, y2 - y1, z2 - z1
        dist = math.sqrt(dx * dx + dy * dy + dz * dz)
        if dist < 0.05:
            return True
        inv_d = 1.0 / dist
        dx *= inv_d; dy *= inv_d; dz *= inv_d
        ix = (1.0 / dx) if abs(dx) > 1e-6 else 1e12
        iy = (1.0 / dy) if abs(dy) > 1e-6 else 1e12
        iz = (1.0 / dz) if abs(dz) > 1e-6 else 1e12
        rx0 = x1 if x1 < x2 else x2
        rx1 = x2 if x1 < x2 else x1
        rz0 = z1 if z1 < z2 else z2
        rz1 = z2 if z1 < z2 else z1
        limit = dist - 0.25

        for bx0, by0, bz0, bx1, by1, bz1 in self.solids:
            if rx1 < bx0 or rx0 > bx1 or rz1 < bz0 or rz0 > bz1:
                continue
            tx1 = (bx0 - x1) * ix
            tx2 = (bx1 - x1) * ix
            tmin = tx1 if tx1 < tx2 else tx2
            tmax = tx2 if tx1 < tx2 else tx1
            tz1 = (bz0 - z1) * iz
            tz2 = (bz1 - z1) * iz
            tzn = tz1 if tz1 < tz2 else tz2
            tzx = tz2 if tz1 < tz2 else tz1
            if tzn > tmin:
                tmin = tzn
            if tzx < tmax:
                tmax = tzx
            if tmax < 0.0 or tmin > tmax or tmin >= limit:
                continue
            ty1 = (by0 - y1) * iy
            ty2 = (by1 - y1) * iy
            tyn = ty1 if ty1 < ty2 else ty2
            tyx = ty2 if ty1 < ty2 else ty1
            if tyn > tmin:
                tmin = tyn
            if tyx < tmax:
                tmax = tyx
            if tmax >= 0.0 and tmin <= tmax and tmin < limit:
                return False
        return True

    def nearest_waypoint(self, x: float, z: float) -> str:
        return min(
            self.waypoints.keys(),
            key=lambda k: (self.waypoints[k][0] - x) ** 2 + (self.waypoints[k][1] - z) ** 2,
        )

    def find_path(self, start_wp: str, goal_wp: str) -> list[str]:
        if start_wp == goal_wp:
            return [goal_wp]
        q = deque([(start_wp, [start_wp])])
        seen = {start_wp}
        while q:
            cur, path = q.popleft()
            for nb in self.graph.get(cur, ()):
                if nb == goal_wp:
                    return path + [nb]
                if nb not in seen:
                    seen.add(nb)
                    q.append((nb, path + [nb]))
        return [goal_wp]

    def site_at(self, x: float, z: float) -> str | None:
        if math.hypot(x - self.site_a[0], z - self.site_a[1]) <= self.site_a[2]:
            return "A"
        if math.hypot(x - self.site_b[0], z - self.site_b[1]) <= self.site_b[2]:
            return "B"
        return None
