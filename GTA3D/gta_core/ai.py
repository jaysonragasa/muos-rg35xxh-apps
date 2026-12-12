#!/usr/bin/env python3
"""Smart World AI: Sidewalk/Flee/Fight Civilians, Road-Grid Traffic Cars, and 5-Star Police Pursuit."""

import math
import random

from gta_core.constants import BLOCK_STRIDE, GRID_MAX, GRID_MIN, ROAD_WIDTH, WORLD_MAX, WORLD_MIN
from gta_core.entities import NPC, Particle, Pickup, Tracer, Vehicle
from gta_core.math3d import angle_diff

# Cardinal lane directions: (dx, dz, yaw)
DIRS = (
    (0.0, 1.0, 0.0),              # 0: +Z
    (1.0, 0.0, math.pi * 0.5),    # 1: +X
    (0.0, -1.0, math.pi),         # 2: -Z
    (-1.0, 0.0, -math.pi * 0.5),  # 3: -X
)
LANE_OFFSET = 3.1


class WorldAI:
    """Manages spawning, smart NPC reactions, lane-following traffic, and police escalation."""

    MAX_NPCS = 20
    MAX_CARS = 14

    def __init__(self, city, sfx, seed: int = 2026):
        self.city = city
        self.sfx = sfx
        self.rng = random.Random(seed)
        self.npcs: list[NPC] = []
        self.cars: list[Vehicle] = []
        self.tracers: list[Tracer] = []
        self.particles: list[Particle] = []
        self.pickups: list[Pickup] = []
        self._police_spawn_cd = 0.0

    def populate_initial(self, px: float, pz: float):
        self.npcs.clear()
        self.cars.clear()
        self.tracers.clear()
        self.particles.clear()
        self.pickups.clear()

        # Spawn a couple of cool parked starter cars right near the player!
        starter_spots = [
            ("sports", px + 8.5, pz + 4.0, 0.0),
            ("muscle", px - 9.0, pz + 11.0, math.pi * 0.5),
            ("taxi", px + 3.1, pz + 24.0, 0.0),
        ]
        for vt, cx, cz, cyaw in starter_spots:
            c = Vehicle(vt, cx, cz, cyaw, self.rng)
            c.driver = None
            self.cars.append(c)

        # Spawn roaming traffic cars across the city road grid
        for _ in range(10):
            self._spawn_traffic_car(px, pz, min_dist=22.0)

        # Spawn strolling pedestrians on sidewalks around player
        for _ in range(16):
            self._spawn_civilian(px, pz, min_dist=10.0, max_dist=82.0)

        # Place a few health/armor/ammo pickups in the parks
        for gx, gz in self.city.park_blocks:
            cx = (gx + 0.5) * BLOCK_STRIDE
            cz = (gz + 0.5) * BLOCK_STRIDE
            self.pickups.append(Pickup("health", cx + 4.5, cz + 4.5, 45))
            self.pickups.append(Pickup("armor", cx - 4.5, cz - 4.5, 50))
            self.pickups.append(Pickup("ammo", cx + 4.5, cz - 4.5, 40))

    def _spawn_civilian(self, px: float, pz: float, min_dist: float = 16.0, max_dist: float = 95.0):
        for _ in range(12):
            sx, sz = self.rng.choice(self.city.spawn_points)
            sx += self.rng.uniform(-2.0, 2.0)
            sz += self.rng.uniform(-12.0, 12.0)
            d = math.hypot(sx - px, sz - pz)
            if min_dist <= d <= max_dist:
                sx, sz, _ = self.city.resolve_circle(sx, sz, 0.5)
                npc = NPC(sx, sz, self.rng, is_cop=False)
                self._pick_sidewalk_goal(npc)
                self.npcs.append(npc)
                return

    def _spawn_traffic_car(self, px: float, pz: float, min_dist: float = 34.0, force_police: bool = False):
        for _ in range(16):
            d_idx = self.rng.randint(0, 3)
            dx, dz, yaw = DIRS[d_idx]
            rc = self.rng.choice(self.city.road_coords)
            along = self.rng.uniform(WORLD_MIN + 20.0, WORLD_MAX - 20.0)
            if dx == 0.0:
                # Moving along Z on vertical road X = rc; right-hand lane offset
                x = rc + (LANE_OFFSET if dz > 0 else -LANE_OFFSET)
                z = along
            else:
                z = rc + (-LANE_OFFSET if dx > 0 else LANE_OFFSET)
                x = along
            d = math.hypot(x - px, z - pz)
            if d < min_dist or d > 125.0:
                continue
            if any(math.hypot(c.x - x, c.z - z) < 10.0 for c in self.cars):
                continue
            vt = "police" if force_police else self.rng.choices(
                ["sedan", "taxi", "sports", "muscle"], weights=[45, 25, 16, 14]
            )[0]
            car = Vehicle(vt, x, z, yaw, self.rng)
            car.driver = "cop" if force_police else "ai"
            car.ai_dir = d_idx
            car.speed = 11.0
            self.cars.append(car)
            return

    def _pick_sidewalk_goal(self, npc: NPC):
        # Pick a nearby sidewalk point along a road edge
        half_r = ROAD_WIDTH * 0.5 + 1.5
        if self.rng.random() < 0.5:
            rc = min(self.city.road_coords, key=lambda r: abs(r - npc.x))
            side = 1.0 if npc.x >= rc else -1.0
            npc.target_x = rc + side * half_r
            npc.target_z = max(WORLD_MIN + 8.0, min(WORLD_MAX - 8.0, npc.z + self.rng.uniform(-32.0, 32.0)))
        else:
            rc = min(self.city.road_coords, key=lambda r: abs(r - npc.z))
            side = 1.0 if npc.z >= rc else -1.0
            npc.target_z = rc + side * half_r
            npc.target_x = max(WORLD_MIN + 8.0, min(WORLD_MAX - 8.0, npc.x + self.rng.uniform(-32.0, 32.0)))
        npc.ai_timer = self.rng.uniform(3.0, 7.0)

    def alert_gunshot(self, gx: float, gz: float, radius: float = 28.0):
        """Nearby civilians hear gunfire and panic/flee intelligently!"""
        for n in self.npcs:
            if not n.alive or n.is_cop:
                continue
            if math.hypot(n.x - gx, n.z - gz) < radius:
                n.ai_state = "flee"
                n.ai_timer = self.rng.uniform(5.0, 9.0)

    def spawn_sparks(self, x: float, y: float, z: float, col: tuple, count: int = 6, spd: float = 5.0):
        for _ in range(count):
            a = self.rng.uniform(0.0, math.tau)
            v = self.rng.uniform(1.0, spd)
            self.particles.append(Particle(
                x, y, z,
                math.cos(a) * v, self.rng.uniform(1.8, spd * 0.9), math.sin(a) * v,
                size=self.rng.uniform(0.12, 0.24),
                life=self.rng.uniform(0.25, 0.55),
                col=col,
            ))

    def spawn_explosion(self, x: float, z: float, player):
        self.sfx.play("explosion")
        for _ in range(24):
            a = self.rng.uniform(0.0, math.tau)
            v = self.rng.uniform(2.5, 11.0)
            col = self.rng.choice([(1.0, 0.52, 0.10), (1.0, 0.84, 0.18), (0.28, 0.26, 0.25)])
            self.particles.append(Particle(
                x, 1.0, z,
                math.cos(a) * v, self.rng.uniform(3.5, 11.0), math.sin(a) * v,
                size=self.rng.uniform(0.35, 0.85),
                life=self.rng.uniform(0.45, 1.05),
                col=col,
                gravity=8.0,
            ))
        # Blast damage to nearby entities
        if math.hypot(player.x - x, player.z - z) < 7.5:
            player.take_damage(45.0)
        for n in self.npcs:
            if n.alive and math.hypot(n.x - x, n.z - z) < 8.0:
                self.damage_npc(n, 120.0, player, from_player=True)

    def damage_npc(self, npc: NPC, dmg: float, player, from_player: bool = True):
        if not npc.alive:
            return
        npc.hp -= dmg
        npc.hit_flash = 0.22
        self.spawn_sparks(npc.x, 1.15, npc.z, (0.86, 0.10, 0.12), count=5, spd=3.8)
        if npc.hp <= 0.0:
            npc.alive = False
            npc.dead_timer = 14.0
            if from_player:
                player.kills += 1
                player.add_heat(1.1 if npc.is_cop else 0.75)
                # Drop cash or health/ammo!
                drop_kind = "ammo" if npc.is_cop else ("health" if self.rng.random() < 0.25 else "cash")
                val = 30 if drop_kind == "ammo" else (30 if drop_kind == "health" else self.rng.randint(35, 120))
                self.pickups.append(Pickup(drop_kind, npc.x, npc.z, val))
        elif from_player:
            if npc.is_cop:
                npc.ai_state = "chase"
                player.add_heat(0.8)
            elif npc.brave:
                npc.ai_state = "fight"
                npc.ai_timer = 12.0
                player.add_heat(0.35)
            else:
                npc.ai_state = "flee"
                npc.ai_timer = 9.0
                player.add_heat(0.25)

    def update(self, dt: float, player):
        px, pz = player.x, player.z

        # ── 1. Maintain lively city population & police escalation ─────────
        alive_civs = sum(1 for n in self.npcs if n.alive and not n.is_cop)
        alive_cops = sum(1 for n in self.npcs if n.alive and n.is_cop)
        if alive_civs < 14 and len(self.npcs) < self.MAX_NPCS:
            self._spawn_civilian(px, pz, min_dist=28.0, max_dist=92.0)

        active_traffic = sum(1 for c in self.cars if not c.destroyed and not c.is_police)
        if active_traffic < 9 and len(self.cars) < self.MAX_CARS:
            self._spawn_traffic_car(px, pz, min_dist=42.0, force_police=False)

        # Police escalation based on Wanted Stars (1..5)
        self._police_spawn_cd = max(0.0, self._police_spawn_cd - dt)
        if player.wanted > 0 and player.alive:
            want_police_cars = min(4, 1 + player.wanted // 2)
            cur_police_cars = sum(1 for c in self.cars if c.is_police and not c.destroyed and c.driver == "cop")
            if cur_police_cars < want_police_cars and self._police_spawn_cd <= 0.0 and len(self.cars) < self.MAX_CARS + 3:
                self._spawn_traffic_car(px, pz, min_dist=36.0, force_police=True)
                self._police_spawn_cd = 4.0
            # Spawn cops on foot if wanted >= 1 and few cops nearby
            want_cops = min(6, player.wanted + 1)
            if alive_cops < want_cops and self._police_spawn_cd <= 0.0 and len(self.npcs) < self.MAX_NPCS + 4:
                self._spawn_cop_on_foot(px, pz)
                self._police_spawn_cd = 3.5

        # Wanted level decay if no cop is close!
        if player.wanted > 0 and player.alive:
            nearest_cop = min(
                [math.hypot(n.x - px, n.z - pz) for n in self.npcs if n.alive and n.is_cop]
                + [math.hypot(c.x - px, c.z - pz) for c in self.cars if c.is_police and not c.destroyed and c.driver == "cop"]
                + [999.0]
            )
            if nearest_cop > 32.0:
                player.wanted_cooldown -= dt
                if player.wanted_cooldown <= 0.0:
                    player.wanted = max(0, player.wanted - 1)
                    player.wanted_heat = float(player.wanted)
                    player.wanted_cooldown = 14.0
            else:
                player.wanted_cooldown = min(20.0, player.wanted_cooldown + dt * 0.5)

        # ── 2. Update NPCs ──────────────────────────────────────────────────
        self._update_npcs(dt, player)

        # ── 3. Update Vehicles (Traffic AI + Police Pursuit AI + Collisions) ─
        self._update_vehicles(dt, player)

        # ── 4. Update Tracers, Particles, Pickups ───────────────────────────
        for tr in self.tracers:
            tr.life -= dt
        self.tracers = [tr for tr in self.tracers if tr.life > 0.0]

        for pt in self.particles:
            pt.life -= dt
            pt.vy -= pt.gravity * dt
            pt.x += pt.vx * dt
            pt.y = max(0.06, pt.y + pt.vy * dt)
            pt.z += pt.vz * dt
        self.particles = [pt for pt in self.particles if pt.life > 0.0]

        kept_pickups = []
        for pk in self.pickups:
            pk.life -= dt
            if pk.life <= 0.0:
                continue
            if player.alive and math.hypot(pk.x - px, pk.z - pz) < 2.0:
                if pk.kind == "cash":
                    player.cash += pk.value
                elif pk.kind == "health":
                    player.hp = min(player.max_hp, player.hp + pk.value)
                elif pk.kind == "armor":
                    player.armor = min(100.0, player.armor + pk.value)
                elif pk.kind == "ammo":
                    player.ammo[1] = min(999, player.ammo[1] + pk.value)
                    player.ammo[2] = min(999, player.ammo[2] + pk.value * 2)
                    player.ammo[3] = min(999, player.ammo[3] + pk.value // 2)
                self.sfx.play("pickup")
                continue
            kept_pickups.append(pk)
        self.pickups = kept_pickups

    def _spawn_cop_on_foot(self, px: float, pz: float):
        for _ in range(10):
            ang = self.rng.uniform(0.0, math.tau)
            dist = self.rng.uniform(24.0, 46.0)
            cx = px + math.cos(ang) * dist
            cz = pz + math.sin(ang) * dist
            cx, cz, hit = self.city.resolve_circle(cx, cz, 0.6)
            if not hit:
                cop = NPC(cx, cz, self.rng, is_cop=True)
                self.npcs.append(cop)
                return

    def _update_npcs(self, dt: float, player):
        px, pz = player.x, player.z
        kept = []
        for n in self.npcs:
            n.hit_flash = max(0.0, n.hit_flash - dt)
            n.punch_timer = max(0.0, n.punch_timer - dt)
            n.shoot_timer = max(0.0, n.shoot_timer - dt)
            n.attack_cd = max(0.0, n.attack_cd - dt)

            if not n.alive:
                n.dead_timer -= dt
                if n.dead_timer > 0.0:
                    kept.append(n)
                continue

            d_player = math.hypot(px - n.x, pz - n.z)
            # Despawn far-away civilians to keep active city dense around player
            if not n.is_cop and d_player > 115.0:
                continue
            if n.is_cop and player.wanted == 0 and d_player > 55.0:
                continue

            # Smart Cop AI
            if n.is_cop:
                if player.wanted > 0 and player.alive:
                    n.ai_state = "chase"
                else:
                    n.ai_state = "walk"

            move_spd = 0.0
            desired_yaw = n.yaw

            if n.ai_state == "flee":
                n.ai_timer -= dt
                away_x, away_z = n.x - px, n.z - pz
                desired_yaw = math.atan2(away_x, away_z)
                move_spd = 5.6
                if n.ai_timer <= 0.0 or d_player > 42.0:
                    n.ai_state = "walk"
                    self._pick_sidewalk_goal(n)

            elif n.ai_state == "fight":
                n.ai_timer -= dt
                if not player.alive or d_player > 26.0 or n.ai_timer <= 0.0:
                    n.ai_state = "walk"
                    self._pick_sidewalk_goal(n)
                else:
                    desired_yaw = math.atan2(px - n.x, pz - n.z)
                    if d_player > 1.7:
                        move_spd = 4.6
                    elif n.attack_cd <= 0.0 and player.vehicle is None:
                        n.punch_timer = 0.24
                        n.punch_side = -n.punch_side
                        n.attack_cd = 0.85
                        player.take_damage(8.0)
                        self.sfx.play("punch")

            elif n.ai_state == "chase":
                # Police chase & shoot with line-of-sight check!
                desired_yaw = math.atan2(px - n.x, pz - n.z)
                if d_player > 15.0:
                    move_spd = 5.8
                elif d_player > 7.5:
                    move_spd = 3.2
                if d_player < 26.0 and n.attack_cd <= 0.0 and player.alive:
                    # Raycast buildings so cops don't shoot through walls
                    ux = (px - n.x) / max(0.01, d_player)
                    uz = (pz - n.z) / max(0.01, d_player)
                    wall_d = self.city.raycast_buildings(n.x, n.z, ux, uz, d_player)
                    if wall_d >= d_player - 0.8:
                        n.shoot_timer = 0.12
                        n.attack_cd = max(0.55, 1.35 - player.wanted * 0.14)
                        self.sfx.play("pistol")
                        # Visual tracer from cop toward player
                        spread = self.rng.uniform(-0.07, 0.07)
                        syaw = desired_yaw + spread
                        self.tracers.append(Tracer(
                            n.x + math.sin(syaw) * 0.8, 1.25, n.z + math.cos(syaw) * 0.8,
                            syaw, min(d_player, 24.0), col=(1.0, 0.55, 0.25),
                        ))
                        if abs(spread) < 0.048:
                            dmg = 4.0 if player.vehicle else 9.0
                            player.take_damage(dmg)
                            self.spawn_sparks(px, 1.1, pz, (1.0, 0.25, 0.20), count=3, spd=3.0)

            else:
                # Peaceful sidewalk strolling + dodge speeding cars
                n.ai_timer -= dt
                gx, gz = n.target_x - n.x, n.target_z - n.z
                gd = math.hypot(gx, gz)
                if gd < 1.5 or n.ai_timer <= 0.0:
                    self._pick_sidewalk_goal(n)
                else:
                    desired_yaw = math.atan2(gx, gz)
                    move_spd = 2.4

            # Smooth turn & advance
            n.yaw += angle_diff(desired_yaw, n.yaw) * min(1.0, dt * 8.0)
            n.speed = move_spd
            if move_spd > 0.1:
                n.x += math.sin(n.yaw) * move_spd * dt
                n.z += math.cos(n.yaw) * move_spd * dt
                n.walk_phase += dt * move_spd * 2.2
                n.x, n.z, hit = self.city.resolve_circle(n.x, n.z, n.radius)
                if hit and n.ai_state == "walk":
                    self._pick_sidewalk_goal(n)

            kept.append(n)
        self.npcs = kept

    def _update_vehicles(self, dt: float, player):
        px, pz = player.x, player.z
        kept = []
        for car in self.cars:
            car.ai_turn_cd = max(0.0, car.ai_turn_cd - dt)
            d_player = math.hypot(car.x - px, car.z - pz)

            # Despawn distant unmanned/AI cars
            if car.driver != "player" and d_player > 135.0:
                continue

            # Smoke particles for heavily damaged cars
            if car.hp < car.max_hp * 0.45 and not car.destroyed:
                car.smoke_timer -= dt
                if car.smoke_timer <= 0.0:
                    car.smoke_timer = 0.14
                    c_col = (0.95, 0.42, 0.12) if car.hp < 25.0 else (0.35, 0.36, 0.40)
                    self.particles.append(Particle(
                        car.x + math.sin(car.yaw) * 1.4, 1.0, car.z + math.cos(car.yaw) * 1.4,
                        self.rng.uniform(-0.6, 0.6), 2.4, self.rng.uniform(-0.6, 0.6),
                        size=0.36, life=0.65, col=c_col, gravity=-1.2,
                    ))

            if car.destroyed:
                car.speed *= max(0.0, 1.0 - dt * 4.0)
                kept.append(car)
                continue

            if car.driver == "ai":
                self._step_traffic_car(car, dt, player)
            elif car.driver == "cop":
                self._step_police_car(car, dt, player)
            elif car.driver is None:
                # Coast parked/empty cars to a stop
                car.speed *= max(0.0, 1.0 - dt * 3.0)
                if abs(car.speed) > 0.1:
                    car.x += math.sin(car.yaw) * car.speed * dt
                    car.z += math.cos(car.yaw) * car.speed * dt
                    car.x, car.z, hit = self.city.resolve_circle(car.x, car.z, car.radius)
                    if hit:
                        car.speed *= -0.25

            # High-speed vehicle impacts against pedestrians!
            if abs(car.speed) > 6.5:
                for n in self.npcs:
                    if not n.alive:
                        continue
                    if math.hypot(n.x - car.x, n.z - car.z) < 2.05:
                        from_p = (car.driver == "player")
                        self.damage_npc(n, abs(car.speed) * 6.5, player, from_player=from_p)
                        self.sfx.play("punch")

            # Car-to-car bump physics
            for other in self.cars:
                if other is car:
                    continue
                dx = car.x - other.x
                dz = car.z - other.z
                dist = math.hypot(dx, dz)
                min_d = 3.1
                if 0.001 < dist < min_d:
                    push = (min_d - dist) * 0.5
                    nx, nz = dx / dist, dz / dist
                    car.x += nx * push
                    car.z += nz * push
                    other.x -= nx * push
                    other.z -= nz * push
                    rel_v = abs(car.speed) + abs(other.speed)
                    if rel_v > 10.0:
                        car.speed *= 0.65
                        other.speed *= 0.65
                        self.spawn_sparks((car.x + other.x) * 0.5, 0.8, (car.z + other.z) * 0.5, (1.0, 0.85, 0.3), count=4, spd=4.0)

            kept.append(car)
        self.cars = kept

    def _step_traffic_car(self, car: Vehicle, dt: float, player):
        dx, dz, target_yaw = DIRS[car.ai_dir]
        # Check obstacle directly ahead (another car or player)
        blocked = False
        fx, fz = math.sin(car.yaw), math.cos(car.yaw)
        for other in self.cars:
            if other is car:
                continue
            rx, rz = other.x - car.x, other.z - car.z
            ahead = rx * fx + rz * fz
            lat = abs(rx * fz - rz * fx)
            if 1.5 < ahead < 10.5 and lat < 2.2:
                blocked = True
                break
        if not blocked and player.vehicle is None:
            rx, rz = player.x - car.x, player.z - car.z
            ahead = rx * fx + rz * fz
            lat = abs(rx * fz - rz * fx)
            if 1.0 < ahead < 8.5 and lat < 1.8:
                blocked = True

        target_spd = 0.0 if blocked else 12.5
        if car.speed < target_spd:
            car.speed = min(target_spd, car.speed + 8.0 * dt)
        else:
            car.speed = max(target_spd, car.speed - 16.0 * dt)

        # Smoothly steer toward lane direction
        car.yaw += angle_diff(target_yaw, car.yaw) * min(1.0, dt * 5.0)
        car.x += math.sin(car.yaw) * car.speed * dt
        car.z += math.cos(car.yaw) * car.speed * dt
        car.x, car.z, hit = self.city.resolve_circle(car.x, car.z, car.radius)
        if hit:
            # U-turn cleanly if hitting world edge
            car.ai_dir = (car.ai_dir + 2) % 4
            car.speed = 3.0
            return

        # Intersection turning decision!
        if car.ai_turn_cd <= 0.0:
            near_x = min(self.city.road_coords, key=lambda r: abs(r - car.x))
            near_z = min(self.city.road_coords, key=lambda r: abs(r - car.z))
            if abs(car.x - near_x) < 4.0 and abs(car.z - near_z) < 4.0:
                if self.rng.random() < 0.35:
                    turn = self.rng.choice((-1, 1))
                    car.ai_dir = (car.ai_dir + turn) % 4
                car.ai_turn_cd = 2.2

    def _step_police_car(self, car: Vehicle, dt: float, player):
        if player.wanted == 0 or not player.alive:
            car.siren_on = False
            self._step_traffic_car(car, dt, player)
            return

        car.siren_on = True
        dx = player.x - car.x
        dz = player.z - car.z
        dist = math.hypot(dx, dz)

        # Dismount 1-2 police officers when close to an on-foot player!
        if dist < 13.0 and not car.dismounted and player.vehicle is None:
            car.dismounted = True
            car.driver = None
            car.speed *= 0.3
            c, s = math.cos(car.yaw), math.sin(car.yaw)
            for side in (-1.7, 1.7):
                cx = car.x + c * side
                cz = car.z - s * side
                cx, cz, _ = self.city.resolve_circle(cx, cz, 0.5)
                self.npcs.append(NPC(cx, cz, self.rng, is_cop=True))
            return

        # Aggressive pursuit steering!
        desired_yaw = math.atan2(dx, dz)
        car.yaw += angle_diff(desired_yaw, car.yaw) * min(1.0, dt * 3.8)
        target_spd = 21.0 if dist > 16.0 else 12.0
        car.speed += (target_spd - car.speed) * min(1.0, dt * 3.0)
        car.x += math.sin(car.yaw) * car.speed * dt
        car.z += math.cos(car.yaw) * car.speed * dt
        car.x, car.z, hit = self.city.resolve_circle(car.x, car.z, car.radius)
        if hit:
            car.yaw += 0.85 * dt * 8.0
            car.speed *= 0.5
