#!/usr/bin/env python3
"""3D Game Entities: Articulated Humanoids (Player, NPCs, Cops), Drivable Vehicles, Tracers, Particles, Pickups."""

import math
import random

from gta_core.constants import (
    PED_PANTS,
    PED_SHIRTS,
    PED_SKINS,
    VEHICLE_TYPES,
    WEAPONS,
)


class Humanoid:
    """Articulated low-poly 3D character with walk/sprint cycle, punch combo, gun aim, and KO fall."""

    def __init__(self, x: float, z: float, shirt: tuple, pants: tuple, skin: tuple,
                 is_player: bool = False, is_cop: bool = False):
        self.x = x
        self.y = 0.0
        self.z = z
        self.vx = 0.0
        self.vy = 0.0
        self.vz = 0.0
        self.yaw = 0.0
        self.radius = 0.48
        self.hp = 100.0
        self.max_hp = 100.0
        self.alive = True
        self.dead_timer = 0.0

        self.shirt = shirt
        self.pants = pants
        self.skin = skin
        self.is_player = is_player
        self.is_cop = is_cop

        self.walk_phase = 0.0
        self.speed = 0.0
        self.punch_timer = 0.0
        self.punch_side = 1
        self.shoot_timer = 0.0
        self.hit_flash = 0.0
        self.weapon_idx = 0
        self.vehicle = None  # Reference to Vehicle if driving

    def draw(self, gl):
        if self.vehicle is not None:
            return
        x, y, z, yaw = self.x, self.y, self.z, self.yaw
        c, s = math.cos(yaw), math.sin(yaw)

        # Knocked-out ragdoll lying flat on ground
        if not self.alive:
            gl.draw_box(x, 0.22, z, yaw, 0.56, 0.30, 0.90, *self.shirt)
            gl.draw_box(x + s * 0.62, 0.22, z + c * 0.62, yaw, 0.38, 0.34, 0.38, *self.skin)
            gl.draw_box(x - s * 0.68, 0.18, z - c * 0.68, yaw, 0.44, 0.24, 0.72, *self.pants)
            return

        # Hit flash tint
        flash = 0.55 if self.hit_flash > 0.0 else 0.0
        sh = (min(1.0, self.shirt[0] + flash), min(1.0, self.shirt[1] * (1.0 - flash * 0.5)), min(1.0, self.shirt[2] * (1.0 - flash * 0.5)))

        # Ground contact shadow
        gl.draw_box(x, 0.04, z, yaw, 0.78, 0.02, 0.62, 0.07, 0.08, 0.10)

        # Leg & arm swing angles
        swing = math.sin(self.walk_phase) * min(0.75, self.speed * 0.12)
        bob = abs(math.cos(self.walk_phase)) * min(0.08, self.speed * 0.014)

        # Legs (left / right offset along local X = (c, -s))
        for side, ang in ((-1.0, swing), (1.0, -swing)):
            ox = side * 0.15
            lx = x + c * ox + s * (math.sin(ang) * 0.18)
            lz = z - s * ox + c * (math.sin(ang) * 0.18)
            gl.draw_box(lx, y + 0.40 + bob * 0.4, lz, yaw, 0.22, 0.78, 0.24, *self.pants, pitch=ang)

        # Torso
        gl.draw_box(x, y + 1.12 + bob, z, yaw, 0.56, 0.70, 0.32, *sh)

        # Head + hair/police cap
        gl.draw_box(x, y + 1.68 + bob, z, yaw, 0.38, 0.40, 0.38, *self.skin)
        if self.is_cop:
            gl.draw_box(x, y + 1.92 + bob, z, yaw, 0.42, 0.14, 0.44, 0.12, 0.18, 0.36)
            gl.draw_box(x + s * 0.14, y + 1.88 + bob, z + c * 0.14, yaw, 0.36, 0.05, 0.24, 0.08, 0.10, 0.18)
        elif self.is_player:
            # Iconic dark hair + cool Vice sunglasses
            gl.draw_box(x, y + 1.90 + bob, z, yaw, 0.40, 0.12, 0.40, 0.14, 0.11, 0.10)
            gl.draw_box(x + s * 0.19, y + 1.71 + bob, z + c * 0.19, yaw, 0.34, 0.09, 0.06, 0.06, 0.07, 0.10)
        else:
            gl.draw_box(x, y + 1.90 + bob, z, yaw, 0.39, 0.10, 0.39, 0.18, 0.14, 0.12)

        # Arms (with Punch lunge or Gun Aim!)
        has_gun = (self.weapon_idx > 0) or self.is_cop
        for side in (-1.0, 1.0):
            ox = side * 0.38
            fwd = 0.0
            pitch = -swing * side
            if self.punch_timer > 0.0 and side == self.punch_side:
                p_ext = math.sin((self.punch_timer / 0.24) * math.pi)
                fwd = 0.48 * p_ext
                pitch = -1.35 * p_ext
            elif has_gun and side > 0:
                fwd = 0.26
                pitch = -1.45
            ax = x + c * ox + s * fwd
            az = z - s * ox + c * fwd
            ay = y + 1.12 + bob + (0.14 if abs(pitch) > 0.8 else 0.0)
            gl.draw_box(ax, ay, az, yaw, 0.18, 0.62, 0.20, *sh, pitch=pitch)

        # Held Weapon & Muzzle Flash
        if has_gun:
            gx = x + c * 0.38 + s * 0.62
            gz = z - s * 0.38 + c * 0.62
            gy = y + 1.24 + bob
            w_len = 0.62 if self.weapon_idx == 3 else (0.44 if self.weapon_idx == 2 else 0.34)
            gl.draw_box(gx, gy, gz, yaw, 0.10, 0.12, w_len, 0.16, 0.18, 0.22)
            if self.shoot_timer > 0.0:
                fx = x + c * 0.38 + s * (0.62 + w_len * 0.6)
                fz = z - s * 0.38 + c * (0.62 + w_len * 0.6)
                gl.draw_box(fx, gy, fz, yaw, 0.28, 0.28, 0.28, 1.0, 0.88, 0.26)


