#!/usr/bin/env python3
"""CS 3D Entities: Soldiers (Player & Bots w/ Head/Body Hitboxes), 3D Viewmodels, C4 Bomb, Grenades, FX."""

import math

from cs_core.constants import CT_ACCENT, CT_COLOR, T_ACCENT, T_COLOR, TEAM_CT, WEAPONS
from cs_core.math3d import ray_aabb_3d


class Soldier:
    """Shared CT/T tactical soldier entity for both the human player and AI bots."""

    def __init__(self, name: str, team: str, is_human: bool = False):
        self.name = name
        self.team = team
        self.is_human = is_human

        self.x = 0.0
        self.y = 0.0
        self.z = 0.0
        self.vy = 0.0
        self.yaw = 0.0
        self.pitch = 0.0
        self.radius = 0.44
        self.crouching = False

        self.hp = 100.0
        self.armor = 0.0
        self.alive = True
        self.cash = 1600
        self.kills = 0
        self.deaths = 0
        self.has_defuse_kit = False
        self.has_c4 = False

        # Weapon slots: 0=primary, 1=pistol, 2=knife, 3=hegrenade
        self.slots: list[str | None] = [None, "pistol" if team == TEAM_CT else "glock", "knife", None]
        self.mag: dict[str, int] = {}
        self.reserve: dict[str, int] = {}
        self.active_slot = 1
        self._reset_starter_ammo()

        self.fire_cd = 0.0
        self.reload_timer = 0.0
        self.shoot_flash = 0.0
        self.hit_flash = 0.0
        self.recoil_kick = 0.0
        self.walk_phase = 0.0
        self.speed = 0.0
        self.scoped = False

        # Bot AI fields
        self.path: list[str] = []
        self.ai_role = "mid"
        self.ai_goal_wp = "mid_door"
        self.ai_target = None
        self.ai_react_t = 0.0
        self.ai_strafe_dir = 1.0
        self.ai_strafe_t = 0.0
        self.ai_repath_t = 0.0
        self.ai_scan_t = 0.0
        self.defusing = False
        self.planting = False

    def _reset_starter_ammo(self):
        for wid in ("pistol", "glock", "ak47", "m4a4", "mp9", "nova", "awp", "hegrenade"):
            w = WEAPONS[wid]
            self.mag[wid] = w["mag"]
            self.reserve[wid] = w["reserve"]

    def reset_for_round(self, x: float, z: float, yaw: float, keep_gear: bool = True):
        self.x, self.y, self.z = x, 0.0, z
        self.vy = 0.0
        self.yaw = yaw
        self.pitch = 0.0
        self.hp = 100.0
        self.alive = True
        self.crouching = False
        self.scoped = False
        self.fire_cd = 0.0
        self.reload_timer = 0.0
        self.shoot_flash = 0.0
        self.hit_flash = 0.0
        self.recoil_kick = 0.0
        self.has_c4 = False
        self.planting = False
        self.defusing = False
        self.path = []
        self.ai_target = None

        pistol_id = "pistol" if self.team == TEAM_CT else "glock"
        if not keep_gear:
            self.slots = [None, pistol_id, "knife", None]
            self.armor = 0.0
            self.has_defuse_kit = False
        else:
            self.slots[1] = pistol_id
            self.slots[2] = "knife"

        # Refill magazines for owned weapons at round start
        for wid in self.slots:
            if wid and wid in WEAPONS:
                self.mag[wid] = WEAPONS[wid]["mag"]
                self.reserve[wid] = WEAPONS[wid]["reserve"]
        self.active_slot = 0 if self.slots[0] else 1

    def give_weapon(self, wid: str):
        w = WEAPONS[wid]
        sl = w["slot"]
        self.slots[sl] = wid
        self.mag[wid] = w["mag"]
        self.reserve[wid] = w["reserve"]
        self.active_slot = sl
        self.reload_timer = 0.0
        self.scoped = False

    def current_weapon_id(self) -> str:
        wid = self.slots[self.active_slot]
        if wid:
            return wid
        for i in (0, 1, 2):
            if self.slots[i]:
                self.active_slot = i
                return self.slots[i]
        return "knife"

    def current_weapon(self) -> dict:
        return WEAPONS[self.current_weapon_id()]

    def cycle_slot(self, delta: int):
        for step in range(1, 5):
            cand = (self.active_slot + delta * step) % 4
            if self.slots[cand]:
                self.active_slot = cand
                self.reload_timer = 0.0
                self.scoped = False
                return

    def start_reload(self) -> bool:
        wid = self.current_weapon_id()
        w = WEAPONS[wid]
        if w["mag"] <= 0 or self.reload_timer > 0.0:
            return False
        if self.mag.get(wid, 0) >= w["mag"] or self.reserve.get(wid, 0) <= 0:
            return False
        self.reload_timer = w["reload"]
        self.scoped = False
        return True

    def finish_reload(self):
        wid = self.current_weapon_id()
        w = WEAPONS[wid]
        need = w["mag"] - self.mag.get(wid, 0)
        take = min(need, self.reserve.get(wid, 0))
        self.mag[wid] = self.mag.get(wid, 0) + take
        self.reserve[wid] = self.reserve.get(wid, 0) - take

    def eye_height(self) -> float:
        return 1.16 if self.crouching else 1.58

    def ray_hit(self, ox: float, oy: float, oz: float,
                dx: float, dy: float, dz: float, max_d: float) -> tuple[float | None, bool]:
        """Test 3D bullet ray against Head AABB first, then Body AABB. Returns (dist, is_headshot)."""
        if not self.alive:
            return None, False
        h_scale = 0.72 if self.crouching else 1.0
        x, y, z = self.x, self.y, self.z
        # Head hitbox (generous crisp box at top of character)
        hy0 = y + 1.38 * h_scale
        hy1 = y + 1.84 * h_scale
        hd = ray_aabb_3d(ox, oy, oz, dx, dy, dz, x - 0.24, hy0, z - 0.24, x + 0.24, hy1, z + 0.24, max_d)
        if hd is not None:
            return hd, True
        # Torso + legs hitbox
        bd = ray_aabb_3d(ox, oy, oz, dx, dy, dz, x - 0.36, y, z - 0.36, x + 0.36, hy0, z + 0.36, max_d)
        if bd is not None:
            return bd, False
        return None, False

    def take_damage(self, dmg: float, headshot: bool = False) -> bool:
        """Apply CS:GO damage with Kevlar armor absorption. Returns True if killed."""
        if not self.alive:
            return False
        self.hit_flash = 0.18
        if self.armor > 0.0:
            ratio = 0.65 if headshot else 0.55
            absorbed = min(self.armor, dmg * (1.0 - ratio))
            self.armor -= absorbed
            dmg -= absorbed * 0.85
        self.hp = max(0.0, self.hp - dmg)
        if self.hp <= 0.0:
            self.alive = False
            self.deaths += 1
            self.scoped = False
            return True
        return False

    def draw_3d(self, gl):
        """Render articulated 3D CT or T soldier model."""
        x, y, z, yaw = self.x, self.y, self.z, self.yaw
        c, s = math.cos(yaw), math.sin(yaw)
        body_col = CT_COLOR if self.team == TEAM_CT else T_COLOR
        acc_col = CT_ACCENT if self.team == TEAM_CT else T_ACCENT
        pants_col = (0.14, 0.20, 0.30) if self.team == TEAM_CT else (0.36, 0.32, 0.26)
        skin_col = (0.86, 0.70, 0.56)

        if not self.alive:
            # Fallen soldier on ground
            gl.draw_box(x, 0.16, z, yaw, 0.56, 0.26, 0.90, *body_col)
            gl.draw_box(x + s * 0.60, 0.18, z + c * 0.60, yaw, 0.36, 0.32, 0.36, *skin_col)
            gl.draw_box(x - s * 0.65, 0.14, z - c * 0.65, yaw, 0.42, 0.22, 0.72, *pants_col)
            return

        h_sc = 0.74 if self.crouching else 1.0
        fl = 0.55 if self.hit_flash > 0.0 else 0.0
        bc = (min(1.0, body_col[0] + fl), body_col[1] * (1.0 - fl * 0.4), body_col[2] * (1.0 - fl * 0.4))

        swing = math.sin(self.walk_phase) * min(0.7, self.speed * 0.12)
        bob = abs(math.cos(self.walk_phase)) * min(0.06, self.speed * 0.01)

        # Legs
        for side, ang in ((-1.0, swing), (1.0, -swing)):
            ox = side * 0.14
            gl.draw_box(
                x + c * ox + s * math.sin(ang) * 0.15,
                y + 0.38 * h_sc,
                z - s * ox + c * math.sin(ang) * 0.15,
                yaw, 0.21, 0.74 * h_sc, 0.22, *pants_col, pitch=ang,
            )

        # Tactical Vest Torso + Team Shoulder Band
        ty = y + 1.06 * h_sc + bob
        gl.draw_box(x, ty, z, yaw, 0.56, 0.66 * h_sc, 0.32, *bc)
        gl.draw_box(x, ty + 0.12 * h_sc, z, yaw, 0.60, 0.16 * h_sc, 0.35, *acc_col)

        # C4 backpack on T carrier's back
        if self.has_c4:
            gl.draw_box(x - s * 0.22, ty, z - c * 0.22, yaw, 0.30, 0.34, 0.14, 0.85, 0.22, 0.18)

        # Head + Helmet (CT) or Balaclava/Bandana (T)
        hy = y + 1.60 * h_sc + bob
        gl.draw_box(x, hy, z, yaw, 0.36, 0.38, 0.36, *skin_col)
        if self.team == TEAM_CT:
            # CT dark navy helmet + glowing blue goggles
            gl.draw_box(x, hy + 0.14, z, yaw, 0.42, 0.22, 0.42, 0.14, 0.20, 0.32)
            gl.draw_box(x + s * 0.19, hy + 0.03, z + c * 0.19, yaw, 0.32, 0.11, 0.06, 0.22, 0.78, 0.98)
        else:
            # T desert wrap/bandana
            gl.draw_box(x, hy + 0.14, z, yaw, 0.40, 0.16, 0.40, 0.68, 0.28, 0.16)
            gl.draw_box(x + s * 0.18, hy - 0.04, z + c * 0.18, yaw, 0.34, 0.16, 0.08, 0.22, 0.20, 0.20)

        # Arms + Held Weapon
        wid = self.current_weapon_id()
        w = WEAPONS[wid]
        for side in (-1.0, 1.0):
            ox = side * 0.36
            gl.draw_box(x + c * ox + s * 0.22, ty + 0.06, z - s * ox + c * 0.22, yaw, 0.16, 0.50, 0.18, *bc, pitch=-1.2)

        w_len = 0.85 if wid == "awp" else (0.66 if wid in ("ak47", "m4a4", "nova") else (0.42 if wid == "mp9" else 0.30))
        gx = x + c * 0.26 + s * (0.45 + w_len * 0.35)
        gz = z - s * 0.26 + c * (0.45 + w_len * 0.35)
        gl.draw_box(gx, ty + 0.12, gz, yaw, 0.10, 0.13, w_len, *w["col"])

        if self.shoot_flash > 0.0:
            fx = x + c * 0.26 + s * (0.50 + w_len * 0.85)
            fz = z - s * 0.26 + c * (0.50 + w_len * 0.85)
            gl.draw_box(fx, ty + 0.12, fz, yaw, 0.28, 0.28, 0.28, 1.0, 0.88, 0.25)


