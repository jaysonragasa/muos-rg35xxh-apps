#!/usr/bin/env python3
"""
Minecraft 3D Voxel Screensavers (SOLID & High-Performance):
  1. MinecraftOpenWorldSaver ("minecraft"): Autonomous First-Person AI Bot that
     explores an infinite procedural voxel world, chops oak trees, cuts tall grass
     & flowers, digs dirt/stone/diamond, hunts pigs/sheep/creepers with an animated
     tool in hand, bursts 3D particle cubes, and collects drops & XP in the hotbar.
  2. MinecraftSkyblockSaver ("mc_island"): Classic 3D orbiting Skyblock Floating
     Voxel Island with cascading waterfall, oak trees, diamond/gold ore, & mobs.

Performance Architecture:
  - Shared `VoxelSkyRenderer` (Single Responsibility) for day/sunset/night sky.
  - Per-column exposed-block & 6-bit face-visibility cache (`col_exposed`) updated
    incrementally only on column generation or block breaking -> avoids scanning
    thousands of buried blocks and culls 75%+ of hidden interior cube faces!
  - Inlined camera transform & `MetroGFX.fill_quad()` fast path.
"""

import math
import random

from metro_gfx import SCREEN_W, SCREEN_H, clamp01
from screensavers.base import BaseScreenSaver, ScreenSaverRegistry, VoxelSkyRenderer


MC_BLOCK_PALETTE = {
    # block_id: (top_rgb, side_rgb, bottom_rgb)
    "grass":   ((104, 184, 62),  (138, 98, 68),   (112, 80, 56)),
    "dirt":    ((138, 98, 68),   (126, 88, 60),   (104, 72, 48)),
    "stone":   ((134, 136, 140), (118, 120, 124), (96, 98, 102)),
    "diamond": ((92, 224, 232),  (112, 178, 188), (90, 110, 120)),
    "sand":    ((224, 212, 152), (206, 192, 134), (180, 168, 114)),
    "water":   ((46, 142, 234),  (36, 118, 206),  (28, 96, 176)),
    "wood":    ((118, 84, 48),   (102, 70, 38),   (86, 58, 30)),
    "leaves":  ((54, 144, 46),   (42, 122, 36),   (32, 98, 28)),
    "flower":  ((238, 66, 62),   (216, 52, 52),   (64, 148, 52)),
    "gold":    ((246, 208, 56),  (222, 176, 36),  (184, 142, 24)),
    "creeper": ((82, 186, 68),   (68, 162, 56),   (52, 134, 44)),
    "sheep":   ((245, 245, 248), (226, 226, 232), (200, 200, 210)),
}

# Face bitmask constants for neighbor-occluded face culling
F_TOP = 1   # +Y (0, 1, 0)
F_BOT = 2   # -Y (0, -1, 0)
F_PZ  = 4   # +Z (0, 0, 1)
F_NZ  = 8   # -Z (0, 0, -1)
F_NX  = 16  # -X (-1, 0, 0)
F_PX  = 32  # +X (1, 0, 0)
F_ALL = 63

# (bit, i0, i1, i2, i3, palette_idx, shade_mul, can_grass_trim)
_CUBE_FACES = (
    (F_TOP, 0, 1, 2, 3, 0, 1.05, False),
    (F_BOT, 7, 6, 5, 4, 2, 0.58, False),
    (F_PZ,  3, 2, 6, 7, 1, 0.86, True),
    (F_NZ,  1, 0, 4, 5, 1, 0.72, True),
    (F_NX,  0, 3, 7, 4, 1, 0.80, True),
    (F_PX,  2, 1, 5, 6, 1, 0.68, True),
)

_NON_OCCLUDING = frozenset(("tall_grass", "flower", "water"))


def _compute_face_mask(blk: dict, x: int, y: int, z: int, kind: str, hide_bedrock_bottom: bool = False) -> int:
    """Compute 6-bit mask of faces NOT occluded by opaque neighbor voxels."""
    if kind in ("tall_grass", "flower"):
        return F_ALL
    is_water = (kind == "water")
    mask = 0
    nb = blk.get((x, y + 1, z))
    if nb is None or (nb in _NON_OCCLUDING and not (is_water and nb == "water")):
        mask |= F_TOP
    if not (hide_bedrock_bottom and y <= -1):
        nb = blk.get((x, y - 1, z))
        if nb is None or (nb in _NON_OCCLUDING and not (is_water and nb == "water")):
            mask |= F_BOT
    nb = blk.get((x, y, z + 1))
    if nb is None or (nb in _NON_OCCLUDING and not (is_water and nb == "water")):
        mask |= F_PZ
    nb = blk.get((x, y, z - 1))
    if nb is None or (nb in _NON_OCCLUDING and not (is_water and nb == "water")):
        mask |= F_NZ
    nb = blk.get((x - 1, y, z))
    if nb is None or (nb in _NON_OCCLUDING and not (is_water and nb == "water")):
        mask |= F_NX
    nb = blk.get((x + 1, y, z))
    if nb is None or (nb in _NON_OCCLUDING and not (is_water and nb == "water")):
        mask |= F_PX
    return mask