class Player(Humanoid):
    def __init__(self, x: float, z: float):
        # Iconic Hawaiian Teal Shirt + Jeans (Tommy Vercetti tribute!)
        super().__init__(
            x, z,
            shirt=(0.12, 0.78, 0.84),
            pants=(0.18, 0.34, 0.62),
            skin=(0.90, 0.72, 0.58),
            is_player=True,
        )
        self.armor = 50.0
        self.cash = 250
        self.wanted = 0          # 0..5 stars
        self.wanted_heat = 0.0   # continuous heat 0..5.0
        self.wanted_cooldown = 0.0
        self.attack_cd = 0.0
        self.combo_step = 0
        self.kills = 0
        self.wasted_timer = 0.0
        self.ammo = [0, 80, 180, 32]  # Fists (inf), Pistol, SMG, Shotgun

    def current_weapon(self) -> dict:
        return WEAPONS[self.weapon_idx]

    def add_heat(self, amount: float):
        self.wanted_heat = min(5.0, self.wanted_heat + amount)
        self.wanted = min(5, max(self.wanted, int(math.ceil(self.wanted_heat))))
        self.wanted_cooldown = 20.0

    def take_damage(self, dmg: float):
        if not self.alive:
            return
        self.hit_flash = 0.20
        if self.armor > 0.0:
            absorb = min(self.armor, dmg * 0.65)
            self.armor -= absorb
            dmg -= absorb
        self.hp = max(0.0, self.hp - dmg)
        if self.hp <= 0.0:
            self.alive = False
            self.wasted_timer = 3.2
            if self.vehicle:
                self.vehicle.driver = None
                self.vehicle = None