class ViewmodelRenderer:
    """Renders crisp first-person 3D weapons & gloved hands in camera view-space."""

    @staticmethod
    def draw(gl, soldier: Soldier, t: float):
        if not soldier.alive or soldier.scoped:
            return
        wid = soldier.current_weapon_id()
        w = WEAPONS[wid]

        bob_x = math.sin(soldier.walk_phase) * min(0.022, soldier.speed * 0.004)
        bob_y = abs(math.cos(soldier.walk_phase)) * min(0.018, soldier.speed * 0.003)
        kick = soldier.recoil_kick * 0.14
        reload_dip = -0.22 * math.sin(min(1.0, soldier.reload_timer) * math.pi) if soldier.reload_timer > 0 else 0.0

        # View-space coordinates: +X right, +Y up, -Z forward into screen!
        bx = 0.27 + bob_x
        by = -0.24 - bob_y + reload_dip
        bz = -0.58 + kick
        pitch_kick = soldier.recoil_kick * 0.26

        glove = (0.14, 0.18, 0.24) if soldier.team == TEAM_CT else (0.36, 0.26, 0.18)

        if wid == "knife":
            # Tactical curved blade + handle
            slash = -0.65 * math.sin(min(1.0, soldier.fire_cd * 3.0) * math.pi) if soldier.fire_cd > 0 else 0.0
            gl.draw_box(bx + slash * 0.18, by - 0.02, bz + 0.05, -0.35 + slash, 0.08, 0.08, 0.22, *glove)
            gl.draw_box(bx - 0.03 + slash * 0.25, by + 0.04, bz - 0.14, -0.35 + slash, 0.03, 0.05, 0.26, 0.82, 0.86, 0.92)
            return

        if wid == "hegrenade":
            gl.draw_box(bx, by, bz + 0.04, 0.2, 0.11, 0.11, 0.11, *glove)
            gl.draw_box(bx - 0.01, by + 0.06, bz - 0.04, 0.2, 0.10, 0.13, 0.10, 0.26, 0.44, 0.24)
            gl.draw_box(bx - 0.01, by + 0.14, bz - 0.04, 0.2, 0.04, 0.04, 0.04, 0.92, 0.80, 0.22)
            return

        # Right supporting glove
        gl.draw_box(bx + 0.02, by - 0.08, bz + 0.14, 0.0, 0.09, 0.10, 0.18, *glove, pitch=pitch_kick)

        if wid == "ak47":
            # Iconic AK-47: wooden handguard/stock, dark steel receiver, curved magazine, long barrel
            gl.draw_box(bx, by, bz + 0.06, 0.0, 0.08, 0.11, 0.34, 0.18, 0.19, 0.22, pitch=pitch_kick)
            gl.draw_box(bx, by + 0.01, bz - 0.20, 0.0, 0.075, 0.085, 0.24, 0.58, 0.32, 0.14, pitch=pitch_kick)
            gl.draw_box(bx, by + 0.02, bz - 0.42, 0.0, 0.035, 0.035, 0.26, 0.16, 0.17, 0.20, pitch=pitch_kick)
            gl.draw_box(bx, by - 0.12, bz - 0.06, 0.0, 0.055, 0.18, 0.09, 0.42, 0.24, 0.12, pitch=pitch_kick + 0.25)
            muzzle_z = bz - 0.58
        elif wid == "m4a4":
            # M4A4 tactical rail rifle + carry handle sight + dark barrel
            gl.draw_box(bx, by, bz + 0.04, 0.0, 0.08, 0.11, 0.38, 0.20, 0.22, 0.26, pitch=pitch_kick)
            gl.draw_box(bx, by + 0.08, bz + 0.02, 0.0, 0.04, 0.05, 0.20, 0.14, 0.16, 0.20, pitch=pitch_kick)
            gl.draw_box(bx, by + 0.01, bz - 0.36, 0.0, 0.036, 0.036, 0.34, 0.16, 0.18, 0.22, pitch=pitch_kick)
            gl.draw_box(bx, by - 0.11, bz - 0.05, 0.0, 0.05, 0.16, 0.08, 0.26, 0.28, 0.32, pitch=pitch_kick)
            muzzle_z = bz - 0.56
        elif wid == "awp":
            # AWP olive-green sniper body + mounted scope + extra long barrel
            gl.draw_box(bx, by, bz + 0.04, 0.0, 0.085, 0.11, 0.44, 0.20, 0.36, 0.22, pitch=pitch_kick)
            gl.draw_box(bx, by + 0.10, bz - 0.02, 0.0, 0.055, 0.055, 0.28, 0.12, 0.13, 0.15, pitch=pitch_kick)
            gl.draw_box(bx, by + 0.02, bz - 0.44, 0.0, 0.036, 0.036, 0.52, 0.14, 0.15, 0.17, pitch=pitch_kick)
            muzzle_z = bz - 0.72
        elif wid == "nova":
            # Pump shotgun
            gl.draw_box(bx, by, bz + 0.02, 0.0, 0.085, 0.10, 0.36, 0.22, 0.23, 0.26, pitch=pitch_kick)
            gl.draw_box(bx, by - 0.02, bz - 0.22, 0.0, 0.08, 0.07, 0.22, 0.52, 0.32, 0.18, pitch=pitch_kick)
            gl.draw_box(bx, by + 0.03, bz - 0.36, 0.0, 0.042, 0.042, 0.36, 0.18, 0.19, 0.22, pitch=pitch_kick)
            muzzle_z = bz - 0.56
        elif wid == "mp9":
            # Compact SMG
            gl.draw_box(bx, by, bz + 0.02, 0.0, 0.075, 0.11, 0.30, 0.28, 0.32, 0.38, pitch=pitch_kick)
            gl.draw_box(bx, by - 0.10, bz - 0.02, 0.0, 0.045, 0.15, 0.06, 0.16, 0.18, 0.22, pitch=pitch_kick)
            muzzle_z = bz - 0.20
        else:
            # USP-S / Glock-18 Pistol (with silencer on CT USP-S!)
            gl.draw_box(bx, by + 0.02, bz + 0.04, 0.0, 0.065, 0.085, 0.22, *w["col"], pitch=pitch_kick)
            gl.draw_box(bx, by - 0.06, bz + 0.10, 0.0, 0.055, 0.11, 0.07, 0.16, 0.17, 0.20, pitch=pitch_kick + 0.2)
            if wid == "pistol":
                gl.draw_box(bx, by + 0.03, bz - 0.15, 0.0, 0.042, 0.042, 0.18, 0.14, 0.15, 0.18, pitch=pitch_kick)
                muzzle_z = bz - 0.27
            else:
                muzzle_z = bz - 0.10

        # Muzzle flash star right at barrel tip!
        if soldier.shoot_flash > 0.0:
            gl.draw_box(bx, by + 0.03, muzzle_z, t * 25.0, 0.14, 0.14, 0.06, 1.0, 0.90, 0.30)