def _draw_voxel_box_fp(
    g, eye_x: float, eye_y: float, eye_z: float,
    cy_a: float, sy_a: float, cp_a: float, sp_a: float,
    focal: float, ox: float, oy: float,
    bx: float, by: float, bz: float,
    sx: float, sy: float, sz: float,
    colors: tuple, amb: float,
    face_mask: int = F_ALL, alpha: int = 255,
    grass_trim: bool = False, crack: float = 0.0,
):
    """Ultra-fast first-person 3D voxel box rasterizer:
    Exact O(1) axis-aligned camera-side backface bitmask BEFORE any vertex transforms!"""
    if face_mask == 0:
        return
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    # Exact analytical backface culling for axis-aligned voxel faces (zero cross products!)
    vmask = face_mask & (
        (F_TOP if eye_y > by + hy else 0) |
        (F_BOT if eye_y < by - hy else 0) |
        (F_PZ  if eye_z > bz + hz else 0) |
        (F_NZ  if eye_z < bz - hz else 0) |
        (F_PX  if eye_x > bx + hx else 0) |
        (F_NX  if eye_x < bx - hx else 0)
    )
    if vmask == 0:
        return

    dx0 = (bx - hx) - eye_x
    dx1 = (bx + hx) - eye_x
    dy0 = (by - hy) - eye_y
    dy1 = (by + hy) - eye_y
    dz0 = (bz - hz) - eye_z
    dz1 = (bz + hz) - eye_z

    # Precompute 4 XZ-rotated columns (halves trig multiplies)
    rx_00 = dx0 * cy_a - dz0 * sy_a; rz_00 = dx0 * sy_a + dz0 * cy_a
    rx_10 = dx1 * cy_a - dz0 * sy_a; rz_10 = dx1 * sy_a + dz0 * cy_a
    rx_11 = dx1 * cy_a - dz1 * sy_a; rz_11 = dx1 * sy_a + dz1 * cy_a
    rx_01 = dx0 * cy_a - dz1 * sy_a; rz_01 = dx0 * sy_a + dz1 * cy_a

    dy1_cp = -dy1 * cp_a; dy1_sp = -dy1 * sp_a
    dy0_cp = -dy0 * cp_a; dy0_sp = -dy0 * sp_a

    fz0 = dy1_sp + rz_00 * cp_a
    fz1 = dy1_sp + rz_10 * cp_a
    fz2 = dy1_sp + rz_11 * cp_a
    fz3 = dy1_sp + rz_01 * cp_a
    fz4 = dy0_sp + rz_00 * cp_a
    fz5 = dy0_sp + rz_10 * cp_a
    fz6 = dy0_sp + rz_11 * cp_a
    fz7 = dy0_sp + rz_01 * cp_a

    if (fz0 <= 0.35 or fz1 <= 0.35 or fz2 <= 0.35 or fz3 <= 0.35 or
        fz4 <= 0.35 or fz5 <= 0.35 or fz6 <= 0.35 or fz7 <= 0.35):
        return

    # Project all 8 corners once (avoids re-projecting shared vertices across 2-3 visible faces!)
    i0 = focal / fz0; s0x = ox + rx_00 * i0; s0y = oy + (dy1_cp - rz_00 * sp_a) * i0
    i1 = focal / fz1; s1x = ox + rx_10 * i1; s1y = oy + (dy1_cp - rz_10 * sp_a) * i1
    i2 = focal / fz2; s2x = ox + rx_11 * i2; s2y = oy + (dy1_cp - rz_11 * sp_a) * i2
    i3 = focal / fz3; s3x = ox + rx_01 * i3; s3y = oy + (dy1_cp - rz_01 * sp_a) * i3
    i4 = focal / fz4; s4x = ox + rx_00 * i4; s4y = oy + (dy0_cp - rz_00 * sp_a) * i4
    i5 = focal / fz5; s5x = ox + rx_10 * i5; s5y = oy + (dy0_cp - rz_10 * sp_a) * i5
    i6 = focal / fz6; s6x = ox + rx_11 * i6; s6y = oy + (dy0_cp - rz_11 * sp_a) * i6
    i7 = focal / fz7; s7x = ox + rx_01 * i7; s7y = oy + (dy0_cp - rz_01 * sp_a) * i7
    sx_arr = (s0x, s1x, s2x, s3x, s4x, s5x, s6x, s7x)
    sy_arr = (s0y, s1y, s2y, s3y, s4y, s5y, s6y, s7y)

    fill_quad = g.fill_quad
    for bit, k0, k1, k2, k3, cidx, smul, can_gs in _CUBE_FACES:
        if not (vmask & bit):
            continue
        x0 = sx_arr[k0]; y0 = sy_arr[k0]
        x1 = sx_arr[k1]; y1 = sy_arr[k1]
        x2 = sx_arr[k2]; y2 = sy_arr[k2]
        x3 = sx_arr[k3]; y3 = sy_arr[k3]

        rgb = colors[cidx]
        mul = smul * amb
        r = int(rgb[0] * mul); gr = int(rgb[1] * mul); b = int(rgb[2] * mul)
        col = (255 if r > 255 else r, 255 if gr > 255 else gr, 255 if b > 255 else b)
        fill_quad(x0, y0, x1, y1, x2, y2, x3, y3, col, alpha)

        if grass_trim and can_gs:
            gr0 = int(92 * mul); gr1 = int(172 * mul); gr2 = int(54 * mul)
            gcol = (255 if gr0 > 255 else gr0, 255 if gr1 > 255 else gr1, 255 if gr2 > 255 else gr2)
            m3x = x0 + (x3 - x0) * 0.28; m3y = y0 + (y3 - y0) * 0.28
            m2x = x1 + (x2 - x1) * 0.28; m2y = y1 + (y2 - y1) * 0.28
            fill_quad(x0, y0, x1, y1, m2x, m2y, m3x, m3y, gcol, alpha)

        if crack > 0.05:
            g.draw_line(x0, y0, x1, y1, (20, 20, 20), 210)
            g.draw_line(x1, y1, x2, y2, (20, 20, 20), 210)
            g.draw_line(x2, y2, x3, y3, (20, 20, 20), 210)
            g.draw_line(x3, y3, x0, y0, (20, 20, 20), 210)
            mx = (x0 + x2) * 0.5; my = (y0 + y2) * 0.5
            inv_c = 1.0 - crack
            g.draw_line(mx, my, x0 + (mx - x0) * inv_c, y0 + (my - y0) * inv_c, (18, 18, 18), 235, thick=2)
            g.draw_line(mx, my, x2 + (mx - x2) * inv_c, y2 + (my - y2) * inv_c, (18, 18, 18), 235, thick=2)
            if crack > 0.45:
                g.draw_line(mx, my, x1 + (mx - x1) * inv_c, y1 + (my - y1) * inv_c, (18, 18, 18), 235, thick=2)


