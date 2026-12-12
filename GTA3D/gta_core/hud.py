#!/usr/bin/env python3
"""GTA 3D HUD Renderer: Health/Armor, Cash, 5 Wanted Stars, Weapon Badge, Live Radar Minimap, Pause/Wasted."""

import math
import time

from gta_core.constants import SCREEN_H, SCREEN_W, TIME_PRESETS


class HudRenderer:
    """Renders crisp Vice-City style 2D HUD overlays & real-time rotating radar minimap."""

    def draw(self, gl, player, city, ai, state: dict, t: float):
        gl.begin_2d()

        # ── 1. Top-Right Classic GTA Status Block (Cash, Health, Armor, Weapon, Wanted Stars) ──
        rx = SCREEN_W - 14
        # Cash counter (Vice emerald green!)
        gl.draw_text_2d(f"${player.cash:06d}", rx, 10, gl.f_title, (64, 232, 128), align="right")

        # Health Bar
        bw, bh = 118, 10
        bx = rx - bw
        gl.fill_rect_2d(bx - 2, 36, bw + 4, bh + 4, 0.05, 0.06, 0.09, 0.80)
        hp_frac = max(0.0, min(1.0, player.hp / max(1.0, player.max_hp)))
        gl.fill_rect_2d(bx, 38, bw * hp_frac, bh, 0.92, 0.22, 0.28, 0.95)
        gl.draw_text_2d("HP", bx - 6, 35, gl.f_micro, (240, 120, 130), align="right")

        # Armor Bar
        gl.fill_rect_2d(bx - 2, 52, bw + 4, bh + 4, 0.05, 0.06, 0.09, 0.80)
        ar_frac = max(0.0, min(1.0, player.armor / 100.0))
        gl.fill_rect_2d(bx, 54, bw * ar_frac, bh, 0.22, 0.78, 0.96, 0.95)
        gl.draw_text_2d("AR", bx - 6, 51, gl.f_micro, (120, 215, 250), align="right")

        # Active Weapon Badge + Ammo
        w = player.current_weapon()
        gl.fill_rect_2d(rx - 144, 70, 144, 26, 0.06, 0.08, 0.14, 0.78)
        gl.draw_rect_2d(rx - 144, 70, 144, 26, 0.96, 0.34, 0.62, 0.85, t=1.2)
        ammo_txt = "INF" if w["ammo_max"] < 0 else str(player.ammo[player.weapon_idx])
        gl.draw_text_2d(w["name"], rx - 138, 76, gl.f_micro, w["color"])
        gl.draw_text_2d(ammo_txt, rx - 6, 76, gl.f_micro, (255, 255, 255), align="right")

        # 5 Wanted Stars
        if player.wanted > 0:
            flash = (int(t * 7.0) % 2 == 0)
            for s in range(5):
                sx = rx - (5 - s) * 20 + 2
                sy = 102
                active = s < player.wanted
                if active:
                    col = (1.0, 0.86, 0.20) if flash else (1.0, 0.28, 0.32)
                    gl.fill_rect_2d(sx, sy, 15, 15, col[0], col[1], col[2], 0.96)
                    gl.draw_text_2d("*", sx + 7.5, sy + 9, gl.f_h2, (20, 16, 10), align="center_both")
                else:
                    gl.fill_rect_2d(sx, sy, 15, 15, 0.10, 0.12, 0.18, 0.55)

        # ── 2. Top-Left Compact FPS / Time / Action Hint ─────────────────────
        gl.fill_rect_2d(12, 10, 164, 24, 0.05, 0.07, 0.12, 0.70)
        gl.draw_text_2d(f"VICE BLOCKS 3D  •  {int(state['fps'])} FPS", 18, 15, gl.f_micro, (245, 155, 200))

        # ── 3. Aim Crosshair (on foot when holding gun or aiming) ───────────
        if player.vehicle is None and player.alive and (player.weapon_idx > 0 or state["aiming"]):
            cx, cy = SCREEN_W * 0.5, SCREEN_H * 0.44
            locked = state.get("locked_target") is not None
            r, g, b = (1.0, 0.25, 0.32) if locked else (1.0, 1.0, 1.0)
            gap = 5.0 if locked else 7.0
            ln = 7.0
            gl.draw_line_2d(cx - gap - ln, cy, cx - gap, cy, r, g, b, 0.9, 2.0)
            gl.draw_line_2d(cx + gap, cy, cx + gap + ln, cy, r, g, b, 0.9, 2.0)
            gl.draw_line_2d(cx, cy - gap - ln, cx, cy - gap, r, g, b, 0.9, 2.0)
            gl.draw_line_2d(cx, cy + gap, cx, cy + gap + ln, r, g, b, 0.9, 2.0)

        # ── 4. Bottom-Left Rotating GTA Radar Minimap ───────────────────────
        self._draw_minimap(gl, player, city, ai, state["cam_yaw"], t)

        # ── 5. Bottom-Right Speedometer (Driving) OR Controls Strip (On Foot) ─
        if player.vehicle is not None:
            v = player.vehicle
            kmh = int(abs(v.speed) * 3.8)
            gl.fill_rect_2d(SCREEN_W - 168, SCREEN_H - 64, 154, 50, 0.06, 0.08, 0.14, 0.80)
            gl.draw_rect_2d(SCREEN_W - 168, SCREEN_H - 64, 154, 50, 0.16, 0.84, 0.94, 0.85, t=1.5)
            gl.draw_text_2d(f"{kmh:3d} KM/H", SCREEN_W - 22, SCREEN_H - 58, gl.f_title, (255, 255, 255), align="right")
            gl.draw_text_2d(v.name, SCREEN_W - 22, SCREEN_H - 31, gl.f_micro, (80, 225, 250), align="right")
            # Car HP micro-bar
            chp = max(0.0, min(1.0, v.hp / max(1.0, v.max_hp)))
            gl.fill_rect_2d(SCREEN_W - 160, SCREEN_H - 18, 138 * chp, 4, 0.25 if chp > 0.35 else 0.95, 0.85 if chp > 0.35 else 0.25, 0.40, 0.95)
        else:
            # Show Enter Car prompt when standing beside a car
            near_car = state.get("near_car")
            if near_car is not None and player.alive:
                gl.fill_rect_2d(SCREEN_W * 0.5 - 115, SCREEN_H - 56, 230, 26, 0.05, 0.08, 0.14, 0.85)
                gl.draw_rect_2d(SCREEN_W * 0.5 - 115, SCREEN_H - 56, 230, 26, 0.22, 0.86, 0.94, 0.90)
                gl.draw_text_2d(f"[Y] Enter {near_car.name}", SCREEN_W * 0.5, SCREEN_H - 43, gl.f_micro, (255, 255, 255), align="center_both")

            # Compact footer hint bottom-right
            gl.fill_rect_2d(142, SCREEN_H - 24, SCREEN_W - 154, 18, 0.04, 0.06, 0.10, 0.65)
            gl.draw_text_2d(
                "[X/R2] Attack  [L2] Aim  [L1/R1] Weapon  [Y] Car  [A] Sprint  [B] Jump  [ST] Menu",
                142 + (SCREEN_W - 154) * 0.5, SCREEN_H - 15, gl.f_micro, (195, 210, 230), align="center_both",
            )

        # ── 6. Toast Banner ─────────────────────────────────────────────────
        if state["toast"] and time.time() < state["toast_until"]:
            gl.fill_rect_2d(SCREEN_W * 0.5 - 150, 44, 300, 26, 0.06, 0.08, 0.14, 0.85)
            gl.draw_rect_2d(SCREEN_W * 0.5 - 150, 44, 300, 26, 0.96, 0.42, 0.72, 0.90)
            gl.draw_text_2d(state["toast"], SCREEN_W * 0.5, 57, gl.f_micro, (255, 255, 255), align="center_both")

        # ── 7. WASTED Overlay ───────────────────────────────────────────────
        if not player.alive:
            gl.fill_rect_2d(0, 0, SCREEN_W, SCREEN_H, 0.45, 0.04, 0.06, 0.42)
            gl.fill_rect_2d(0, SCREEN_H * 0.5 - 42, SCREEN_W, 84, 0.04, 0.04, 0.06, 0.82)
            gl.draw_text_2d("WASTED", SCREEN_W * 0.5, SCREEN_H * 0.5 - 8, gl.f_big, (245, 62, 76), align="center_both")
            gl.draw_text_2d(
                f"Respawning at Hospital Plaza in {max(1, int(math.ceil(player.wasted_timer)))}s...",
                SCREEN_W * 0.5, SCREEN_H * 0.5 + 24, gl.f_micro, (220, 225, 235), align="center_both",
            )

        # ── 8. Pause & Controls Menu Overlay ────────────────────────────────
        if state["paused"]:
            self._draw_pause_menu(gl, state)

    def _draw_minimap(self, gl, player, city, ai, cam_yaw: float, t: float):
        mx, my, ms = 14.0, SCREEN_H - 128.0, 114.0
        cx, cy = mx + ms * 0.5, my + ms * 0.5
        scale = 0.78  # pixels per meter (~145m diameter view)
        half = ms * 0.5 - 4.0

        gl.fill_rect_2d(mx, my, ms, ms, 0.06, 0.09, 0.14, 0.82)
        gl.draw_rect_2d(mx, my, ms, ms, 0.96, 0.40, 0.68, 0.90, t=2.0)

        # Rotate radar relative to camera forward direction!
        cos_c = math.cos(cam_yaw)
        sin_c = math.sin(cam_yaw)
        px, pz = player.x, player.z

        def to_radar(wx: float, wz: float):
            dx = wx - px
            dz = wz - pz
            # Forward = (sin_c, cos_c), Right = (-cos_c, sin_c)
            fwd = dx * sin_c + dz * cos_c
            rgt = -dx * cos_c + dz * sin_c
            rx = cx + rgt * scale
            ry = cy - fwd * scale
            return rx, ry

        # Nearby buildings (simple fast blips)
        for bx0, bz0, bx1, bz1, col in city.buildings_2d:
            bcx, bcz = (bx0 + bx1) * 0.5, (bz0 + bz1) * 0.5
            if abs(bcx - px) > 76.0 or abs(bcz - pz) > 76.0:
                continue
            rx, ry = to_radar(bcx, bcz)
            if mx + 4 < rx < mx + ms - 4 and my + 4 < ry < my + ms - 4:
                bw = min(14.0, (bx1 - bx0) * scale * 0.75)
                bd = min(14.0, (bz1 - bz0) * scale * 0.75)
                gl.fill_rect_2d(rx - bw * 0.5, ry - bd * 0.5, bw, bd, col[0] * 0.5, col[1] * 0.5, col[2] * 0.5, 0.65)

        # Pickups (green dots)
        for pk in ai.pickups:
            rx, ry = to_radar(pk.x, pk.z)
            if mx + 4 < rx < mx + ms - 4 and my + 4 < ry < my + ms - 4:
                gl.fill_rect_2d(rx - 2, ry - 2, 4, 4, 0.25, 0.95, 0.45, 0.95)

        # Cars (cyan/yellow blips; flashing red/blue for police!)
        flash = (int(t * 9.0) % 2 == 0)
        for car in ai.cars:
            if car.driver == "player" or car.destroyed:
                continue
            rx, ry = to_radar(car.x, car.z)
            if mx + 4 < rx < mx + ms - 4 and my + 4 < ry < my + ms - 4:
                if car.is_police and car.siren_on:
                    c = (1.0, 0.18, 0.22) if flash else (0.18, 0.52, 1.0)
                    gl.fill_rect_2d(rx - 3, ry - 3, 6, 6, c[0], c[1], c[2], 1.0)
                else:
                    gl.fill_rect_2d(rx - 2, ry - 2, 4, 4, 0.45, 0.78, 0.96, 0.85)

        # Hostile cops / fighting NPCs (red dots)
        for n in ai.npcs:
            if not n.alive:
                continue
            if n.is_cop or n.ai_state == "fight":
                rx, ry = to_radar(n.x, n.z)
                if mx + 4 < rx < mx + ms - 4 and my + 4 < ry < my + ms - 4:
                    c = (1.0, 0.22, 0.24) if (not n.is_cop or flash) else (0.25, 0.55, 1.0)
                    gl.fill_rect_2d(rx - 2.5, ry - 2.5, 5, 5, c[0], c[1], c[2], 1.0)

        # North indicator 'N' on radar rim
        nx = cx + sin_c * (half - 4.0)
        ny = cy - cos_c * (half - 4.0)
        nx = max(mx + 8.0, min(mx + ms - 8.0, nx))
        ny = max(my + 8.0, min(my + ms - 8.0, ny))
        gl.draw_text_2d("N", nx, ny, gl.f_micro, (255, 220, 90), align="center_both")

        # Player center arrow
        gl.fill_rect_2d(cx - 3.5, cy - 3.5, 7, 7, 1.0, 1.0, 1.0, 1.0)
        gl.draw_line_2d(cx, cy, cx, cy - 8, 1.0, 0.35, 0.65, 1.0, 2.5)

    def _draw_pause_menu(self, gl, state: dict):
        gl.fill_rect_2d(0, 0, SCREEN_W, SCREEN_H, 0.03, 0.04, 0.08, 0.72)
        px, py, pw, ph = 110, 56, 420, 368
        gl.fill_rect_2d(px, py, pw, ph, 0.07, 0.09, 0.16, 0.96)
        gl.draw_rect_2d(px, py, pw, ph, 0.96, 0.36, 0.64, 0.95, t=2.0)

        gl.draw_text_2d("VICE BLOCKS 3D — PAUSED", px + pw * 0.5, py + 24, gl.f_title, (255, 130, 195), align="center_both")

        items = [
            "Resume Game",
            f"Time of Day:  {TIME_PRESETS[state['time_idx']]['name']}",
            "Cheat: Clear Wanted Stars",
            "Cheat: Full Health, Armor & Ammo",
            "Respawn at Downtown Plaza",
            "Quit to muOS",
        ]
        sel = state["pause_sel"]
        y = py + 56
        for i, lbl in enumerate(items):
            if i == sel:
                gl.fill_rect_2d(px + 20, y, pw - 40, 32, 0.94, 0.28, 0.56, 0.85)
            else:
                gl.fill_rect_2d(px + 20, y, pw - 40, 32, 0.11, 0.14, 0.24, 0.85)
            gl.draw_text_2d(lbl, px + 34, y + 16, gl.f_h2, (255, 255, 255), align="left")
            y += 38

        # Controls quick-reference inside Pause screen
        cy = py + 292
        gl.draw_text_2d("ON FOOT: L-Stick Move | R-Stick Cam | X/R2 Punch/Shoot | L2 Aim | L1/R1 Gun | Y Car",
                        px + pw * 0.5, cy, gl.f_micro, (160, 215, 245), align="center")
        gl.draw_text_2d("DRIVING: L-Stick Steer | R2/A Gas | L2/B Brake | X Drift/Horn | R1 Drive-By | Y Exit",
                        px + pw * 0.5, cy + 18, gl.f_micro, (160, 215, 245), align="center")
        gl.draw_text_2d("[Up/Dn] Select   [A] Confirm   [B / START] Resume",
                        px + pw * 0.5, cy + 44, gl.f_micro, (255, 220, 120), align="center")
