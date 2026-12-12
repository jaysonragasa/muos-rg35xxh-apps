#!/usr/bin/env python3
"""Vice Blocks 3D — Open-World 3D GTA Clone for Anbernic RG35XX H (muOS / Mali-G31 GLES2)."""

import ctypes
import math
import os
import random
import signal
import sys
import time

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from gta_core.ai import WorldAI
from gta_core.city import CityWorld
from gta_core.constants import (
    BTN_A,
    BTN_B,
    BTN_F,
    BTN_L1,
    BTN_L2,
    BTN_R1,
    BTN_R2,
    BTN_SELECT,
    BTN_START,
    BTN_X,
    BTN_Y,
    SCREEN_H,
    SCREEN_W,
    TIME_PRESETS,
    WEAPONS,
)
from gta_core.entities import NPC, Player, Tracer
from gta_core.gl_engine import GLEngine, SDL_Event, sdl
from gta_core.hud import HudRenderer
from gta_core.math3d import Mat4, angle_diff, mat4_look_at, mat4_mul, mat4_perspective
from gta_core.sfx import SfxEngine


class GTA3DGame:
    """Main 3D Open-World GTA Game Coordinator."""

    CAM_MODES = [(6.5, 2.7), (9.5, 3.8), (13.0, 5.6)]  # (dist, height)

    def __init__(self):
        self.gl = GLEngine()
        self.joy = sdl.SDL_JoystickOpen(0) if sdl.SDL_NumJoysticks() > 0 else None
        self.num_axes = sdl.SDL_JoystickNumAxes(self.joy) if self.joy else 0

        self.city = CityWorld(seed=1986)
        self.gl.upload_city_mesh(self.city.verts)

        self.sfx = SfxEngine()
        self.hud = HudRenderer()
        self.rng = random.Random(1986)

        # Spawn player on sunny downtown avenue right near starter sports car & park!
        self.player = Player(0.0, 0.0)
        self.ai = WorldAI(self.city, self.sfx)
        self.ai.populate_initial(self.player.x, self.player.z)

        # Camera state
        self.cam_yaw = 0.0
        self.cam_pitch = 0.16
        self.cam_mode = 1
        self.cam_x, self.cam_y, self.cam_z = 0.0, 4.0, -9.0

        # Reusable projection/view/vp matrices (zero per-frame allocations)
        self.m_proj = Mat4()
        self.m_view = Mat4()
        self.m_vp = Mat4()
        mat4_perspective(60.0, SCREEN_W / float(SCREEN_H), 0.35, 240.0, self.m_proj)

        # Game state
        self.running = True
        self.paused = False
        self.pause_sel = 0
        self.time_idx = 0
        self.toast = "Welcome to Vice Blocks 3D! Press [Y] near a car to drive."
        self.toast_until = time.time() + 4.0
        self.fps = 60.0
        self.btn_held: dict[int, bool] = {}
        self.dpad_prev = (0, 0)
        self.locked_target = None

    def _show_toast(self, msg: str, dur: float = 2.2):
        self.toast = msg
        self.toast_until = time.time() + dur

    def _respawn_player(self):
        p = self.player
        if p.vehicle:
            p.vehicle.driver = None
            p.vehicle = None
        p.x, p.y, p.z = 0.0, 0.0, 0.0
        p.vy = 0.0
        p.hp = p.max_hp
        p.armor = 50.0
        p.alive = True
        p.wanted = 0
        p.wanted_heat = 0.0
        p.cash = max(0, p.cash - 100)
        self._show_toast("Discharged from Hospital Plaza (-$100)", 2.5)

    def _nearest_car(self, max_dist: float = 4.6):
        best = None
        best_d = max_dist
        px, pz = self.player.x, self.player.z
        for car in self.ai.cars:
            if car.destroyed:
                continue
            d = math.hypot(car.x - px, car.z - pz)
            if d < best_d:
                best_d = d
                best = car
        return best

    def _toggle_vehicle(self):
        p = self.player
        if not p.alive:
            return
        if p.vehicle is not None:
            # Exit vehicle beside driver door
            car = p.vehicle
            c, s = math.cos(car.yaw), math.sin(car.yaw)
            ex = car.x - c * 2.15
            ez = car.z + s * 2.15
            ex, ez, _ = self.city.resolve_circle(ex, ez, p.radius)
            p.x, p.y, p.z = ex, 0.0, ez
            p.yaw = car.yaw
            car.driver = None
            p.vehicle = None
            self.sfx.play("door")
            return

        car = self._nearest_car(4.8)
        if car is None:
            self._show_toast("No car nearby — walk up to any car and press [Y]", 1.8)
            return

        # Carjacking an occupied car throws the NPC out & raises Wanted level!
        if car.driver in ("ai", "cop"):
            was_cop = (car.driver == "cop")
            c, s = math.cos(car.yaw), math.sin(car.yaw)
            jx, jz, _ = self.city.resolve_circle(car.x + c * 2.2, car.z - s * 2.2, 0.5)
            ex_driver = NPC(jx, jz, self.rng, is_cop=was_cop)
            ex_driver.ai_state = "chase" if was_cop else ("fight" if ex_driver.brave else "flee")
            ex_driver.ai_timer = 12.0
            self.ai.npcs.append(ex_driver)
            p.add_heat(1.2 if was_cop else 0.7)
            self._show_toast(f"Hijacked {car.name}!", 1.8)
        else:
            self._show_toast(f"Driving {car.name}", 1.5)

        car.driver = "player"
        car.siren_on = car.is_police
        p.vehicle = car
        p.x, p.z = car.x, car.z
        self.sfx.play("door")

    def _perform_attack(self, driveby: bool = False):
        p = self.player
        if not p.alive or p.attack_cd > 0.0:
            return

        w = p.current_weapon()
        if driveby:
            # Drive-by always uses pistol/SMG if available
            w_idx = p.weapon_idx if p.weapon_idx > 0 else 1
            w = WEAPONS[w_idx]
        else:
            w_idx = p.weapon_idx

        if w["type"] == "melee":
            p.attack_cd = w["cooldown"]
            p.punch_timer = 0.24
            p.punch_side = -p.punch_side
            p.combo_step = (p.combo_step + 1) % 3
            dmg = w["damage"] + (10 if p.combo_step == 0 else 0)
            self.sfx.play("punch")

            # Hit NPCs in a generous forward melee cone
            fx, fz = math.sin(p.yaw), math.cos(p.yaw)
            hit_any = False
            for n in self.ai.npcs:
                if not n.alive:
                    continue
                dx, dz = n.x - p.x, n.z - p.z
                d = math.hypot(dx, dz)
                if d <= w["range"]:
                    dot = (dx * fx + dz * fz) / max(0.01, d)
                    if dot > 0.25 or d < 1.1:
                        self.ai.damage_npc(n, dmg, p, from_player=True)
                        # Knockback impulse
                        n.x += fx * 0.55
                        n.z += fz * 0.55
                        hit_any = True
            # Also let punches dent cars!
            if not hit_any:
                for car in self.ai.cars:
                    if not car.destroyed and math.hypot(car.x - p.x, car.z - p.z) < 2.8:
                        car.hp -= 12.0
                        self.ai.spawn_sparks(car.x, 0.9, car.z, (1.0, 0.85, 0.3), count=4)
                        break
            return

        # Firearm (Pistol / SMG / Shotgun)
        if p.ammo[w_idx] <= 0:
            self._show_toast("Out of ammo! Switched to Fists.", 1.5)
            p.weapon_idx = 0
            return

        p.ammo[w_idx] -= 1
        p.attack_cd = w["cooldown"]
        p.shoot_timer = 0.11
        self.sfx.play(w["id"])
        self.ai.alert_gunshot(p.x, p.z)

        base_yaw = p.vehicle.yaw + (math.pi * 0.5) if driveby and p.vehicle else p.yaw
        ox = p.x + math.sin(base_yaw) * 0.75
        oz = p.z + math.cos(base_yaw) * 0.75

        for _ in range(w["pellets"]):
            syaw = base_yaw + self.rng.uniform(-w["spread"], w["spread"])
            dx, dz = math.sin(syaw), math.cos(syaw)
            wall_d = self.city.raycast_buildings(ox, oz, dx, dz, w["range"])

            hit_d = wall_d
            hit_npc = None
            hit_car = None

            # Check NPCs along ray
            for n in self.ai.npcs:
                if not n.alive:
                    continue
                rx, rz = n.x - ox, n.z - oz
                proj = rx * dx + rz * dz
                if 0.0 < proj < hit_d:
                    perp = abs(rx * dz - rz * dx)
                    if perp < 0.78:
                        hit_d = proj
                        hit_npc = n
                        hit_car = None

            # Check Vehicles along ray
            for car in self.ai.cars:
                if car is p.vehicle or car.destroyed:
                    continue
                rx, rz = car.x - ox, car.z - oz
                proj = rx * dx + rz * dz
                if 0.0 < proj < hit_d:
                    perp = abs(rx * dz - rz * dx)
                    if perp < 1.55:
                        hit_d = proj
                        hit_car = car
                        hit_npc = None

            self.ai.tracers.append(Tracer(ox, 1.24, oz, syaw, hit_d))

            if hit_npc is not None:
                self.ai.damage_npc(hit_npc, w["damage"], p, from_player=True)
            elif hit_car is not None:
                hit_car.hp -= w["damage"] * 0.8
                ix, iz = ox + dx * hit_d, oz + dz * hit_d
                self.ai.spawn_sparks(ix, 0.9, iz, (1.0, 0.82, 0.25), count=4, spd=4.5)
                if hit_car.hp <= 0.0 and not hit_car.destroyed:
                    hit_car.destroyed = True
                    hit_car.driver = None
                    self.ai.spawn_explosion(hit_car.x, hit_car.z, p)
                    p.add_heat(1.4)
            elif hit_d < w["range"]:
                ix, iz = ox + dx * hit_d, oz + dz * hit_d
                self.ai.spawn_sparks(ix, 1.2, iz, (0.95, 0.90, 0.65), count=3, spd=3.0)

    def _find_lock_target(self):
        p = self.player
        best = None
        best_score = 34.0
        cfx, cfz = math.sin(self.cam_yaw), math.cos(self.cam_yaw)
        for n in self.ai.npcs:
            if not n.alive:
                continue
            dx, dz = n.x - p.x, n.z - p.z
            d = math.hypot(dx, dz)
            if d > 32.0:
                continue
            dot = (dx * cfx + dz * cfz) / max(0.01, d)
            if dot < 0.20:
                continue
            # Prioritize cops & hostile fighters!
            bonus = -10.0 if (n.is_cop or n.ai_state == "fight") else 0.0
            score = d + bonus
            if score < best_score:
                best_score = score
                best = n
        return best

    def _handle_button_down(self, btn: int):
        self.btn_held[btn] = True

        # Instant exit combo: MENU(F) + START
        if (self.btn_held.get(BTN_F) and btn == BTN_START) or (self.btn_held.get(BTN_START) and btn == BTN_F):
            self.running = False
            return

        if self.paused:
            if btn in (BTN_B, BTN_START):
                self.paused = False
            elif btn == BTN_A:
                self._activate_pause_item()
            return

        if btn == BTN_START:
            self.paused = True
            self.pause_sel = 0
            return
        if btn == BTN_SELECT:
            self.cam_mode = (self.cam_mode + 1) % len(self.CAM_MODES)
            self._show_toast(["Camera: Close", "Camera: Normal", "Camera: Far"][self.cam_mode], 1.2)
            return
        if btn == BTN_Y:
            self._toggle_vehicle()
            return

        p = self.player
        if p.vehicle is not None:
            if btn == BTN_X:
                self.sfx.play("horn", min_gap=0.25)
            elif btn == BTN_R1:
                self._perform_attack(driveby=True)
            return

        # On-foot buttons
        if btn == BTN_B and p.alive and p.y <= 0.01:
            p.vy = 6.8
        elif btn in (BTN_X, BTN_R2):
            self._perform_attack(driveby=False)
        elif btn == BTN_L1:
            p.weapon_idx = (p.weapon_idx - 1) % len(WEAPONS)
            self._show_toast(f"Weapon: {p.current_weapon()['name']}", 1.2)
        elif btn == BTN_R1:
            p.weapon_idx = (p.weapon_idx + 1) % len(WEAPONS)
            self._show_toast(f"Weapon: {p.current_weapon()['name']}", 1.2)

    def _activate_pause_item(self):
        if self.pause_sel == 0:
            self.paused = False
        elif self.pause_sel == 1:
            self.time_idx = (self.time_idx + 1) % len(TIME_PRESETS)
            self._show_toast(f"Time: {TIME_PRESETS[self.time_idx]['name']}", 1.6)
        elif self.pause_sel == 2:
            self.player.wanted = 0
            self.player.wanted_heat = 0.0
            self.paused = False
            self._show_toast("CHEAT: Wanted Level Cleared!", 2.0)
        elif self.pause_sel == 3:
            self.player.hp = self.player.max_hp
            self.player.armor = 100.0
            self.player.ammo = [0, 250, 500, 99]
            self.player.cash += 500
            self.paused = False
            self._show_toast("CHEAT: Full Health, Armor, Ammo & +$500!", 2.2)
        elif self.pause_sel == 4:
            self._respawn_player()
            self.paused = False
        elif self.pause_sel == 5:
            self.running = False

    def _poll_inputs(self) -> tuple[float, float, float, float]:
        ev = SDL_Event()
        while sdl.SDL_PollEvent(ctypes.byref(ev)):
            etype = int.from_bytes(ev.raw[0:4], "little")
            if etype == 0x100:
                self.running = False
            elif etype == 0x603:  # JOYBUTTONDOWN
                self._handle_button_down(int(ev.raw[12]))
            elif etype == 0x604:  # JOYBUTTONUP
                self.btn_held[int(ev.raw[12])] = False

        lx = ly = rx = ry = 0.0
        if self.joy:
            hat = sdl.SDL_JoystickGetHat(self.joy, 0)
            dx = -1 if (hat & 8) else (1 if (hat & 2) else 0)
            dy = -1 if (hat & 1) else (1 if (hat & 4) else 0)
            if self.paused:
                if dy != 0 and (dx, dy) != self.dpad_prev:
                    self.pause_sel = (self.pause_sel + dy) % 6
                self.dpad_prev = (dx, dy)
                return 0.0, 0.0, 0.0, 0.0
            self.dpad_prev = (dx, dy)

            if self.num_axes >= 2:
                ax0 = sdl.SDL_JoystickGetAxis(self.joy, 0) / 32767.0
                ax1 = sdl.SDL_JoystickGetAxis(self.joy, 1) / 32767.0
                if abs(ax0) > 0.16:
                    lx = ax0
                if abs(ax1) > 0.16:
                    ly = ax1
            if self.num_axes >= 4:
                ax2 = sdl.SDL_JoystickGetAxis(self.joy, 2) / 32767.0
                ax3 = sdl.SDL_JoystickGetAxis(self.joy, 3) / 32767.0
                if abs(ax2) > 0.18:
                    rx = ax2
                if abs(ax3) > 0.18:
                    ry = ax3
            if lx == 0.0 and dx != 0:
                lx = float(dx)
            if ly == 0.0 and dy != 0:
                ly = float(dy)
        return lx, ly, rx, ry

    def _update_player(self, dt: float, lx: float, ly: float, rx: float, ry: float):
        p = self.player
        p.attack_cd = max(0.0, p.attack_cd - dt)
        p.punch_timer = max(0.0, p.punch_timer - dt)
        p.shoot_timer = max(0.0, p.shoot_timer - dt)
        p.hit_flash = max(0.0, p.hit_flash - dt)

        if not p.alive:
            p.wasted_timer -= dt
            if p.wasted_timer <= 0.0:
                self._respawn_player()
            return

        # Right stick smoothly orbits 3D camera!
        if abs(rx) > 0.01:
            self.cam_yaw -= rx * 2.5 * dt
        if abs(ry) > 0.01:
            self.cam_pitch = max(-0.08, min(0.68, self.cam_pitch + ry * 1.4 * dt))

        # Auto-fire SMG when holding X or R2
        if p.vehicle is None and (self.btn_held.get(BTN_X) or self.btn_held.get(BTN_R2)):
            if p.current_weapon()["id"] == "smg" and p.attack_cd <= 0.0:
                self._perform_attack(driveby=False)

        if p.vehicle is not None:
            # ── Arcade 3D Vehicle Driving Physics ──────────────────────────
            car = p.vehicle
            gas = 1.0 if (self.btn_held.get(BTN_R2) or self.btn_held.get(BTN_A)) else 0.0
            brk = 1.0 if (self.btn_held.get(BTN_L2) or self.btn_held.get(BTN_B)) else 0.0
            drift = 1.45 if self.btn_held.get(BTN_X) else 1.0

            if gas > 0.0:
                car.speed = min(car.max_speed, car.speed + car.accel * dt)
            elif brk > 0.0:
                if car.speed > 1.0:
                    car.speed = max(0.0, car.speed - car.accel * 1.9 * dt)
                else:
                    car.speed = max(-10.0, car.speed - car.accel * 0.85 * dt)
            else:
                car.speed *= max(0.0, 1.0 - dt * 1.9)

            # Speed-sensitive steering (left stick / D-Pad X)
            if abs(car.speed) > 0.4 and abs(lx) > 0.05:
                steer_dir = 1.0 if car.speed >= 0 else -1.0
                turn_factor = min(1.0, abs(car.speed) / 8.0)
                car.yaw -= lx * car.turn_rate * drift * turn_factor * steer_dir * dt

            car.x += math.sin(car.yaw) * car.speed * dt
            car.z += math.cos(car.yaw) * car.speed * dt
            car.x, car.z, hit = self.city.resolve_circle(car.x, car.z, car.radius)
            if hit:
                if abs(car.speed) > 10.0:
                    car.hp -= abs(car.speed) * 0.7
                    self.ai.spawn_sparks(car.x, 0.8, car.z, (1.0, 0.8, 0.25), count=5)
                car.speed *= -0.32

            p.x, p.y, p.z = car.x, 0.0, car.z
            p.yaw = car.yaw
            # Smoothly align follow camera behind moving car when right stick is idle
            if abs(rx) < 0.05 and abs(car.speed) > 2.0:
                self.cam_yaw += angle_diff(car.yaw, self.cam_yaw) * min(1.0, dt * 3.8)
            return

        # ── On-Foot Third-Person Character Movement ────────────────────────
        aiming = bool(self.btn_held.get(BTN_L2))
        self.locked_target = self._find_lock_target() if aiming else None

        sprint = bool(self.btn_held.get(BTN_A)) and not aiming
        move_max = 8.4 if sprint else (4.2 if aiming else 5.2)

        mag = math.hypot(lx, ly)
        if mag > 0.05:
            # Camera-relative forward (sin(cam_yaw), cos(cam_yaw)) and right (-cos(cam_yaw), sin(cam_yaw))
            # Stick up is ly < 0 -> forward
            fwd = -ly
            rgt = lx
            mx = math.sin(self.cam_yaw) * fwd - math.cos(self.cam_yaw) * rgt
            mz = math.cos(self.cam_yaw) * fwd + math.sin(self.cam_yaw) * rgt
            ml = math.hypot(mx, mz) or 1.0
            mx /= ml; mz /= ml
            spd = move_max * min(1.0, mag)
            p.x += mx * spd * dt
            p.z += mz * spd * dt
            p.speed = spd
            p.walk_phase += dt * spd * 2.1
            if not aiming:
                target_yaw = math.atan2(mx, mz)
                p.yaw += angle_diff(target_yaw, p.yaw) * min(1.0, dt * 12.0)
        else:
            p.speed = 0.0

        # Lock-on / Aim orientation
        if aiming:
            if self.locked_target is not None:
                tyaw = math.atan2(self.locked_target.x - p.x, self.locked_target.z - p.z)
                p.yaw += angle_diff(tyaw, p.yaw) * min(1.0, dt * 16.0)
            else:
                p.yaw += angle_diff(self.cam_yaw, p.yaw) * min(1.0, dt * 14.0)

        # Jump / gravity
        if p.y > 0.0 or p.vy > 0.0:
            p.y += p.vy * dt
            p.vy -= 21.0 * dt
            if p.y <= 0.0:
                p.y = 0.0
                p.vy = 0.0

        p.x, p.z, _ = self.city.resolve_circle(p.x, p.z, p.radius)

    def _update_camera(self, dt: float):
        p = self.player
        aiming = bool(self.btn_held.get(BTN_L2)) and p.vehicle is None
        if p.vehicle is not None:
            dist, height = self.CAM_MODES[self.cam_mode]
            dist += 2.2 + abs(p.vehicle.speed) * 0.08
            height += 0.6
        elif aiming:
            dist, height = 3.6, 2.0
        else:
            dist, height = self.CAM_MODES[self.cam_mode]

        # Pull camera closer if a skyscraper sits between player and camera!
        back_x = -math.sin(self.cam_yaw) * math.cos(self.cam_pitch)
        back_z = -math.cos(self.cam_yaw) * math.cos(self.cam_pitch)
        wall_d = self.city.raycast_buildings(p.x, p.z, back_x, back_z, dist)
        safe_d = max(1.8, wall_d - 0.6)

        tx = p.x + back_x * safe_d
        ty = p.y + height + math.sin(self.cam_pitch) * safe_d * 0.85
        tz = p.z + back_z * safe_d

        lerp = min(1.0, dt * 11.0)
        self.cam_x += (tx - self.cam_x) * lerp
        self.cam_y += (ty - self.cam_y) * lerp
        self.cam_z += (tz - self.cam_z) * lerp

        look_y = p.y + (1.45 if p.vehicle is None else 1.25)
        mat4_look_at(self.cam_x, self.cam_y, self.cam_z, p.x, look_y, p.z, self.m_view)
        mat4_mul(self.m_proj, self.m_view, self.m_vp)

    def _render_frame(self, t: float):
        preset = TIME_PRESETS[self.time_idx]
        self.gl.begin_3d(self.m_vp, (self.cam_x, self.cam_y, self.cam_z), preset)

        # 1. Entire 3D open-world city in 1 single VBO draw call!
        self.gl.draw_city()

        # 2. Drivable cars & traffic (cull beyond fog distance)
        px, pz = self.player.x, self.player.z
        for car in self.ai.cars:
            if abs(car.x - px) < 130.0 and abs(car.z - pz) < 130.0:
                car.draw(self.gl, t)

        # 3. Animated NPCs & Cops
        for npc in self.ai.npcs:
            if abs(npc.x - px) < 95.0 and abs(npc.z - pz) < 95.0:
                npc.draw(self.gl)

        # 4. Player character
        self.player.draw(self.gl)

        # 5. Spinning Pickups (Cash / Health / Armor / Ammo)
        for pk in self.ai.pickups:
            if abs(pk.x - px) < 80.0 and abs(pk.z - pz) < 80.0:
                py = 0.65 + 0.16 * math.sin(t * 4.0 + pk.x)
                if pk.kind == "cash":
                    self.gl.draw_box(pk.x, py, pk.z, t * 2.5, 0.55, 0.30, 0.25, 0.20, 0.92, 0.40)
                elif pk.kind == "health":
                    self.gl.draw_box(pk.x, py, pk.z, t * 2.0, 0.52, 0.52, 0.52, 0.95, 0.20, 0.25)
                elif pk.kind == "armor":
                    self.gl.draw_box(pk.x, py, pk.z, t * 2.0, 0.52, 0.52, 0.52, 0.20, 0.78, 0.96)
                else:
                    self.gl.draw_box(pk.x, py, pk.z, t * 2.0, 0.50, 0.42, 0.42, 0.98, 0.76, 0.22)

        # 6. Glowing Bullet Tracers & Particles
        for tr in self.ai.tracers:
            mid = tr.length * 0.5
            mx = tr.x + math.sin(tr.yaw) * mid
            mz = tr.z + math.cos(tr.yaw) * mid
            self.gl.draw_box(mx, tr.y, mz, tr.yaw, 0.08, 0.08, tr.length, *tr.col)

        for pt in self.ai.particles:
            sc = pt.size * max(0.2, pt.life / pt.max_life)
            self.gl.draw_box(pt.x, pt.y, pt.z, 0.0, sc, sc, sc, *pt.col)

        # 7. Crisp 2D GTA HUD & Live Minimap
        hud_state = {
            "fps": self.fps,
            "cam_yaw": self.cam_yaw,
            "aiming": bool(self.btn_held.get(BTN_L2)),
            "locked_target": self.locked_target,
            "near_car": self._nearest_car(4.8) if self.player.vehicle is None else None,
            "toast": self.toast,
            "toast_until": self.toast_until,
            "paused": self.paused,
            "pause_sel": self.pause_sel,
            "time_idx": self.time_idx,
        }
        self.hud.draw(self.gl, self.player, self.city, self.ai, hud_state, t)
        self.gl.swap()

    def run(self):
        def _stop(_s, _f):
            self.running = False

        signal.signal(signal.SIGTERM, _stop)
        signal.signal(signal.SIGINT, _stop)

        t0 = time.time()
        last_t = t0

        try:
            while self.running:
                now = time.time()
                dt = max(0.004, min(0.05, now - last_t))
                last_t = now
                self.fps += ((1.0 / dt) - self.fps) * 0.08

                lx, ly, rx, ry = self._poll_inputs()
                if not self.running:
                    break

                if not self.paused:
                    self._update_player(dt, lx, ly, rx, ry)
                    self.ai.update(dt, self.player)
                self._update_camera(dt)
                self._render_frame(now - t0)
        finally:
            self.sfx.cleanup()
            if self.joy:
                sdl.SDL_JoystickClose(self.joy)
            self.gl.shutdown()


def main():
    GTA3DGame().run()


if __name__ == "__main__":
    main()