class BombC4:
    """C4 Explosive state machine: carried, planted (35s countdown), defused, or exploded."""

    FUSE_TIME = 35.0

    def __init__(self):
        self.reset()

    def reset(self):
        self.planted = False
        self.defused = False
        self.exploded = False
        self.site = ""
        self.x = 0.0
        self.z = 0.0
        self.timer = self.FUSE_TIME
        self.beep_cd = 0.0
        self.plant_progress = 0.0
        self.defuse_progress = 0.0

    def plant(self, x: float, z: float, site: str):
        self.planted = True
        self.defused = False
        self.exploded = False
        self.x = x
        self.z = z
        self.site = site
        self.timer = self.FUSE_TIME
        self.beep_cd = 0.1

    def draw_3d(self, gl, t: float):
        if not self.planted or self.exploded:
            return
        gl.draw_box(self.x, 0.10, self.z, 0.4, 0.42, 0.16, 0.30, 0.30, 0.32, 0.26)
        # Blinking red C4 LED (blinks faster as timer drops!)
        rate = 12.0 if self.timer < 6.0 else (6.0 if self.timer < 15.0 else 2.5)
        lit = (int(t * rate) % 2 == 0)
        gl.draw_box(self.x, 0.20, self.z, 0.4, 0.12, 0.06, 0.12, 1.0 if lit else 0.3, 0.1, 0.1)