class NPC(Humanoid):
    def __init__(self, x: float, z: float, rng: random.Random, is_cop: bool = False):
        if is_cop:
            shirt = (0.16, 0.24, 0.48)
            pants = (0.12, 0.16, 0.28)
            skin = rng.choice(PED_SKINS)
        else:
            shirt = rng.choice(PED_SHIRTS)
            pants = rng.choice(PED_PANTS)
            skin = rng.choice(PED_SKINS)
        super().__init__(x, z, shirt, pants, skin, is_player=False, is_cop=is_cop)
        self.hp = 85.0 if is_cop else 55.0
        self.max_hp = self.hp
        self.weapon_idx = 1 if is_cop else 0
        self.ai_state = "chase" if is_cop else "walk"  # walk | flee | fight | chase
        self.target_x = x
        self.target_z = z
        self.ai_timer = rng.uniform(0.5, 2.5)
        self.attack_cd = rng.uniform(0.4, 1.0)
        self.brave = (rng.random() < 0.35) or is_cop


class Vehicle:
    """Drivable 3D car with arcade physics, drift, traffic AI, and damage/explosion."""

    def __init__(self, vtype: str, x: float, z: float, yaw: float, rng: random.Random):
        spec = VEHICLE_TYPES[vtype]
        self.vtype = vtype
        self.name = spec["name"]
        self.x = x
        self.y = 0.0
        self.z = z
        self.yaw = yaw
        self.speed = 0.0
        self.max_speed = spec["max_speed"]
        self.accel = spec["accel"]
        self.turn_rate = spec["turn_rate"]
        self.length = spec["length"]
        self.width = spec["width"]
        self.radius = 1.65
        self.hp = float(spec["hp"])
        self.max_hp = float(spec["hp"])
        self.color = rng.choice(spec["colors"])
        self.is_police = (vtype == "police")
        self.is_taxi = (vtype == "taxi")

        self.driver = None          # None | "player" | "ai" | "cop"
        self.siren_on = self.is_police
        self.destroyed = False
        self.smoke_timer = 0.0
        self.ai_dir = 0             # 0:+Z, 1:+X, 2:-Z, 3:-X
        self.ai_turn_cd = 0.0
        self.ai_stuck_t = 0.0
        self.dismounted = False

    def draw(self, gl, t: float):
        sx = self.width / 1.9
        sz = self.length / 4.2
        col = (0.14, 0.14, 0.16) if self.destroyed else self.color
        gl.draw_car(
            self.x, self.y, self.z, self.yaw,
            sx, 1.0, sz, col,
            is_police=self.is_police and not self.destroyed,
            is_taxi=self.is_taxi and not self.destroyed,
            siren_t=t if self.siren_on else 0.0,
        )


class Tracer:
    __slots__ = ("x", "y", "z", "yaw", "length", "life", "col")

    def __init__(self, x: float, y: float, z: float, yaw: float, length: float, col=(1.0, 0.92, 0.35)):
        self.x = x
        self.y = y
        self.z = z
        self.yaw = yaw
        self.length = length
        self.life = 0.09
        self.col = col


class Particle:
    __slots__ = ("x", "y", "z", "vx", "vy", "vz", "size", "life", "max_life", "col", "gravity")

    def __init__(self, x: float, y: float, z: float, vx: float, vy: float, vz: float,
                 size: float, life: float, col: tuple, gravity: float = 12.0):
        self.x, self.y, self.z = x, y, z
        self.vx, self.vy, self.vz = vx, vy, vz
        self.size = size
        self.life = life
        self.max_life = life
        self.col = col
        self.gravity = gravity


class Pickup:
    __slots__ = ("kind", "x", "z", "value", "life")

    def __init__(self, kind: str, x: float, z: float, value: int = 50):
        self.kind = kind  # "cash" | "health" | "armor" | "ammo"
        self.x = x
        self.z = z
        self.value = value
        self.life = 45.0
