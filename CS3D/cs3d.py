#!/usr/bin/env python3
"""Counter-Strike 3D (CS 3D) — 5v5 Tactical First-Person Shooter with Smart Bots for Anbernic RG35XX H."""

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

from cs_core.bot_ai import BotAI
from cs_core.constants import (
    BOT_NAMES_CT,
    BOT_NAMES_T,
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
    BUY_ITEMS,
    DIFFICULTIES,
    SCREEN_H,
    SCREEN_W,
    TEAM_CT,
    TEAM_T,
    WEAPONS,
)
from cs_core.dust_map import DustMap
from cs_core.entities import BombC4, Grenade, Particle, Soldier, Tracer, ViewmodelRenderer
from cs_core.gl_engine import FPSRenderer, SDL_Event, sdl
from cs_core.hud import CsHud
from cs_core.math3d import Mat4, angle_diff, mat4_fps_view, mat4_mul, mat4_perspective
from cs_core.sfx import CsSfx


class CS3DGame:
    """5v5 Counter-Strike 3D Match & Round Coordinator."""

    ROUND_TIME = 105.0
    FREEZE_TIME = 3.0
    WIN_ROUNDS = 8

    def __init__(self):
        self.gl = FPSRenderer()
        self.joy = sdl.SDL_JoystickOpen(0) if sdl.SDL_NumJoysticks() > 0 else None
        self.num_axes = sdl.SDL_JoystickNumAxes(self.joy) if self.joy else 0

        self.map = DustMap()
        self.gl.upload_map_mesh(self.map.verts)

        self.sfx = CsSfx()
        self.hud = CsHud()
        self.rng = random.Random(2026)
        self.ai = BotAI(self.map, self.rng)

        # Matrices (zero per-frame allocations)
        self.m_proj = Mat4()
        self.m_proj_scope = Mat4()
        self.m_proj_vm = Mat4()
        self.m_view = Mat4()
        self.m_vp = Mat4()
        aspect = SCREEN_W / float(SCREEN_H)
        mat4_perspective(68.0, aspect, 0.14, 115.0, self.m_proj)
        mat4_perspective(22.0, aspect, 0.14, 115.0, self.m_proj_scope)
        mat4_perspective(64.0, aspect, 0.05, 10.0, self.m_proj_vm)

        # Match & Round state
        self.player_team = TEAM_CT
        self.diff_idx = 1  # Normal
        self.score_ct = 0
        self.score_t = 0
        self.soldiers: list[Soldier] = []
        self.human: Soldier = None
        self.spectate_target: Soldier = None

        self.bomb = BombC4()
        self.grenades: list[Grenade] = []
        self.tracers: list[Tracer] = []
        self.particles: list[Particle] = []
        self.killfeed: list[dict] = []

        self.running = True
        self.paused = False
        self.pause_sel = 0
        self.buy_open = False
        self.buy_sel = 0

        self.round_timer = self.ROUND_TIME
        self.freeze_timer = self.FREEZE_TIME
        self.round_over_timer = 0.0
        self.banner = ""
        self.banner_col = (255, 225, 110)
        self.banner_until = 0.0
        self.hitmarker_until = 0.0
        self.hitmarker_hs = False
        self.c4_action_prog = 0.0
        self.c4_action_label = ""
        self.prompt_text = ""

        self.btn_held: dict[int, bool] = {}
        self.dpad_prev = (0, 0)
        self._start_match()

    def _show_banner(self, text: str, col=(255, 225, 110), dur: float = 2.6):
        self.banner = text
        self.banner_col = col
        self.banner_until = time.time() + dur

    def _start_match(self):
        self.score_ct = 0
        self.score_t = 0
        self.killfeed.clear()
        self.soldiers.clear()

        # Build 5 CT + 5 T roster (human + 4 allied bots vs 5 enemy bots)
        self.human = Soldier("YOU", self.player_team, is_human=True)
        self.human.cash = 3200  # Start with enough cash so player can buy AK/M4 right away if they want!
        self.soldiers.append(self.human)

        ct_needed = 4 if self.player_team == TEAM_CT else 5
        t_needed = 4 if self.player_team == TEAM_T else 5
        for i in range(ct_needed):
            b = Soldier(BOT_NAMES_CT[i], TEAM_CT, is_human=False)
            b.cash = 2400
            self.soldiers.append(b)
        for i in range(t_needed):
            b = Soldier(BOT_NAMES_T[i], TEAM_T, is_human=False)
            b.cash = 2400
            self.soldiers.append(b)

        self._start_round(fresh_match=True)

    def _start_round(self, fresh_match: bool = False):
        self.bomb.reset()
        self.grenades.clear()
        self.tracers.clear()
        self.particles.clear()
        self.round_timer = self.ROUND_TIME
        self.freeze_timer = self.FREEZE_TIME
        self.round_over_timer = 0.0
        self.spectate_target = self.human

        ct_idx = t_idx = 0
        t_soldiers = []
        for s in self.soldiers:
            keep = (not fresh_match) and s.alive
            if s.team == TEAM_CT:
                sx, sz = self.map.ct_spawns[ct_idx % len(self.map.ct_spawns)]
                s.reset_for_round(sx, sz, math.pi, keep_gear=keep)
                ct_idx += 1
            else:
                sx, sz = self.map.t_spawns[t_idx % len(self.map.t_spawns)]
                s.reset_for_round(sx, sz, 0.0, keep_gear=keep)
                t_soldiers.append(s)
                t_idx += 1
            if not s.is_human:
                self.ai.buy_for_bot(s)

        # Give C4 to one Terrorist (prefer a bot if player is T? No, give player C4 50% of time!)
        if t_soldiers:
            carrier = self.human if (self.human.team == TEAM_T and self.rng.random() < 0.6) else self.rng.choice(t_soldiers)
            carrier.has_c4 = True

        self.ai.assign_round_roles(self.soldiers)
        self._show_banner(
            f"ROUND {self.score_ct + self.score_t + 1}  •  PRESS [SELECT] TO BUY WEAPONS",
            (255, 225, 110), 2.8,
        )

    def _end_round(self, winner: str, reason: str):
        if self.round_over_timer > 0.0:
            return
        if winner == TEAM_CT:
            self.score_ct += 1
            col = (110, 200, 255)
            title = f"COUNTER-TERRORISTS WIN!  ({reason})"
        else:
            self.score_t += 1
            col = (255, 185, 85)
            title = f"TERRORISTS WIN!  ({reason})"

        # CS:GO round economy rewards
        for s in self.soldiers:
            s.cash = min(16000, s.cash + (3250 if s.team == winner else 1900))

        self.round_over_timer = 3.8
        self._show_banner(title, col, 3.6)

        if self.score_ct >= self.WIN_ROUNDS or self.score_t >= self.WIN_ROUNDS:
            self._show_banner(f"MATCH OVER!  {winner} WINS {self.score_ct}-{self.score_t}", col, 4.2)

    def _spawn_sparks(self, x: float, y: float, z: float, col: tuple, count: int = 5, spd: float = 4.2):
        for _ in range(count):
            a = self.rng.uniform(0.0, math.tau)
            v = self.rng.uniform(0.8, spd)
            self.particles.append(Particle(
                x, y, z, math.cos(a) * v, self.rng.uniform(1.2, spd * 0.8), math.sin(a) * v,
                size=self.rng.uniform(0.08, 0.16), life=self.rng.uniform(0.20, 0.45), col=col,
            ))

    def _fire_weapon(self, shooter: Soldier, aim_err: float = 0.0):
        if not shooter.alive or shooter.fire_cd > 0.0 or shooter.reload_timer > 0.0:
            return
        wid = shooter.current_weapon_id()
        w = WEAPONS[wid]

        # Throw HE Grenade!
        if wid == "hegrenade":
            if shooter.mag.get("hegrenade", 0) <= 0:
                return
            shooter.mag["hegrenade"] = 0
            shooter.slots[3] = None
            shooter.cycle_slot(-1)
            cp, sp = math.cos(shooter.pitch), math.sin(shooter.pitch)
            dx = math.sin(shooter.yaw) * cp
            dy = sp + 0.24
            dz = math.cos(shooter.yaw) * cp
            spd = 17.5
            self.grenades.append(Grenade(
                shooter.x + dx * 0.6, shooter.y + shooter.eye_height(), shooter.z + dz * 0.6,
                dx * spd, dy * spd, dz * spd, shooter,
            ))
            self.sfx.play("knife")
            return

        # Check ammo
        if w["mag"] > 0:
            if shooter.mag.get(wid, 0) <= 0:
                if shooter.start_reload() and shooter.is_human:
                    self.sfx.play("reload")
                return
            shooter.mag[wid] -= 1

        shooter.fire_cd = 60.0 / float(w["rpm"])
        shooter.shoot_flash = 0.065
        shooter.recoil_kick = min(1.0, shooter.recoil_kick + (0.65 if wid == "awp" else 0.34))
        if shooter.is_human and w["recoil"] > 0.0:
            shooter.pitch = min(1.25, shooter.pitch + w["recoil"] * (0.55 if shooter.crouching else 1.0))

        # Play weapon SFX (louder / always for player or nearby bots)
        if shooter.is_human or math.hypot(shooter.x - self.human.x, shooter.z - self.human.z) < 42.0:
            self.sfx.play(w["sfx"])

        ox = shooter.x
        oy = shooter.y + shooter.eye_height()
        oz = shooter.z

        # Calculate spread (reduced when crouching or scoped!)
        base_spread = w["spread"]
        if shooter.crouching:
            base_spread *= 0.62
        if shooter.scoped:
            base_spread *= 0.15
        move_pen = min(0.05, shooter.speed * 0.0055)
        tot_spread = base_spread + move_pen + aim_err

        for _ in range(w["pellets"]):
            syaw = shooter.yaw + self.rng.uniform(-tot_spread, tot_spread)
            spitch = shooter.pitch + self.rng.uniform(-tot_spread * 0.7, tot_spread * 0.7)
            cp, sp = math.cos(spitch), math.sin(spitch)
            dx, dy, dz = math.sin(syaw) * cp, sp, math.cos(syaw) * cp

            wall_d = self.map.raycast_walls(ox, oy, oz, dx, dy, dz, w["range"])
            hit_d = wall_d
            hit_victim = None
            hit_hs = False

            for target in self.soldiers:
                if not target.alive or target is shooter or target.team == shooter.team:
                    continue
                td, is_hs = target.ray_hit(ox, oy, oz, dx, dy, dz, hit_d)
                if td is not None and td < hit_d:
                    hit_d = td
                    hit_victim = target
                    hit_hs = is_hs

            # Bullet tracer streak
            if wid != "knife" and hit_d > 1.2:
                tcol = (1.0, 0.94, 0.45) if shooter.is_human else (1.0, 0.72, 0.35)
                self.tracers.append(Tracer(ox + dx * 0.6, oy - 0.06 + dy * 0.6, oz + dz * 0.6, syaw, spitch, hit_d - 0.6, tcol))

            if hit_victim is not None:
                dmg = w["damage"] * (w["head_mult"] if hit_hs else 1.0)
                killed = hit_victim.take_damage(dmg, headshot=hit_hs)
                ix, iy, iz = ox + dx * hit_d, oy + dy * hit_d, oz + dz * hit_d
                self._spawn_sparks(ix, iy, iz, (1.0, 0.85, 0.2) if hit_hs else (0.86, 0.10, 0.12), count=6 if hit_hs else 4)
                if shooter.is_human:
                    self.hitmarker_until = time.time() + (0.28 if hit_hs else 0.16)
                    self.hitmarker_hs = hit_hs
                    self.sfx.play("headshot" if hit_hs else "hit")
                if killed:
                    shooter.kills += 1
                    shooter.cash = min(16000, shooter.cash + 300)
                    # Drop C4 transfer to nearest alive T teammate if carrier died
                    if hit_victim.has_c4 and not self.bomb.planted:
                        hit_victim.has_c4 = False
                        alive_ts = [s for s in self.soldiers if s.alive and s.team == TEAM_T]
                        if alive_ts:
                            alive_ts[0].has_c4 = True
                    self.killfeed.append({
                        "killer": shooter.name,
                        "victim": hit_victim.name,
                        "weapon": w["name"],
                        "hs": hit_hs,
                        "ts": time.time(),
                    })
                    if hit_victim is self.human:
                        self._pick_spectate_target()
            elif wid != "knife" and hit_d < w["range"]:
                ix, iy, iz = ox + dx * hit_d, oy + dy * hit_d, oz + dz * hit_d
                self._spawn_sparks(ix, iy, iz, (0.90, 0.84, 0.62), count=3, spd=2.8)

        # Auto-reload when mag runs dry
        if w["mag"] > 0 and shooter.mag.get(wid, 0) == 0 and shooter.reserve.get(wid, 0) > 0:
            shooter.start_reload()
            if shooter.is_human:
                self.sfx.play("reload")

    def _step_plant_c4(self, carrier: Soldier, site: str, dt: float):
        if self.bomb.planted or not carrier.has_c4:
            return
        self.bomb.plant_progress += dt / 2.4
        if carrier.is_human:
            self.c4_action_prog = self.bomb.plant_progress
            self.c4_action_label = f"PLANTING C4 AT SITE {site}..."
        if self.bomb.plant_progress >= 1.0:
            self.bomb.plant_progress = 0.0
            carrier.has_c4 = False
            self.bomb.plant(carrier.x, carrier.z, site)
            self.sfx.play("c4_beep")
            self._show_banner(f"BOMB HAS BEEN PLANTED AT SITE {site}!", (255, 95, 85), 3.0)

    def _step_defuse_c4(self, defuser: Soldier, dt: float):
        if not self.bomb.planted or self.bomb.defused or self.bomb.exploded:
            return
        dur = 2.5 if defuser.has_defuse_kit else 4.8
        self.bomb.defuse_progress += dt / dur
        if defuser.is_human:
            self.c4_action_prog = self.bomb.defuse_progress
            self.c4_action_label = "DEFUSING C4 (KIT)..." if defuser.has_defuse_kit else "DEFUSING C4..."
        if self.bomb.defuse_progress >= 1.0:
            self.bomb.defuse_progress = 0.0
            self.bomb.defused = True
            self.sfx.play("buy")
            self._end_round(TEAM_CT, "BOMB DEFUSED")

    def _pick_spectate_target(self, step: int = 1):
        mates = [s for s in self.soldiers if s.alive and s.team == self.human.team]
        if not mates:
            mates = [s for s in self.soldiers if s.alive]
        if not mates:
            self.spectate_target = self.human
            return
        if self.spectate_target in mates:
            i = mates.index(self.spectate_target)
            self.spectate_target = mates[(i + step) % len(mates)]
        else:
            self.spectate_target = mates[0]

    def _take_over_bot(self):
        """CS:GO signature feature: take control of a living teammate bot when you're dead!"""
        if self.human.alive or self.round_over_timer > 0.0:
            return
        t = self.spectate_target
        if not t or not t.alive or t.team != self.human.team or t.is_human:
            return
        # Swap human control onto this living bot!
        self.human.is_human = False
        t.is_human = True
        t.name = f"YOU ({t.name})"
        self.human = t
        self.spectate_target = t
        self._show_banner(f"TAKING CONTROL OF {t.name}!", (110, 225, 255), 2.0)

    def _buy_item(self, idx: int):
        item_id, name, price, _ = BUY_ITEMS[idx]
        h = self.human
        if h.cash < price:
            self._show_banner("NOT ENOUGH CASH!", (245, 90, 90), 1.4)
            return
        if item_id == "armor":
            h.cash -= price
            h.armor = 100.0
        elif item_id == "defuse":
            if h.team != TEAM_CT:
                self._show_banner("DEFUSE KIT IS CT ONLY!", (245, 170, 80), 1.4)
                return
            h.cash -= price
            h.has_defuse_kit = True
        else:
            h.cash -= price
            h.give_weapon(item_id)
        self.sfx.play("buy")
        self._show_banner(f"PURCHASED {name.upper()}", (95, 235, 140), 1.3)

    def _handle_button_down(self, btn: int):
        self.btn_held[btn] = True

        if (self.btn_held.get(BTN_F) and btn == BTN_START) or (self.btn_held.get(BTN_START) and btn == BTN_F):
            self.running = False
            return

        if self.buy_open:
            if btn in (BTN_B, BTN_SELECT):
                self.buy_open = False
            elif btn == BTN_A:
                self._buy_item(self.buy_sel)
            return

        if self.paused:
            if btn in (BTN_B, BTN_START):
                self.paused = False
            elif btn == BTN_A:
                self._activate_pause()
            return

        if btn == BTN_START:
            self.paused = True
            self.pause_sel = 0
            return

        if btn == BTN_SELECT:
            if self.human.alive:
                self.buy_open = True
                self.buy_sel = 0
            return

        # Spectator controls if player is dead
        if not self.human.alive:
            if btn == BTN_A:
                self._pick_spectate_target(1)
            elif btn == BTN_X:
                self._take_over_bot()
            return

        h = self.human
        if btn == BTN_A and h.y <= 0.01 and self.freeze_timer <= 0.0:
            h.vy = 6.2
        elif btn == BTN_B:
            h.crouching = not h.crouching
        elif btn == BTN_L1:
            h.cycle_slot(-1)
        elif btn == BTN_R1:
            h.cycle_slot(1)
        elif btn == BTN_Y:
            # Tap Y to reload (hold Y at site handles plant/defuse in update loop)
            if h.start_reload():
                self.sfx.play("reload")
        elif btn in (BTN_X, BTN_R2) and self.freeze_timer <= 0.0:
            self._fire_weapon(h)

    def _activate_pause(self):
        if self.pause_sel == 0:
            self.paused = False
        elif self.pause_sel == 1:
            self.paused = False
            if self.human.alive:
                self.buy_open = True
                self.buy_sel = 0
        elif self.pause_sel == 2:
            self.player_team = TEAM_T if self.player_team == TEAM_CT else TEAM_CT
            self.paused = False
            self._start_match()
        elif self.pause_sel == 3:
            self.diff_idx = (self.diff_idx + 1) % len(DIFFICULTIES)
            self._show_banner(f"BOT DIFFICULTY: {DIFFICULTIES[self.diff_idx]['name'].upper()}", (130, 215, 255), 1.6)
        elif self.pause_sel == 4:
            self.paused = False
            self._start_match()
        elif self.pause_sel == 5:
            self.running = False

    def _poll_inputs(self) -> tuple[float, float, float, float]:
        ev = SDL_Event()
        while sdl.SDL_PollEvent(ctypes.byref(ev)):
            etype = int.from_bytes(ev.raw[0:4], "little")
            if etype == 0x100:
                self.running = False
            elif etype == 0x603:
                self._handle_button_down(int(ev.raw[12]))
            elif etype == 0x604:
                self.btn_held[int(ev.raw[12])] = False

        lx = ly = rx = ry = 0.0
        if self.joy:
            hat = sdl.SDL_JoystickGetHat(self.joy, 0)
            dx = -1 if (hat & 8) else (1 if (hat & 2) else 0)
            dy = -1 if (hat & 1) else (1 if (hat & 4) else 0)
            if self.buy_open:
                if dy != 0 and (dx, dy) != self.dpad_prev:
                    self.buy_sel = (self.buy_sel + dy) % len(BUY_ITEMS)
                self.dpad_prev = (dx, dy)
                return 0.0, 0.0, 0.0, 0.0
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
                if abs(ax2) > 0.16:
                    rx = ax2
                if abs(ax3) > 0.16:
                    ry = ax3
            if lx == 0.0 and dx != 0:
                lx = float(dx)
            if ly == 0.0 and dy != 0:
                ly = float(dy)
        return lx, ly, rx, ry

    def _update_game(self, dt: float, lx: float, ly: float, rx: float, ry: float):
        # Round-over countdown
        if self.round_over_timer > 0.0:
            self.round_over_timer -= dt
            if self.round_over_timer <= 0.0:
                if self.score_ct >= self.WIN_ROUNDS or self.score_t >= self.WIN_ROUNDS:
                    self._start_match()
                else:
                    self._start_round(fresh_match=False)
            return

        # Freeze / buy time countdown
        if self.freeze_timer > 0.0:
            self.freeze_timer = max(0.0, self.freeze_timer - dt)

        # Shared soldier timers (fire cooldown, reload, flashes, recoil recovery)
        for s in self.soldiers:
            s.fire_cd = max(0.0, s.fire_cd - dt)
            s.shoot_flash = max(0.0, s.shoot_flash - dt)
            s.hit_flash = max(0.0, s.hit_flash - dt)
            s.recoil_kick = max(0.0, s.recoil_kick - dt * 5.2)
            if s.reload_timer > 0.0:
                s.reload_timer -= dt
                if s.reload_timer <= 0.0:
                    s.reload_timer = 0.0
                    s.finish_reload()

        # ── Human Player Update ────────────────────────────────────────────
        h = self.human
        self.c4_action_prog = 0.0
        self.prompt_text = ""

        if h.alive:
            w = h.current_weapon()
            ads = bool(self.btn_held.get(BTN_L2))
            h.scoped = ads and w["scope"] and h.reload_timer <= 0.0
            sens = 1.05 if h.scoped else (1.55 if ads else 2.45)

            if abs(rx) > 0.01:
                h.yaw -= rx * sens * dt
            if abs(ry) > 0.01:
                h.pitch = max(-1.15, min(1.15, h.pitch - ry * (sens * 0.72) * dt))

            # Subtle handheld aim assist when holding L2 ADS near a visible enemy
            if ads:
                eye_y = h.y + h.eye_height()
                for e in self.soldiers:
                    if not e.alive or e.team == h.team:
                        continue
                    d = math.hypot(e.x - h.x, e.z - h.z)
                    if d < 35.0:
                        tyaw = math.atan2(e.x - h.x, e.z - h.z)
                        if abs(angle_diff(tyaw, h.yaw)) < 0.14:
                            if self.map.has_los(h.x, eye_y, h.z, e.x, e.y + 1.35, e.z):
                                h.yaw += angle_diff(tyaw, h.yaw) * min(1.0, dt * 6.0)
                                break

            if self.freeze_timer <= 0.0:
                # Movement (forward = (sin(yaw), cos(yaw)), right = (-cos(yaw), sin(yaw)))
                spd_base = (3.1 if h.crouching else 5.8) * w["speed_mult"]
                fwd, rgt = -ly, lx
                mag = math.hypot(fwd, rgt)
                if mag > 0.05:
                    mx = math.sin(h.yaw) * fwd - math.cos(h.yaw) * rgt
                    mz = math.cos(h.yaw) * fwd + math.sin(h.yaw) * rgt
                    ml = math.hypot(mx, mz) or 1.0
                    spd = spd_base * min(1.0, mag)
                    h.x += (mx / ml) * spd * dt
                    h.z += (mz / ml) * spd * dt
                    h.speed = spd
                    h.walk_phase += dt * spd * 2.2
                else:
                    h.speed = 0.0

                if h.y > 0.0 or h.vy > 0.0:
                    h.y += h.vy * dt
                    h.vy -= 19.5 * dt
                    if h.y <= 0.0:
                        h.y = 0.0
                        h.vy = 0.0
                h.x, h.z, _ = self.map.resolve_player(h.x, h.y, h.z, h.radius)

                # Full-auto firing while holding R2 or X
                if (self.btn_held.get(BTN_R2) or self.btn_held.get(BTN_X)) and w["auto"]:
                    self._fire_weapon(h)

                # C4 Plant (T at Bombsite) / C4 Defuse (CT near planted C4)
                site = self.map.site_at(h.x, h.z)
                if h.team == TEAM_T and h.has_c4 and not self.bomb.planted and site:
                    self.prompt_text = f"HOLD [Y] TO PLANT C4 AT SITE {site}"
                    if self.btn_held.get(BTN_Y):
                        self._step_plant_c4(h, site, dt)
                    else:
                        self.bomb.plant_progress = 0.0
                elif h.team == TEAM_CT and self.bomb.planted and not self.bomb.defused:
                    if math.hypot(self.bomb.x - h.x, self.bomb.z - h.z) < 2.6:
                        self.prompt_text = "HOLD [Y] TO DEFUSE C4!"
                        if self.btn_held.get(BTN_Y):
                            self._step_defuse_c4(h, dt)
                        else:
                            self.bomb.defuse_progress = 0.0

        # ── Bot AI Updates ─────────────────────────────────────────────────
        if self.freeze_timer <= 0.0:
            for s in self.soldiers:
                if not s.is_human and s.alive:
                    self.ai.update_bot(
                        s, dt, self.soldiers, self.bomb, self.diff_idx,
                        self._fire_weapon, self._step_plant_c4, self._step_defuse_c4,
                    )

        # ── Update C4 Timer & Beeps ────────────────────────────────────────
        if self.bomb.planted and not self.bomb.defused and not self.bomb.exploded:
            self.bomb.timer -= dt
            self.bomb.beep_cd -= dt
            if self.bomb.beep_cd <= 0.0:
                self.sfx.play("c4_beep", min_gap=0.05)
                self.bomb.beep_cd = 0.18 if self.bomb.timer < 5.0 else (0.45 if self.bomb.timer < 12.0 else 0.95)
            if self.bomb.timer <= 0.0:
                self.bomb.exploded = True
                self.sfx.play("explosion")
                self._spawn_sparks(self.bomb.x, 1.0, self.bomb.z, (1.0, 0.55, 0.12), count=28, spd=12.0)
                for s in self.soldiers:
                    if s.alive and math.hypot(s.x - self.bomb.x, s.z - self.bomb.z) < 16.0:
                        s.take_damage(150.0)
                self._end_round(TEAM_T, "TARGET DESTROYED")
        elif self.freeze_timer <= 0.0:
            self.round_timer -= dt
            if self.round_timer <= 0.0:
                self._end_round(TEAM_CT, "TIME EXPIRED")

        # ── Update Bouncing HE Grenades ────────────────────────────────────
        kept_g = []
        for gr in self.grenades:
            gr.fuse -= dt
            gr.vy -= 18.0 * dt
            gr.x += gr.vx * dt
            gr.y += gr.vy * dt
            gr.z += gr.vz * dt
            if gr.y < 0.15:
                gr.y = 0.15
                gr.vy = -gr.vy * 0.45
                gr.vx *= 0.72
                gr.vz *= 0.72
            nx, nz, hit = self.map.resolve_player(gr.x, gr.y, gr.z, 0.25)
            if hit:
                gr.x, gr.z = nx, nz
                gr.vx *= -0.55
                gr.vz *= -0.55
            if gr.fuse <= 0.0:
                self.sfx.play("explosion")
                self._spawn_sparks(gr.x, gr.y + 0.3, gr.z, (1.0, 0.55, 0.15), count=20, spd=9.5)
                for s in self.soldiers:
                    if not s.alive:
                        continue
                    d = math.hypot(s.x - gr.x, s.z - gr.z)
                    if d < 7.5:
                        dmg = 98.0 * (1.0 - d / 7.5)
                        if s.take_damage(dmg):
                            if gr.owner.team != s.team:
                                gr.owner.kills += 1
                                gr.owner.cash = min(16000, gr.owner.cash + 300)
                            self.killfeed.append({
                                "killer": gr.owner.name, "victim": s.name,
                                "weapon": "HE GRENADE", "hs": False, "ts": time.time(),
                            })
                            if s is self.human:
                                self._pick_spectate_target()
            else:
                kept_g.append(gr)
        self.grenades = kept_g

        # ── Check Team Elimination Win Condition ───────────────────────────
        ct_alive = sum(1 for s in self.soldiers if s.alive and s.team == TEAM_CT)
        t_alive = sum(1 for s in self.soldiers if s.alive and s.team == TEAM_T)
        if ct_alive == 0:
            self._end_round(TEAM_T, "CT ELIMINATED")
        elif t_alive == 0 and not self.bomb.planted:
            self._end_round(TEAM_CT, "T ELIMINATED")

        # ── Update FX ──────────────────────────────────────────────────────
        for tr in self.tracers:
            tr.life -= dt
        self.tracers = [tr for tr in self.tracers if tr.life > 0.0]
        for pt in self.particles:
            pt.life -= dt
            pt.vy -= pt.gravity * dt
            pt.x += pt.vx * dt
            pt.y = max(0.05, pt.y + pt.vy * dt)
            pt.z += pt.vz * dt
        self.particles = [pt for pt in self.particles if pt.life > 0.0]

    def _render_frame(self, t: float):
        viewer = self.human if self.human.alive else (self.spectate_target or self.human)
        if not viewer.alive:
            self._pick_spectate_target(0)
            viewer = self.spectate_target or self.human

        ex, ey, ez = viewer.x, viewer.y + viewer.eye_height(), viewer.z
        proj = self.m_proj_scope if viewer.scoped else self.m_proj
        mat4_fps_view(ex, ey, ez, viewer.yaw, viewer.pitch, self.m_view)
        mat4_mul(proj, self.m_view, self.m_vp)

        # 1. 3D World Pass
        self.gl.begin_3d(self.m_vp, (ex, ey, ez))
        self.gl.draw_map()
        self.bomb.draw_3d(self.gl, t)

        for s in self.soldiers:
            if s is viewer and viewer.alive:
                continue
            s.draw_3d(self.gl)

        for gr in self.grenades:
            self.gl.draw_box(gr.x, gr.y, gr.z, t * 8.0, 0.22, 0.26, 0.22, 0.26, 0.44, 0.22)

        for tr in self.tracers:
            mid = tr.length * 0.5
            cp, sp = math.cos(tr.pitch), math.sin(tr.pitch)
            mx = tr.x + math.sin(tr.yaw) * cp * mid
            my = tr.y + sp * mid
            mz = tr.z + math.cos(tr.yaw) * cp * mid
            self.gl.draw_box(mx, my, mz, tr.yaw, 0.05, 0.05, tr.length, *tr.col, pitch=-tr.pitch)

        for pt in self.particles:
            sc = pt.size * max(0.2, pt.life / pt.max_life)
            self.gl.draw_box(pt.x, pt.y, pt.z, 0.0, sc, sc, sc, *pt.col)

        # 2. Depth-Cleared First-Person 3D Weapon Viewmodel Pass (ZERO wall clipping!)
        self.gl.begin_viewmodel(self.m_proj_vm)
        ViewmodelRenderer.draw(self.gl, viewer, t)

        # 3. 2D CS:GO HUD, Crosshair, Scope, Radar, Buy Menu, Pause
        hud_state = {
            "score_ct": self.score_ct,
            "score_t": self.score_t,
            "round_timer": self.round_timer,
            "freeze_timer": self.freeze_timer,
            "round_over_timer": self.round_over_timer,
            "killfeed": self.killfeed,
            "hitmarker_until": self.hitmarker_until,
            "hitmarker_hs": self.hitmarker_hs,
            "c4_action_prog": self.c4_action_prog,
            "c4_action_label": self.c4_action_label,
            "prompt_text": self.prompt_text,
            "banner": self.banner,
            "banner_col": self.banner_col,
            "banner_until": self.banner_until,
            "buy_open": self.buy_open,
            "buy_sel": self.buy_sel,
            "paused": self.paused,
            "pause_sel": self.pause_sel,
            "diff_idx": self.diff_idx,
        }
        self.hud.draw(self.gl, viewer, self.human, self.soldiers, self.map, self.bomb, hud_state, t)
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

                lx, ly, rx, ry = self._poll_inputs()
                if not self.running:
                    break
                if not self.paused and not self.buy_open:
                    self._update_game(dt, lx, ly, rx, ry)
                self._render_frame(now - t0)
        finally:
            self.sfx.cleanup()
            if self.joy:
                sdl.SDL_JoystickClose(self.joy)
            self.gl.shutdown()


def main():
    CS3DGame().run()


if __name__ == "__main__":
    main()