class Grenade:
    __slots__ = ("x", "y", "z", "vx", "vy", "vz", "fuse", "owner")

    def __init__(self, x: float, y: float, z: float, vx: float, vy: float, vz: float, owner: Soldier):
        self.x, self.y, self.z = x, y, z
        self.vx, self.vy, self.vz = vx, vy, vz
        self.fuse = 1.65
        self.owner = owner


class Tracer:
    __slots__ = ("x", "y", "z", "yaw", "pitch", "length", "life", "col")

    def __init__(self, x: float, y: float, z: float, yaw: float, pitch: float, length: float, col=(1.0, 0.92, 0.42)):
        self.x, self.y, self.z = x, y, z
        self.yaw, self.pitch = yaw, pitch
        self.length = length
        self.life = 0.075
        self.col = col


class Particle:
    __slots__ = ("x", "y", "z", "vx", "vy", "vz", "size", "life", "max_life", "col", "gravity")

    def __init__(self, x: float, y: float, z: float, vx: float, vy: float, vz: float,
                 size: float, life: float, col: tuple, gravity: float = 11.0):
        self.x, self.y, self.z = x, y, z
        self.vx, self.vy, self.vz = vx, vy, vz
        self.size = size
        self.life = life
        self.max_life = life
        self.col = col
        self.gravity = gravity