# ===========================================================================
# 1. MINECRAFT FIRST-PERSON OPEN-WORLD AI EXPLORER
# ===========================================================================
@ScreenSaverRegistry.register
class MinecraftOpenWorldSaver(BaseScreenSaver):
    """Autonomous First-Person Open-World Minecraft Bot:
    Walks across an infinite procedural voxel world, chops oak trees, cuts tall
    grass/flowers, digs terrain/ore, hunts pigs/sheep/creepers with an animated
    first-person Sword/Pickaxe/Axe, bursts 3D particle cubes, and collects XP!"""

    saver_id = "minecraft"
    display_name = "Minecraft Open World"

    def __init__(self, gfx=None, cfg=None):
        super().__init__(gfx, cfg)
        self.t = 0.0
        self.seed = random.randint(1, 9999)
        self.sky = VoxelSkyRenderer(n_clouds=6, n_stars=44)
        self.blocks = {}            # (x, y, z) -> kind
        self.col_exposed = {}       # (cx, cz) -> [(bx, by, bz, kind, face_mask), ...]
        self.generated_cols = set()
        self.mobs = []
        self.particles = []
        self.drops = []

        # First-person Player Bot state
        self.px, self.pz = 0.5, 0.5
        self.py = 3.0
        self.yaw = 0.0
        self.pitch = 0.0
        self.walk_bob = 0.0
        self.swing_t = 0.0
        self.hotbar_slot = 0        # 0=Sword, 1=Pickaxe, 2=Axe

        # AI Goal State Machine
        self.goal = "roam"          # "roam" | "chop" | "dig" | "grass" | "hunt"
        self.goal_target = None
        self.goal_timer = 0.0
        self.break_prog = 0.0
        self.action_label = "Exploring Open World"
        self.inv = {"wood": 0, "dirt": 0, "stone": 0, "pork": 0, "wool": 0, "xp": 0, "lvl": 1}

        self._ensure_world_around(0, 0, radius=10)
        self.py = float(self._ground_y(0, 0)) + 1.0
        self._spawn_mobs_around(0, 0, count=7)
        self._pick_next_goal()

    def _col_hash(self, cx: int, cz: int) -> int:
        n = (cx * 374761393 + cz * 668265263 + self.seed * 1442695041) & 0xFFFFFFFF
        n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
        return n ^ (n >> 16)

    def _terrain_height(self, cx: int, cz: int) -> int:
        v = (math.sin((cx + self.seed * 0.1) * 0.22) + math.cos((cz - self.seed * 0.1) * 0.22)
             + 0.5 * math.sin((cx + cz) * 0.13))
        if v < -0.95:
            return 0
        if v > 1.25:
            return 3
        if v > 0.35:
            return 2
        return 1

    def _rebuild_col_exposure(self, cx: int, cz: int):
        """Recompute cached exposed blocks & face bitmasks for a single (cx, cz) column."""
        blk = self.blocks
        items = []
        for by in range(-1, 8):
            bk = blk.get((cx, by, cz))
            if bk is not None:
                fm = _compute_face_mask(blk, cx, by, cz, bk, hide_bedrock_bottom=True)
                if fm:
                    items.append((cx, by, cz, bk, fm))
        if items:
            self.col_exposed[(cx, cz)] = items
        else:
            self.col_exposed.pop((cx, cz), None)

    def _refresh_area_exposure(self, cols: set):
        dirty = set()
        for cx, cz in cols:
            dirty.add((cx, cz))
            dirty.add((cx + 1, cz))
            dirty.add((cx - 1, cz))
            dirty.add((cx, cz + 1))
            dirty.add((cx, cz - 1))
        for cx, cz in dirty:
            if (cx, cz) in self.generated_cols:
                self._rebuild_col_exposure(cx, cz)

    def _ensure_world_around(self, pcx: int, pcz: int, radius: int = 10):
        blk = self.blocks
        gcols = self.generated_cols
        new_cols = set()
        for cx in range(pcx - radius, pcx + radius + 1):
            for cz in range(pcz - radius, pcz + radius + 1):
                if (cx, cz) in gcols:
                    continue
                gcols.add((cx, cz))
                new_cols.add((cx, cz))
                h = self._terrain_height(cx, cz)
                hv = self._col_hash(cx, cz)
                if h == 0:
                    blk[(cx, -1, cz)] = "sand"
                    blk[(cx, 0, cz)]  = "water"
                else:
                    blk[(cx, h, cz)] = "grass"
                    for yy in range(h - 1, -1, -1):
                        blk[(cx, yy, cz)] = "dirt" if yy >= h - 1 else ("diamond" if (hv % 37 == 0) else "stone")
                    blk[(cx, -1, cz)] = "stone"
                    if (hv % 29 == 0) and abs(cx) + abs(cz) > 2:
                        th = 3 + (hv % 2)
                        for ty in range(h + 1, h + 1 + th):
                            blk[(cx, ty, cz)] = "wood"
                        top_y = h + th
                        for lx in range(cx - 1, cx + 2):
                            for lz in range(cz - 1, cz + 2):
                                blk.setdefault((lx, top_y, lz), "leaves")
                                new_cols.add((lx, lz))
                                if lx == cx or lz == cz:
                                    blk.setdefault((lx, top_y + 1, lz), "leaves")
                    elif hv % 7 == 0:
                        blk[(cx, h + 1, cz)] = "flower" if (hv % 21 == 0) else "tall_grass"

        if new_cols:
            self._refresh_area_exposure(new_cols)

        # Prune far-away columns (>15 blocks away) so memory stays tiny indefinitely
        if len(gcols) > 700:
            drop_cols = [c for c in gcols if abs(c[0] - pcx) > 15 or abs(c[1] - pcz) > 15]
            for c in drop_cols:
                gcols.discard(c)
                self.col_exposed.pop(c, None)
            drop_b = [k for k in blk if abs(k[0] - pcx) > 15 or abs(k[2] - pcz) > 15]
            for k in drop_b:
                del blk[k]

    def _ground_y(self, cx: int, cz: int) -> int:
        blk = self.blocks
        for yy in range(6, -2, -1):
            k = blk.get((cx, yy, cz))
            if k and k not in ("tall_grass", "flower", "leaves", "wood"):
                return yy
        return 0

    def _spawn_mobs_around(self, pcx: int, pcz: int, count: int = 6):
        kinds = ("pig", "pig", "sheep", "creeper")
        tries = 0
        while len(self.mobs) < count and tries < 30:
            tries += 1
            ang = random.uniform(0, math.tau)
            dist = random.uniform(3.2, 8.2)
            mx = pcx + math.cos(ang) * dist
            mz = pcz + math.sin(ang) * dist
            gx, gz = int(math.floor(mx)), int(math.floor(mz))
            if self.blocks.get((gx, 0, gz)) == "water":
                continue
            gy = self._ground_y(gx, gz)
            self.mobs.append({
                "kind": random.choice(kinds),
                "x": mx, "y": float(gy) + 1.0, "z": mz,
                "yaw": random.uniform(0, math.tau),
                "hp": 3, "hurt_t": 0.0, "walk_t": random.uniform(0, 6.0),
            })

    def _emit_particles(self, x: float, y: float, z: float, rgb: tuple, count: int = 10):
        for _ in range(count):
            self.particles.append({
                "x": x + random.uniform(-0.3, 0.3),
                "y": y + random.uniform(-0.2, 0.3),
                "z": z + random.uniform(-0.3, 0.3),
                "vx": random.uniform(-2.6, 2.6),
                "vy": random.uniform(1.8, 4.6),
                "vz": random.uniform(-2.6, 2.6),
                "col": rgb,
                "life": random.uniform(0.35, 0.75),
                "sz": random.uniform(0.11, 0.19),
            })

    def _spawn_drop(self, x: float, y: float, z: float, kind: str, col: tuple):
        self.drops.append({"x": x, "y": y + 0.35, "z": z, "kind": kind, "col": col, "age": 0.0})

    def _pick_next_goal(self):
        pcx, pcz = int(math.floor(self.px)), int(math.floor(self.pz))
        self._ensure_world_around(pcx, pcz, radius=10)
        self._spawn_mobs_around(pcx, pcz, count=7)
        self.break_prog = 0.0
        self.goal_timer = 0.0

        choices = []
        near_mobs = sorted(
            [m for m in self.mobs if m["hp"] > 0 and ((m["x"] - self.px) ** 2 + (m["z"] - self.pz) ** 2) < 90.0],
            key=lambda m: (m["x"] - self.px) ** 2 + (m["z"] - self.pz) ** 2,
        )
        if near_mobs:
            choices.append(("hunt", near_mobs[0]))
            choices.append(("hunt", near_mobs[0]))

        # Scan only cached exposed columns within 8 blocks (much faster than full self.blocks scan!)
        wood_blks, grass_blks, dig_blks = [], [], []
        col_exp = self.col_exposed
        blk = self.blocks
        px, py, pz = self.px, self.py, self.pz
        for cx in range(pcx - 8, pcx + 9):
            for cz in range(pcz - 8, pcz + 9):
                col = col_exp.get((cx, cz))
                if not col:
                    continue
                d2 = (cx + 0.5 - px) ** 2 + (cz + 0.5 - pz) ** 2
                if d2 > 64.0 or d2 < 1.2:
                    continue
                for bx, by, bz, bk, _ in col:
                    if bk == "wood" and by <= py + 2.5:
                        wood_blks.append((d2, (bx, by, bz)))
                    elif bk in ("tall_grass", "flower"):
                        grass_blks.append((d2, (bx, by, bz)))
                    elif bk in ("grass", "dirt", "stone", "diamond") and by >= 0 and (bx, by + 1, bz) not in blk:
                        dig_blks.append((d2, (bx, by, bz)))

        if wood_blks:
            wood_blks.sort(key=lambda t: t[0])
            choices.append(("chop", wood_blks[0][1]))
            choices.append(("chop", wood_blks[0][1]))
        if grass_blks:
            grass_blks.sort(key=lambda t: t[0])
            choices.append(("grass", grass_blks[0][1]))
        if dig_blks:
            dig_blks.sort(key=lambda t: t[0])
            choices.append(("dig", random.choice(dig_blks[:8])[1]))

        if choices and random.random() < 0.86:
            g_kind, g_tgt = random.choice(choices)
            self.goal = g_kind
            self.goal_target = g_tgt
            if g_kind == "hunt":
                self.hotbar_slot = 0
                self.action_label = f"Hunting {g_tgt['kind'].title()}..."
            elif g_kind == "chop":
                self.hotbar_slot = 2
                self.action_label = "Chopping Oak Tree..."
            elif g_kind == "dig":
                self.hotbar_slot = 1
                self.action_label = "Digging Terrain..."
            else:
                self.hotbar_slot = 0
                self.action_label = "Cutting Tall Grass..."
        else:
            ang = self.yaw + random.uniform(-1.1, 1.1)
            dist = random.uniform(4.5, 8.5)
            self.goal = "roam"
            self.goal_target = (self.px + math.cos(ang) * dist, self.pz + math.sin(ang) * dist)
            self.action_label = "Exploring Open World..."

    def _turn_toward(self, tx: float, ty: float, tz: float, dt: float):
        dx = tx - self.px
        dz = tz - self.pz
        dy = ty - (self.py + 1.35)
        dist_xz = max(0.05, math.sqrt(dx * dx + dz * dz))
        desired_yaw = math.atan2(dx, dz)
        desired_pitch = max(-0.72, min(0.72, -math.atan2(dy, dist_xz)))
        diff = (desired_yaw - self.yaw + math.pi) % math.tau - math.pi
        self.yaw += diff * min(1.0, dt * 5.8)
        self.pitch += (desired_pitch - self.pitch) * min(1.0, dt * 5.5)

    def _move_forward(self, spd: float, dt: float) -> bool:
        nx = self.px + math.sin(self.yaw) * spd * dt
        nz = self.pz + math.cos(self.yaw) * spd * dt
        gx, gz = int(math.floor(nx)), int(math.floor(nz))
        gy = self._ground_y(gx, gz)
        if self.blocks.get((gx, gy + 1, gz)) == "wood":
            return False
        if gy + 1.0 - self.py > 1.35:
            return False
        self.px, self.pz = nx, nz
        self.walk_bob += dt * 9.5
        if gy + 1.0 > self.py + 0.08:
            self.py += min(gy + 1.0 - self.py, dt * 5.5)
        elif gy + 1.0 < self.py - 0.08:
            self.py -= min(self.py - (gy + 1.0), dt * 6.5)
        else:
            self.py = float(gy) + 1.0
        return True

    def update(self, dt: float, speed: float):
        s_dt = dt * speed
        self.t += s_dt
        self.goal_timer += s_dt
        if self.swing_t > 0.0:
            self.swing_t = max(0.0, self.swing_t - s_dt * 3.8)
        self.sky.update(s_dt)
        self._ensure_world_around(int(math.floor(self.px)), int(math.floor(self.pz)), radius=10)

        # Wandering mobs
        for m in self.mobs:
            if m["hurt_t"] > 0.0:
                m["hurt_t"] = max(0.0, m["hurt_t"] - s_dt * 3.2)
            m["walk_t"] += s_dt
            if random.random() < s_dt * 0.45:
                m["yaw"] += random.uniform(-1.2, 1.2)
            mspd = 1.65 if m["hurt_t"] > 0.0 else 0.72
            nmx = m["x"] + math.sin(m["yaw"]) * mspd * s_dt
            nmz = m["z"] + math.cos(m["yaw"]) * mspd * s_dt
            mgx, mgz = int(math.floor(nmx)), int(math.floor(nmz))
            if self.blocks.get((mgx, 0, mgz)) != "water":
                m["x"], m["z"] = nmx, nmz
                m["y"] = float(self._ground_y(mgx, mgz)) + 1.0
        self.mobs = [m for m in self.mobs if m["hp"] > 0 and (m["x"] - self.px) ** 2 + (m["z"] - self.pz) ** 2 < 225.0]

        # Flying 3D particles
        alive_p = []
        for p in self.particles:
            p["life"] -= s_dt
            if p["life"] > 0.0:
                p["vy"] -= 12.5 * s_dt
                p["x"] += p["vx"] * s_dt
                p["y"] += p["vy"] * s_dt
                p["z"] += p["vz"] * s_dt
                alive_p.append(p)
        self.particles = alive_p

        # Bobbing dropped items magnetized into hotbar
        alive_d = []
        for d in self.drops:
            d["age"] += s_dt
            dx, dz = self.px - d["x"], self.pz - d["z"]
            dist = math.sqrt(dx * dx + dz * dz) + 1e-4
            if dist < 2.6:
                pull = min(1.0, s_dt * 6.5)
                d["x"] += dx * pull
                d["z"] += dz * pull
            if dist < 0.75 or d["age"] > 8.0:
                k = d["kind"]
                if k in self.inv:
                    self.inv[k] += 1
                self.inv["xp"] += 15
                if self.inv["xp"] >= 100:
                    self.inv["xp"] -= 100
                    self.inv["lvl"] += 1
            else:
                alive_d.append(d)
        self.drops = alive_d

        # Autonomous Minecraft Bot Brain
        if self.goal_timer > 7.5:
            self._pick_next_goal()
            return

        if self.goal == "roam" and self.goal_target:
            tx, tz = self.goal_target
            self._turn_toward(tx, self.py + 1.1, tz, s_dt)
            moved = self._move_forward(2.85, s_dt)
            if not moved or (tx - self.px) ** 2 + (tz - self.pz) ** 2 < 1.2:
                self._pick_next_goal()

        elif self.goal == "hunt" and isinstance(self.goal_target, dict):
            m = self.goal_target
            if m["hp"] <= 0 or m not in self.mobs:
                self._pick_next_goal()
                return
            self._turn_toward(m["x"], m["y"] + 0.55, m["z"], s_dt)
            dist = math.sqrt((m["x"] - self.px) ** 2 + (m["z"] - self.pz) ** 2)
            if dist > 2.0:
                self._move_forward(3.25, s_dt)
            elif self.swing_t <= 0.02:
                self.swing_t = 1.0
                m["hp"] -= 1
                m["hurt_t"] = 1.0
                kbx = (m["x"] - self.px) / max(0.2, dist)
                kbz = (m["z"] - self.pz) / max(0.2, dist)
                m["x"] += kbx * 0.55
                m["z"] += kbz * 0.55
                self._emit_particles(m["x"], m["y"] + 0.6, m["z"], (235, 65, 65), 8)
                if m["hp"] <= 0:
                    self._emit_particles(m["x"], m["y"] + 0.6, m["z"], (242, 244, 248), 16)
                    if m["kind"] == "pig":
                        self._spawn_drop(m["x"], m["y"], m["z"], "pork", (238, 134, 138))
                    elif m["kind"] == "sheep":
                        self._spawn_drop(m["x"], m["y"], m["z"], "wool", (245, 245, 248))
                    else:
                        self._spawn_drop(m["x"], m["y"], m["z"], "stone", (130, 235, 110))
                    self._pick_next_goal()

        elif self.goal in ("chop", "dig", "grass") and isinstance(self.goal_target, tuple):
            bx, by, bz = self.goal_target
            bk = self.blocks.get((bx, by, bz))
            if not bk:
                self._pick_next_goal()
                return
            self._turn_toward(bx + 0.5, by + 0.5, bz + 0.5, s_dt)
            dist = math.sqrt((bx + 0.5 - self.px) ** 2 + (bz + 0.5 - self.pz) ** 2)
            if dist > 2.25:
                if not self._move_forward(2.7, s_dt):
                    self._pick_next_goal()
            else:
                if self.swing_t <= 0.02:
                    self.swing_t = 1.0
                    p_col = MC_BLOCK_PALETTE.get(bk, ((110, 175, 60),) * 3)[0]
                    self._emit_particles(bx + 0.5, by + 0.5, bz + 0.5, p_col, 5)
                mine_spd = 2.6 if self.goal == "grass" else (1.15 if self.goal == "chop" else 1.35)
                self.break_prog += s_dt * mine_spd
                if self.break_prog >= 1.0:
                    del self.blocks[(bx, by, bz)]
                    self._refresh_area_exposure({(bx, bz)})
                    p_col = MC_BLOCK_PALETTE.get(bk, ((110, 175, 60),) * 3)[0]
                    self._emit_particles(bx + 0.5, by + 0.5, bz + 0.5, p_col, 14)
                    if bk == "wood":
                        self._spawn_drop(bx + 0.5, by + 0.3, bz + 0.5, "wood", (132, 94, 52))
                        if self.blocks.get((bx, by + 1, bz)) == "wood":
                            self.goal_target = (bx, by + 1, bz)
                            self.break_prog = 0.0
                            return
                    elif bk in ("grass", "dirt"):
                        self._spawn_drop(bx + 0.5, by + 0.3, bz + 0.5, "dirt", (138, 98, 68))
                        if self.goal == "dig" and by > 0 and self.blocks.get((bx, by - 1, bz)) in ("dirt", "stone", "diamond"):
                            self.goal_target = (bx, by - 1, bz)
                            self.break_prog = 0.0
                            return
                    elif bk in ("stone", "diamond"):
                        self._spawn_drop(bx + 0.5, by + 0.3, bz + 0.5, "stone", (134, 136, 140))
                    self._pick_next_goal()

    def _draw_first_person_hand(self, g):
        sw = math.sin(self.swing_t * math.pi)
        bob_x = int(math.sin(self.walk_bob) * 6)
        bob_y = int(abs(math.cos(self.walk_bob)) * 6)
        hx = SCREEN_W - 108 + bob_x - int(sw * 64)
        hy = SCREEN_H - 134 + bob_y + int(sw * 42)

        # Steve's right forearm + cyan sleeve
        g.fill_tri(hx + 22, hy + 46, hx + 66, hy + 28, hx + 112, hy + 138, (196, 148, 114), 255)
        g.fill_tri(hx + 22, hy + 46, hx + 112, hy + 138, hx + 64, hy + 150, (176, 130, 98), 255)
        g.fill_tri(hx + 58, hy + 108, hx + 102, hy + 92, hx + 120, hy + 148, (32, 168, 186), 255)

        if self.hotbar_slot == 0:  # Diamond Sword
            g.draw_line(hx + 34, hy + 42, hx - 44, hy - 44, (74, 224, 232), 255, thick=12)
            g.draw_line(hx + 32, hy + 40, hx - 42, hy - 42, (148, 248, 255), 255, thick=5)
            g.draw_line(hx + 8, hy + 48, hx + 46, hy + 10, (28, 134, 146), 255, thick=9)
            g.draw_line(hx + 28, hy + 36, hx + 48, hy + 58, (108, 72, 38), 255, thick=8)
        elif self.hotbar_slot == 1:  # Diamond Pickaxe
            g.draw_line(hx + 38, hy + 52, hx - 22, hy - 22, (118, 82, 44), 255, thick=8)
            g.draw_line(hx - 48, hy - 8, hx - 18, hy - 28, (74, 224, 232), 255, thick=10)
            g.draw_line(hx - 18, hy - 28, hx + 16, hy - 44, (98, 238, 246), 255, thick=10)
        else:  # Iron Axe
            g.draw_line(hx + 38, hy + 52, hx - 22, hy - 24, (118, 82, 44), 255, thick=8)
            g.fill_tri(hx - 24, hy - 28, hx - 54, hy - 4, hx - 12, hy + 4, (216, 222, 230), 255)
            g.fill_tri(hx - 24, hy - 28, hx - 54, hy - 4, hx - 40, hy - 34, (242, 246, 252), 255)

    def _draw_minecraft_hud(self, g):
        cx, cy = SCREEN_W // 2, SCREEN_H // 2
        g.fill_rect(cx - 8, cy - 1, 17, 3, (255, 255, 255), 220)
        g.fill_rect(cx - 1, cy - 8, 3, 17, (255, 255, 255), 220)

        g.fill_rect(12, 12, 212, 26, (0, 0, 0), 135)
        g.fill_rect(12, 12, 4, 26, (92, 214, 78))
        g.draw_text(self.action_label, 22, 18, g.f_sbold, (235, 250, 235), max_w=196)

        slot_s = 34
        hb_w = slot_s * 9 + 4
        hx = (SCREEN_W - hb_w) // 2
        hy = SCREEN_H - 42

        for i in range(10):
            g.fill_rect(hx + i * 11, hy - 24, 9, 9, (24, 18, 18), 220)
            g.fill_rect(hx + i * 11 + 1, hy - 23, 7, 7, (226, 36, 42), 255)
            g.fill_rect(hx + hb_w - 10 - i * 11, hy - 24, 9, 9, (24, 18, 18), 220)
            g.fill_rect(hx + hb_w - 9 - i * 11, hy - 23, 7, 7, (198, 118, 52), 255)

        g.fill_rect(hx, hy - 11, hb_w, 6, (22, 26, 22), 225)
        g.fill_rect(hx + 1, hy - 10, int((hb_w - 2) * clamp01(self.inv["xp"] / 100.0)), 4, (124, 238, 72), 255)
        g.draw_text(str(self.inv["lvl"]), SCREEN_W // 2, hy - 17, g.f_sbold, (148, 255, 96), align="center_both")

        g.fill_rect(hx, hy, hb_w, slot_s + 4, (28, 30, 34), 215)
        g.draw_rect(hx, hy, hb_w, slot_s + 4, (130, 134, 142), 220)
        slot_items = (
            ((74, 224, 232), 0),
            ((74, 224, 232), 0),
            ((210, 216, 224), 0),
            ((118, 84, 48),  self.inv["wood"]),
            ((138, 98, 68),  self.inv["dirt"]),
            ((134, 136, 140), self.inv["stone"]),
            ((238, 134, 138), self.inv["pork"]),
            ((245, 245, 248), self.inv["wool"]),
            ((104, 184, 62), 0),
        )
        for i, (col, cnt) in enumerate(slot_items):
            sx = hx + 2 + i * slot_s
            sy = hy + 2
            g.fill_rect(sx + 2, sy + 2, slot_s - 4, slot_s - 4, (58, 60, 66), 190)
            g.fill_rect(sx + 8, sy + 7, slot_s - 16, slot_s - 16, col, 245)
            if cnt > 0:
                g.draw_text(str(cnt), sx + slot_s - 5, sy + slot_s - 14, g.f_micro, (255, 255, 255), align="right")
            if i == self.hotbar_slot:
                g.draw_rect(sx - 1, sy - 1, slot_s + 2, slot_s + 2, (255, 255, 255), 255, thick=2)

    def render(self, g, draw_backdrop_fn=None):
        t = self.t
        day_ang = (0.75 + t * 0.065) % math.tau
        day_f, _ = self.sky.render(g, day_ang, t)

        eye_x = self.px
        eye_y = self.py + 1.42 + math.sin(self.walk_bob) * 0.045
        eye_z = self.pz
        cy_a, sy_a = math.cos(self.yaw), math.sin(self.yaw)
        cp_a, sp_a = math.cos(self.pitch), math.sin(self.pitch)
        focal = 360.0
        ox, oy = SCREEN_W * 0.5, SCREEN_H * 0.5
        amb = 0.48 + 0.52 * day_f

        # Collect only cached exposed blocks inside the horizontal view frustum!
        pcx, pcz = int(math.floor(eye_x)), int(math.floor(eye_z))
        col_exp = self.col_exposed
        draw_items = []
        tgt_blk = self.goal_target if isinstance(self.goal_target, tuple) else None

        for bx in range(pcx - 8, pcx + 9):
            ddx = (bx + 0.5) - eye_x
            ddx_sy = ddx * sy_a
            ddx_cy = ddx * cy_a
            for bz in range(pcz - 8, pcz + 9):
                ddz = (bz + 0.5) - eye_z
                fz0 = ddx_sy + ddz * cy_a
                if fz0 < 0.25 or fz0 > 9.5:
                    continue
                fx0 = ddx_cy - ddz * sy_a
                if abs(fx0) > fz0 * 1.18 + 1.5:
                    continue
                col = col_exp.get((bx, bz))
                if not col:
                    continue
                fz0_cp = fz0 * cp_a
                for item in col:
                    cz = -(item[1] + 0.5 - eye_y) * sp_a + fz0_cp
                    if cz > 0.35:
                        draw_items.append((cz, 0, item))

        for m in self.mobs:
            dx, dy, dz = m["x"] - eye_x, (m["y"] + 0.5) - eye_y, m["z"] - eye_z
            cz = -dy * sp_a + (dx * sy_a + dz * cy_a) * cp_a
            if 0.45 < cz < 11.0:
                draw_items.append((cz, 1, m))

        for d in self.drops:
            dx, dy, dz = d["x"] - eye_x, d["y"] - eye_y, d["z"] - eye_z
            cz = -dy * sp_a + (dx * sy_a + dz * cy_a) * cp_a
            if 0.4 < cz < 10.0:
                draw_items.append((cz, 2, d))

        for p in self.particles:
            dx, dy, dz = p["x"] - eye_x, p["y"] - eye_y, p["z"] - eye_z
            cz = -dy * sp_a + (dx * sy_a + dz * cy_a) * cp_a
            if 0.4 < cz < 10.0:
                draw_items.append((cz, 3, p))

        draw_items.sort(key=lambda item: item[0], reverse=True)

        pal = MC_BLOCK_PALETTE
        default_pal = ((120, 120, 120), (105, 105, 105), (90, 90, 90))
        tall_grass_pal = ((94, 178, 56), (76, 152, 46), (60, 120, 38))
        flower_pal = ((242, 68, 62), (220, 52, 52), (62, 148, 48))

        for _, tag, obj in draw_items:
            if tag == 0:
                bx, by, bz, bk, fmask = obj
                crk = self.break_prog if tgt_blk == (bx, by, bz) else 0.0
                if bk == "tall_grass":
                    _draw_voxel_box_fp(
                        g, eye_x, eye_y, eye_z, cy_a, sy_a, cp_a, sp_a, focal, ox, oy,
                        bx + 0.5, by + 0.25, bz + 0.5, 0.32, 0.55, 0.32,
                        tall_grass_pal, amb, F_ALL, 255, False, crk,
                    )
                elif bk == "flower":
                    _draw_voxel_box_fp(
                        g, eye_x, eye_y, eye_z, cy_a, sy_a, cp_a, sp_a, focal, ox, oy,
                        bx + 0.5, by + 0.28, bz + 0.5, 0.24, 0.52, 0.24,
                        flower_pal, amb, F_ALL, 255, False, crk,
                    )
                else:
                    _draw_voxel_box_fp(
                        g, eye_x, eye_y, eye_z, cy_a, sy_a, cp_a, sp_a, focal, ox, oy,
                        bx + 0.5, by + 0.5, bz + 0.5, 1.0, 1.0, 1.0,
                        pal.get(bk, default_pal), amb, fmask,
                        215 if bk == "water" else 255, bk == "grass", crk,
                    )
            elif tag == 1:
                m = obj
                hop = abs(math.sin(m["walk_t"] * 4.2)) * 0.08
                hurt = m["hurt_t"] > 0.1
                if m["kind"] == "pig":
                    c1 = (248, 86, 86) if hurt else (244, 158, 166)
                    c2 = (232, 66, 66) if hurt else (228, 134, 144)
                    cols = (c1, c2, c2)
                    _draw_voxel_box_fp(g, eye_x, eye_y, eye_z, cy_a, sy_a, cp_a, sp_a, focal, ox, oy,
                                       m["x"], m["y"] + 0.38 + hop, m["z"], 0.68, 0.54, 0.92, cols, amb)
                    hx = m["x"] + math.sin(m["yaw"]) * 0.48
                    hz = m["z"] + math.cos(m["yaw"]) * 0.48
                    _draw_voxel_box_fp(g, eye_x, eye_y, eye_z, cy_a, sy_a, cp_a, sp_a, focal, ox, oy,
                                       hx, m["y"] + 0.62 + hop, hz, 0.48, 0.46, 0.48, cols, amb)
                elif m["kind"] == "sheep":
                    c1 = (248, 92, 92) if hurt else (246, 246, 250)
                    c2 = (228, 72, 72) if hurt else (226, 226, 234)
                    _draw_voxel_box_fp(g, eye_x, eye_y, eye_z, cy_a, sy_a, cp_a, sp_a, focal, ox, oy,
                                       m["x"], m["y"] + 0.46 + hop, m["z"], 0.74, 0.64, 0.96, (c1, c2, c2), amb)
                    hx = m["x"] + math.sin(m["yaw"]) * 0.50
                    hz = m["z"] + math.cos(m["yaw"]) * 0.50
                    _draw_voxel_box_fp(g, eye_x, eye_y, eye_z, cy_a, sy_a, cp_a, sp_a, focal, ox, oy,
                                       hx, m["y"] + 0.72 + hop, hz, 0.44, 0.44, 0.46,
                                       ((216, 192, 168), (196, 172, 148), (176, 152, 128)), amb)
                else:  # Creeper
                    c1 = (255, 255, 255) if hurt else (78, 184, 62)
                    c2 = (245, 245, 245) if hurt else (58, 154, 48)
                    cols = (c1, c2, c2)
                    _draw_voxel_box_fp(g, eye_x, eye_y, eye_z, cy_a, sy_a, cp_a, sp_a, focal, ox, oy,
                                       m["x"], m["y"] + 0.60 + hop, m["z"], 0.54, 1.05, 0.44, cols, amb)
                    _draw_voxel_box_fp(g, eye_x, eye_y, eye_z, cy_a, sy_a, cp_a, sp_a, focal, ox, oy,
                                       m["x"], m["y"] + 1.38 + hop, m["z"], 0.56, 0.56, 0.56, cols, amb)
            elif tag == 2:
                d = obj
                bob = math.sin(d["age"] * 5.0) * 0.12
                c = d["col"]
                _draw_voxel_box_fp(g, eye_x, eye_y, eye_z, cy_a, sy_a, cp_a, sp_a, focal, ox, oy,
                                   d["x"], d["y"] + bob, d["z"], 0.28, 0.28, 0.28, (c, c, c), 1.0)
            else:
                p = obj
                s = p["sz"]
                c = p["col"]
                _draw_voxel_box_fp(g, eye_x, eye_y, eye_z, cy_a, sy_a, cp_a, sp_a, focal, ox, oy,
                                   p["x"], p["y"], p["z"], s, s, s, (c, c, c), amb)

        self._draw_first_person_hand(g)
        self._draw_minecraft_hud(g)


# ===========================================================================
# 2. MINECRAFT FLOATING SKYBLOCK ISLAND (Classic Orbiting Diorama)
# ===========================================================================
@ScreenSaverRegistry.register
class MinecraftSkyblockSaver(BaseScreenSaver):
    """Classic 3D Orbiting Minecraft Floating Skyblock Island with precomputed
    face-visibility bitmasks, Day/Sunset/Night cycle, Waterfall, Oak Trees & Mobs."""

    saver_id = "mc_island"
    display_name = "Minecraft Skyblock"

    def __init__(self, gfx=None, cfg=None):
        super().__init__(gfx, cfg)
        self.t = 0.0
        self.sky = VoxelSkyRenderer(n_clouds=7, n_stars=48)
        self.blocks = {}
        self.visible_blocks = []  # [(bx, by, bz, kind, face_mask)]
        self._build_world()

    def _build_world(self):
        blk = {}
        for x in range(-4, 5):
            for z in range(-4, 5):
                if abs(x) == 4 and abs(z) == 4:
                    continue
                h = 1 if (x + z <= -2 or (x >= 2 and z <= -1)) else 0
                if x == -3 and z == -3:
                    h = 2
                is_pond = (1 <= x <= 3 and 1 <= z <= 3 and not (x == 3 and z == 3))
                if is_pond:
                    blk[(x, -1, z)] = "sand"
                    blk[(x, 0, z)]  = "water"
                else:
                    near_pond = (0 <= x <= 4 and 0 <= z <= 4 and (x >= 1 or z >= 1) and h == 0)
                    blk[(x, h, z)] = "sand" if (near_pond and (x + z) % 2 == 0) else "grass"
                    for yy in range(-1, h):
                        blk[(x, yy, z)] = "dirt"
                dist_edge = max(abs(x), abs(z))
                bot_y = -3 if dist_edge <= 2 else -2
                for yy in range(bot_y, -1):
                    if (x == -2 and z == 2 and yy == -2) or (x == 2 and z == -2 and yy == -2):
                        blk[(x, yy, z)] = "diamond"
                    elif x == 0 and z == 0 and yy == -3:
                        blk[(x, yy, z)] = "gold"
                    else:
                        blk[(x, yy, z)] = "stone"

        # Cascading Waterfall
        for wy in range(-4, 1):
            blk[(4, wy, 2)] = "water"

        # Oak Tree #1
        for ty in range(2, 5):
            blk[(-2, ty, -2)] = "wood"
        for lx in range(-3, 0):
            for lz in range(-3, 0):
                for ly in (4, 5):
                    if ly == 5 and abs(lx + 2) == 1 and abs(lz + 2) == 1:
                        continue
                    blk.setdefault((lx, ly, lz), "leaves")
        blk[(-2, 6, -2)] = "leaves"

        # Oak Tree #2
        for ty in range(2, 4):
            blk[(2, ty, -2)] = "wood"
        for lx in range(1, 4):
            for lz in range(-3, 0):
                if abs(lx - 2) == 1 and abs(lz + 2) == 1:
                    continue
                blk.setdefault((lx, 4, lz), "leaves")
        blk[(2, 5, -2)] = "leaves"

        self.blocks = blk
        # Precompute exposed blocks AND their 6-bit face-visibility bitmasks once!
        vis = []
        for (x, y, z), kind in blk.items():
            fm = _compute_face_mask(blk, x, y, z, kind)
            if fm:
                vis.append((x, y, z, kind, fm))
        self.visible_blocks = vis

    def update(self, dt: float, speed: float):
        s_dt = dt * speed
        self.t += s_dt
        self.sky.update(s_dt)

    def render(self, g, draw_backdrop_fn=None):
        t = self.t
        day_ang = (t * 0.175) % math.tau
        day_f, night_f = self.sky.render(g, day_ang, t)

        yaw = t * 0.34
        pitch = 0.44 + math.sin(t * 0.25) * 0.08
        cy_a, sy_a = math.cos(yaw), math.sin(yaw)
        cp_a, sp_a = math.cos(pitch), math.sin(pitch)
        cam_dist = 15.8
        focal = 430.0
        ox, oy = SCREEN_W * 0.5, SCREEN_H * 0.55 + math.sin(t * 0.7) * 6.0
        amb = 0.44 + 0.56 * day_f

        # Build back-to-front depth list (static exposed blocks + hopping Creeper & Sheep)
        hop1 = abs(math.sin(t * 3.1)) * 0.35
        hop2 = abs(math.sin(t * 2.4 + 1.5)) * 0.25
        dyn = (
            (-1.0, 1.0 + hop1, 1.0, "creeper", F_ALL),
            (-1.0, 2.0 + hop1, 1.0, "creeper", F_ALL),
            (0.0,  1.0 + hop2, -1.0, "sheep",  F_ALL),
        )

        sorted_blks = []
        for bx, by, bz, kind, fmask in self.visible_blocks:
            z1 = -bx * sy_a + bz * cy_a
            cz = -by * sp_a + z1 * cp_a + cam_dist
            sorted_blks.append((cz, bx, by, bz, kind, fmask))
        for bx, by, bz, kind, fmask in dyn:
            z1 = -bx * sy_a + bz * cy_a
            cz = -by * sp_a + z1 * cp_a + cam_dist
            sorted_blks.append((cz, bx, by, bz, kind, fmask))
        sorted_blks.sort(key=lambda item: item[0], reverse=True)

        pal = MC_BLOCK_PALETTE
        fill_quad = g.fill_quad
        # Exact world-space camera position for zero-cross-product axis-aligned backface culling!
        cam_x = cam_dist * cp_a * sy_a
        cam_y = cam_dist * sp_a
        cam_z = -cam_dist * cp_a * cy_a

        for _, bx, by, bz, kind, fmask in sorted_blks:
            x0, x1 = bx - 0.5, bx + 0.5
            y0, y1 = by - 0.5, by + 0.5
            z0, z1 = bz - 0.5, bz + 0.5
            vmask = fmask & (
                (F_TOP if cam_y > y1 else 0) |
                (F_BOT if cam_y < y0 else 0) |
                (F_PZ  if cam_z > z1 else 0) |
                (F_NZ  if cam_z < z0 else 0) |
                (F_PX  if cam_x > x1 else 0) |
                (F_NX  if cam_x < x0 else 0)
            )
            if vmask == 0:
                continue

            colors = pal[kind]
            if kind == "water":
                shimmer = int(math.sin(t * 4.5 + bx + bz - by) * 18)
                tc = (max(0, min(255, colors[0][0] + shimmer)), max(0, min(255, colors[0][1] + shimmer)), 245)
                sc = (max(0, min(255, colors[1][0] + shimmer)), max(0, min(255, colors[1][1] + shimmer)), 220)
                colors = (tc, sc, colors[2])

            rx00 = x0 * cy_a + z0 * sy_a; rz00 = -x0 * sy_a + z0 * cy_a
            rx10 = x1 * cy_a + z0 * sy_a; rz10 = -x1 * sy_a + z0 * cy_a
            rx11 = x1 * cy_a + z1 * sy_a; rz11 = -x1 * sy_a + z1 * cy_a
            rx01 = x0 * cy_a + z1 * sy_a; rz01 = -x0 * sy_a + z1 * cy_a

            y1_cp = -y1 * cp_a; y1_sp = -y1 * sp_a + cam_dist
            y0_cp = -y0 * cp_a; y0_sp = -y0 * sp_a + cam_dist

            i0 = focal / (y1_sp + rz00 * cp_a); s0x = ox + rx00 * i0; s0y = oy + (y1_cp - rz00 * sp_a) * i0
            i1 = focal / (y1_sp + rz10 * cp_a); s1x = ox + rx10 * i1; s1y = oy + (y1_cp - rz10 * sp_a) * i1
            i2 = focal / (y1_sp + rz11 * cp_a); s2x = ox + rx11 * i2; s2y = oy + (y1_cp - rz11 * sp_a) * i2
            i3 = focal / (y1_sp + rz01 * cp_a); s3x = ox + rx01 * i3; s3y = oy + (y1_cp - rz01 * sp_a) * i3
            i4 = focal / (y0_sp + rz00 * cp_a); s4x = ox + rx00 * i4; s4y = oy + (y0_cp - rz00 * sp_a) * i4
            i5 = focal / (y0_sp + rz10 * cp_a); s5x = ox + rx10 * i5; s5y = oy + (y0_cp - rz10 * sp_a) * i5
            i6 = focal / (y0_sp + rz11 * cp_a); s6x = ox + rx11 * i6; s6y = oy + (y0_cp - rz11 * sp_a) * i6
            i7 = focal / (y0_sp + rz01 * cp_a); s7x = ox + rx01 * i7; s7y = oy + (y0_cp - rz01 * sp_a) * i7
            sx_arr = (s0x, s1x, s2x, s3x, s4x, s5x, s6x, s7x)
            sy_arr = (s0y, s1y, s2y, s3y, s4y, s5y, s6y, s7y)

            a_val = 215 if kind == "water" else 255
            is_grass = (kind == "grass")

            for bit, k0, k1, k2, k3, cidx, smul, can_gs in _CUBE_FACES:
                if not (vmask & bit):
                    continue
                q0x = sx_arr[k0]; q0y = sy_arr[k0]
                q1x = sx_arr[k1]; q1y = sy_arr[k1]
                q2x = sx_arr[k2]; q2y = sy_arr[k2]
                q3x = sx_arr[k3]; q3y = sy_arr[k3]

                rgb = colors[cidx]
                mul = smul * amb
                r = int(rgb[0] * mul); gr = int(rgb[1] * mul); b = int(rgb[2] * mul)
                col = (255 if r > 255 else r, 255 if gr > 255 else gr, 255 if b > 255 else b)
                fill_quad(q0x, q0y, q1x, q1y, q2x, q2y, q3x, q3y, col, a_val)

                if is_grass and can_gs:
                    gr0 = int(92 * mul); gr1 = int(172 * mul); gr2 = int(54 * mul)
                    gcol = (255 if gr0 > 255 else gr0, 255 if gr1 > 255 else gr1, 255 if gr2 > 255 else gr2)
                    m3x = q0x + (q3x - q0x) * 0.28; m3y = q0y + (q3y - q0y) * 0.28
                    m2x = q1x + (q2x - q1x) * 0.28; m2y = q1y + (q2y - q1y) * 0.28
                    fill_quad(q0x, q0y, q1x, q1y, m2x, m2y, m3x, m3y, gcol, 255)

        # Glowing golden Minecraft XP orbs / fireflies at dusk & night
        if night_f > 0.15:
            a_glow = int(90 * night_f)
            a_core = int(240 * night_f)
            for fi in range(8):
                fx = int(SCREEN_W * 0.5 + math.sin(t * 0.9 + fi * 1.1) * 165)
                fy = int(SCREEN_H * 0.52 + math.cos(t * 1.3 + fi * 0.9) * 85)
                g.fill_circle(fx, fy, 4, (190, 255, 90), a_glow)
                g.fill_rect(fx - 1, fy - 1, 3, 3, (240, 255, 160), a_core)
