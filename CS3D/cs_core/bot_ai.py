#!/usr/bin/env python3
"""Smart 5v5 Tactical Bot AI: Economy Buys, Waypoint Navigation, Site Rotations, Bomb Plant/Defuse & Combat."""

import math
import random

from cs_core.constants import DIFFICULTIES, TEAM_CT, TEAM_T, WEAPONS
from cs_core.math3d import angle_diff


class BotAI:
    """Controls all AI CT & T soldiers cleanly with BFS pathfinding and CS:GO tactics."""

    def __init__(self, dust_map, rng: random.Random):
        self.map = dust_map
        self.rng = rng

    def buy_for_bot(self, bot):
        """Bots spend their round cash realistically like CS:GO bots."""
        if bot.slots[0] is None:
            if bot.cash >= 4750 and self.rng.random() < 0.18:
                bot.cash -= 4750
                bot.give_weapon("awp")
            elif bot.team == TEAM_T and bot.cash >= 2700:
                bot.cash -= 2700
                bot.give_weapon("ak47")
            elif bot.team == TEAM_CT and bot.cash >= 3100:
                bot.cash -= 3100
                bot.give_weapon("m4a4")
            elif bot.cash >= 1250:
                w = "mp9" if self.rng.random() < 0.7 else "nova"
                bot.cash -= WEAPONS[w]["price"]
                bot.give_weapon(w)

        if bot.armor < 50.0 and bot.cash >= 1000:
            bot.cash -= 1000
            bot.armor = 100.0
        if bot.team == TEAM_CT and not bot.has_defuse_kit and bot.cash >= 400 and self.rng.random() < 0.45:
            bot.cash -= 400
            bot.has_defuse_kit = True

    def assign_round_roles(self, soldiers: list):
        """Split bots tactically across Site A, Mid, and Site B."""
        t_push_site = self.rng.choice(["site_a", "site_b"])
        ct_roles = ["site_a", "site_b", "mid_door", "a_ct", "b_ct"]
        t_roles = [t_push_site, t_push_site, "mid_low", "site_a" if t_push_site == "site_b" else "site_b", t_push_site]
        ci = ti = 0
        for s in soldiers:
            if s.is_human:
                continue
            if s.team == TEAM_CT:
                s.ai_goal_wp = ct_roles[ci % len(ct_roles)]
                ci += 1
            else:
                s.ai_goal_wp = t_push_site if s.has_c4 else t_roles[ti % len(t_roles)]
                ti += 1
            start_wp = self.map.nearest_waypoint(s.x, s.z)
            s.path = self.map.find_path(start_wp, s.ai_goal_wp)
            s.ai_repath_t = self.rng.uniform(1.5, 3.5)
            s.ai_scan_t = self.rng.uniform(0.0, 0.14)

    def update_bot(self, bot, dt: float, soldiers: list, bomb, diff_idx: int,
                   fire_callback, plant_callback, defuse_callback):
        if not bot.alive or bot.is_human:
            return
        diff = DIFFICULTIES[diff_idx]
        bot.ai_repath_t -= dt
        bot.ai_strafe_t -= dt
        bot.ai_scan_t -= dt
        bot.planting = False
        bot.defusing = False

        # ── 1. Staggered 8 Hz Enemy Vision Scan (human reaction cadence, 10x less CPU!) ──
        eye_y = bot.y + bot.eye_height()
        if bot.ai_scan_t <= 0.0 or (bot.ai_target is not None and not bot.ai_target.alive):
            bot.ai_scan_t = 0.13
            best_enemy = None
            best_d = 56.0
            for other in soldiers:
                if not other.alive or other.team == bot.team:
                    continue
                d = math.hypot(other.x - bot.x, other.z - bot.z)
                if d < best_d:
                    if self.map.has_los(bot.x, eye_y, bot.z, other.x, other.y + 1.35, other.z):
                        best_d = d
                        best_enemy = other
            if best_enemy is not bot.ai_target:
                bot.ai_target = best_enemy
                if best_enemy is not None:
                    bot.ai_react_t = diff["react"] * self.rng.uniform(0.7, 1.25)
        else:
            best_enemy = bot.ai_target
            best_d = math.hypot(best_enemy.x - bot.x, best_enemy.z - bot.z) if (best_enemy and best_enemy.alive) else 99.0

        # ── 2. Objective Priorities (Plant C4 / Defuse C4 / Rotate!) ───────
        # CT: If bomb is planted, rotate to planted site & defuse if safe!
        if bot.team == TEAM_CT and bomb.planted and not bomb.defused:
            site_wp = "site_a" if bomb.site == "A" else "site_b"
            d_bomb = math.hypot(bomb.x - bot.x, bomb.z - bot.z)
            if d_bomb < 2.6 and best_enemy is None:
                bot.defusing = True
                bot.speed = 0.0
                defuse_callback(bot, dt)
                return
            if bot.ai_goal_wp != site_wp or (bot.ai_repath_t <= 0.0 and d_bomb > 3.0):
                bot.ai_goal_wp = site_wp
                bot.path = self.map.find_path(self.map.nearest_waypoint(bot.x, bot.z), site_wp)
                bot.ai_repath_t = 2.0

        # T: If carrying C4 and inside a bombsite with no immediate threat, PLANT!
        if bot.team == TEAM_T and bot.has_c4 and not bomb.planted:
            site = self.map.site_at(bot.x, bot.z)
            if site and (best_enemy is None or best_d > 14.0):
                bot.planting = True
                bot.speed = 0.0
                plant_callback(bot, site, dt)
                return

        # T: Once bomb is planted, guard the planted site!
        if bot.team == TEAM_T and bomb.planted:
            site_wp = "site_a" if bomb.site == "A" else "site_b"
            if bot.ai_goal_wp != site_wp:
                bot.ai_goal_wp = site_wp
                bot.path = self.map.find_path(self.map.nearest_waypoint(bot.x, bot.z), site_wp)

        # ── 3. Combat Engagement ───────────────────────────────────────────
        if best_enemy is not None:
            if bot.ai_target is not best_enemy:
                bot.ai_target = best_enemy
                bot.ai_react_t = diff["react"] * self.rng.uniform(0.7, 1.3)

            dx = best_enemy.x - bot.x
            dz = best_enemy.z - bot.z
            dy = (best_enemy.y + 1.38) - eye_y
            tyaw = math.atan2(dx, dz)
            tpitch = math.atan2(dy, max(0.1, best_d))
            bot.yaw += angle_diff(tyaw, bot.yaw) * min(1.0, dt * 11.0)
            bot.pitch += (tpitch - bot.pitch) * min(1.0, dt * 10.0)

            # Tactical strafing while firing!
            if bot.ai_strafe_t <= 0.0:
                bot.ai_strafe_dir = self.rng.choice((-1.0, 0.0, 1.0))
                bot.ai_strafe_t = self.rng.uniform(0.45, 1.1)

            spd = 3.2 * bot.current_weapon()["speed_mult"]
            strafe_x = -math.cos(bot.yaw) * bot.ai_strafe_dir
            strafe_z = math.sin(bot.yaw) * bot.ai_strafe_dir
            bot.x += strafe_x * spd * dt
            bot.z += strafe_z * spd * dt
            bot.x, bot.z, _ = self.map.resolve_player(bot.x, bot.y, bot.z, bot.radius)
            bot.speed = abs(bot.ai_strafe_dir) * spd
            bot.walk_phase += dt * bot.speed * 2.4

            # Reload if mag empty
            wid = bot.current_weapon_id()
            w = WEAPONS[wid]
            if w["mag"] > 0 and bot.mag.get(wid, 0) <= 0:
                if not bot.start_reload():
                    bot.cycle_slot(1)
                return

            bot.ai_react_t -= dt
            if bot.ai_react_t <= 0.0 and bot.fire_cd <= 0.0 and bot.reload_timer <= 0.0:
                if abs(angle_diff(tyaw, bot.yaw)) < 0.25:
                    fire_callback(bot, aim_err=diff["aim_err"])
                    # Add slight burst cadence delay per difficulty
                    if diff["fire_rate"] < 1.0:
                        bot.fire_cd /= diff["fire_rate"]
            return

        bot.ai_target = None

        # ── 4. Waypoint Movement ───────────────────────────────────────────
        # If CT and bomb is planted & we reached site waypoint, walk directly onto bomb!
        if bot.team == TEAM_CT and bomb.planted and not bomb.defused and not bot.path:
            gx, gz = bomb.x, bomb.z
        elif bot.path:
            wp_name = bot.path[0]
            gx, gz = self.map.waypoints[wp_name]
            if math.hypot(gx - bot.x, gz - bot.z) < 2.2:
                bot.path.pop(0)
                if bot.path:
                    gx, gz = self.map.waypoints[bot.path[0]]
        else:
            # Patrol / hunt alive enemies if all goals reached
            if bot.ai_repath_t <= 0.0:
                enemies = [e for e in soldiers if e.alive and e.team != bot.team]
                if enemies:
                    pick = self.rng.choice(enemies)
                    goal = self.map.nearest_waypoint(pick.x, pick.z)
                else:
                    goal = self.rng.choice(list(self.map.waypoints.keys()))
                bot.ai_goal_wp = goal
                bot.path = self.map.find_path(self.map.nearest_waypoint(bot.x, bot.z), goal)
                bot.ai_repath_t = self.rng.uniform(2.5, 4.5)
            bot.speed = 0.0
            return

        dx, dz = gx - bot.x, gz - bot.z
        dist = math.hypot(dx, dz)
        if dist > 0.3:
            tyaw = math.atan2(dx, dz)
            bot.yaw += angle_diff(tyaw, bot.yaw) * min(1.0, dt * 8.5)
            bot.pitch *= max(0.0, 1.0 - dt * 6.0)
            spd = 4.9 * bot.current_weapon()["speed_mult"]
            bot.x += (dx / dist) * spd * dt
            bot.z += (dz / dist) * spd * dt
            bot.x, bot.z, hit = self.map.resolve_player(bot.x, bot.y, bot.z, bot.radius)
            if hit:
                # Slight sidestep to slide cleanly around crate corners
                bot.x += -math.cos(bot.yaw) * 1.4 * dt
                bot.z += math.sin(bot.yaw) * 1.4 * dt
                bot.x, bot.z, _ = self.map.resolve_player(bot.x, bot.y, bot.z, bot.radius)
            bot.speed = spd
            bot.walk_phase += dt * spd * 2.2
        else:
            bot.speed = 0.0
