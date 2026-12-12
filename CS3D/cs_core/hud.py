#!/usr/bin/env python3
"""CS:GO Tactical HUD: Dynamic Crosshair, AWP Scope, Radar, Killfeed, Scoreboard, Buy Menu & Pause."""

import math
import time

from cs_core.constants import (
    BUY_ITEMS,
    DIFFICULTIES,
    SCREEN_H,
    SCREEN_W,
    TEAM_CT,
    TEAM_T,
    WEAPONS,
)


class CsHud:
    """Renders crisp Counter-Strike: Global Offensive 2D HUD overlays."""

    def draw(self, gl, viewer, human, soldiers: list, dust_map, bomb, state: dict, t: float):
        gl.begin_2d()

        # ── 1. AWP Sniper Scope Overlay (when holding L2 with AWP!) ────────
        if viewer.alive and viewer.scoped:
            self._draw_awp_scope(gl)
        elif viewer.alive and not state["buy_open"] and not state["paused"]:
            self._draw_crosshair(gl, viewer, state)

        # ── 2. Damage Red Screen Vignette ──────────────────────────────────
        if viewer.hit_flash > 0.0:
            a = min(0.35, viewer.hit_flash * 1.8)
            gl.fill_rect_2d(0, 0, SCREEN_W, 18, 0.95, 0.12, 0.12, a)
            gl.fill_rect_2d(0, SCREEN_H - 18, SCREEN_W, 18, 0.95, 0.12, 0.12, a)
            gl.fill_rect_2d(0, 0, 18, SCREEN_H, 0.95, 0.12, 0.12, a)
            gl.fill_rect_2d(SCREEN_W - 18, 0, 18, SCREEN_H, 0.95, 0.12, 0.12, a)

        # ── 3. Top-Center CS:GO Scoreboard & Round / C4 Timer ──────────────
        cx = SCREEN_W * 0.5
        gl.fill_rect_2d(cx - 116, 8, 232, 34, 0.05, 0.07, 0.11, 0.82)
        # CT score (blue)
        ct_alive = sum(1 for s in soldiers if s.alive and s.team == TEAM_CT)
        t_alive = sum(1 for s in soldiers if s.alive and s.team == TEAM_T)
        gl.fill_rect_2d(cx - 116, 8, 66, 34, 0.16, 0.36, 0.64, 0.88)
        gl.draw_text_2d(f"CT {state['score_ct']}", cx - 83, 21, gl.f_h2, (230, 245, 255), align="center_both")
        gl.draw_text_2d(f"{ct_alive} alive", cx - 83, 35, gl.f_micro, (160, 215, 255), align="center_both")
        # T score (gold/orange)
        gl.fill_rect_2d(cx + 50, 8, 66, 34, 0.72, 0.44, 0.16, 0.88)
        gl.draw_text_2d(f"T {state['score_t']}", cx + 83, 21, gl.f_h2, (255, 245, 220), align="center_both")
        gl.draw_text_2d(f"{t_alive} alive", cx + 83, 35, gl.f_micro, (255, 215, 145), align="center_both")

        # Center timer (flashing red C4 when planted!)
        if bomb.planted and not bomb.defused and not bomb.exploded:
            flash = (int(t * 7.0) % 2 == 0)
            gl.fill_rect_2d(cx - 48, 8, 96, 34, 0.75 if flash else 0.30, 0.08, 0.08, 0.90)
            gl.draw_text_2d(f"C4 {bomb.site}", cx, 19, gl.f_micro, (255, 225, 225), align="center_both")
            gl.draw_text_2d(f"{max(0.0, bomb.timer):04.1f}s", cx, 33, gl.f_h2, (255, 255, 255), align="center_both")
        else:
            rem = max(0, int(state["round_timer"]))
            lbl = "BUY" if state["freeze_timer"] > 0 else f"{rem // 60}:{rem % 60:02d}"
            gl.draw_text_2d(lbl, cx, 25, gl.f_title, (255, 255, 255), align="center_both")

        # ── 4. Top-Left Rotating CS:GO Tactical Radar ──────────────────────
        self._draw_radar(gl, viewer, soldiers, dust_map, bomb, t)

        # ── 5. Top-Right CS:GO Killfeed ────────────────────────────────────
        ky = 10
        now = time.time()
        for entry in state["killfeed"][-4:]:
            if now - entry["ts"] > 6.0:
                continue
            hs = " [HS]" if entry["hs"] else ""
            txt = f"{entry['killer']}  ({entry['weapon']}{hs})  {entry['victim']}"
            gl.fill_rect_2d(SCREEN_W - 224, ky, 214, 20, 0.05, 0.07, 0.11, 0.74)
            col = (255, 215, 80) if entry["hs"] else (230, 238, 248)
            gl.draw_text_2d(txt, SCREEN_W - 14, ky + 10, gl.f_micro, col, align="right")
            ky += 23

        # ── 6. C4 Plant / Defuse / Action Prompts ──────────────────────────
        if state["c4_action_prog"] > 0.0:
            bw = 190
            gl.fill_rect_2d(cx - bw * 0.5, SCREEN_H * 0.5 + 48, bw, 28, 0.05, 0.07, 0.11, 0.85)
            gl.draw_text_2d(state["c4_action_label"], cx, SCREEN_H * 0.5 + 58, gl.f_micro, (255, 220, 90), align="center_both")
            gl.fill_rect_2d(cx - bw * 0.5 + 8, SCREEN_H * 0.5 + 68, (bw - 16) * min(1.0, state["c4_action_prog"]), 5, 0.95, 0.25, 0.22, 1.0)
        elif state["prompt_text"] and human.alive:
            gl.fill_rect_2d(cx - 120, SCREEN_H - 92, 240, 24, 0.05, 0.08, 0.13, 0.82)
            gl.draw_rect_2d(cx - 120, SCREEN_H - 92, 240, 24, 0.96, 0.72, 0.24, 0.90)
            gl.draw_text_2d(state["prompt_text"], cx, SCREEN_H - 80, gl.f_micro, (255, 245, 215), align="center_both")

        # ── 7. Bottom-Left Health / Armor / Cash ───────────────────────────
        gl.fill_rect_2d(12, SCREEN_H - 58, 206, 46, 0.05, 0.07, 0.11, 0.80)
        hp_c = (245, 78, 86) if viewer.hp <= 25 else (245, 250, 255)
        gl.draw_text_2d(f"HP {int(math.ceil(viewer.hp)):3d}", 22, SCREEN_H - 52, gl.f_title, hp_c)
        gl.draw_text_2d(f"AR {int(math.ceil(viewer.armor)):3d}", 118, SCREEN_H - 52, gl.f_title, (110, 210, 255))
        gl.draw_text_2d(f"${human.cash}", 22, SCREEN_H - 27, gl.f_h2, (82, 232, 132))
        team_lbl = f"{human.team} • {'KIT' if human.has_defuse_kit else ('C4' if human.has_c4 else 'BUY [SEL]')}"
        gl.draw_text_2d(team_lbl, 208, SCREEN_H - 26, gl.f_micro, (185, 205, 225), align="right")

        # ── 8. Bottom-Right Weapon, Ammo & Slot Indicator ──────────────────
        wid = viewer.current_weapon_id()
        w = WEAPONS[wid]
        gl.fill_rect_2d(SCREEN_W - 210, SCREEN_H - 58, 198, 46, 0.05, 0.07, 0.11, 0.80)
        gl.draw_text_2d(w["name"], SCREEN_W - 200, SCREEN_H - 52, gl.f_h2, (255, 225, 140))
        if viewer.reload_timer > 0.0:
            gl.draw_text_2d("RELOADING...", SCREEN_W - 20, SCREEN_H - 50, gl.f_h2, (255, 190, 70), align="right")
        elif w["mag"] > 0:
            gl.draw_text_2d(f"{viewer.mag.get(wid, 0):2d} / {viewer.reserve.get(wid, 0):3d}",
                            SCREEN_W - 20, SCREEN_H - 52, gl.f_title, (255, 255, 255), align="right")
        else:
            gl.draw_text_2d("INF", SCREEN_W - 20, SCREEN_H - 52, gl.f_title, (200, 220, 240), align="right")

        # Compact slot strip
        sx = SCREEN_W - 200
        for si in range(4):
            sw = viewer.slots[si]
            act = (si == viewer.active_slot)
            col = (255, 220, 90) if act else ((170, 185, 205) if sw else (70, 80, 95))
            nm = WEAPONS[sw]["name"][:5] if sw else "---"
            gl.draw_text_2d(f"{si+1}:{nm}", sx, SCREEN_H - 26, gl.f_micro, col)
            sx += 48

        # ── 9. Spectator Banner (when dead, with CS:GO Take Over Bot!) ─────
        if not human.alive and state["round_over_timer"] <= 0.0:
            gl.fill_rect_2d(cx - 210, 52, 420, 32, 0.06, 0.08, 0.14, 0.86)
            gl.draw_rect_2d(cx - 210, 52, 420, 32, 0.35, 0.72, 0.98, 0.90)
            spec_msg = f"SPECTATING: {viewer.name}   •   [A] Next   [X] TAKE OVER BOT"
            gl.draw_text_2d(spec_msg, cx, 68, gl.f_micro, (255, 255, 255), align="center_both")

        # ── 10. Round Win / Callout Center Banner ──────────────────────────
        if state["banner"] and time.time() < state["banner_until"]:
            gl.fill_rect_2d(0, SCREEN_H * 0.34, SCREEN_W, 54, 0.04, 0.06, 0.10, 0.82)
            bcol = state.get("banner_col", (255, 225, 110))
            gl.draw_text_2d(state["banner"], cx, SCREEN_H * 0.34 + 27, gl.f_title, bcol, align="center_both")

        # ── 11. Buy Menu / Pause Overlay ───────────────────────────────────
        if state["buy_open"]:
            self._draw_buy_menu(gl, human, state)
        elif state["paused"]:
            self._draw_pause_menu(gl, human, soldiers, state)

    def _draw_crosshair(self, gl, viewer, state: dict):
        cx, cy = SCREEN_W * 0.5, SCREEN_H * 0.5
        gap = 5.0 + min(14.0, viewer.speed * 1.1 + viewer.recoil_kick * 16.0)
        ln = 7.0
        # Classic bright CS:GO green crosshair
        gl.draw_line_2d(cx - gap - ln, cy, cx - gap, cy, 0.15, 1.0, 0.35, 0.95, 2.0)
        gl.draw_line_2d(cx + gap, cy, cx + gap + ln, cy, 0.15, 1.0, 0.35, 0.95, 2.0)
        gl.draw_line_2d(cx, cy - gap - ln, cx, cy - gap, 0.15, 1.0, 0.35, 0.95, 2.0)
        gl.draw_line_2d(cx, cy + gap, cx, cy + gap + ln, 0.15, 1.0, 0.35, 0.95, 2.0)

        # Hitmarker X (gold on Headshot, white on body hit!)
        if time.time() < state["hitmarker_until"]:
            hs = state["hitmarker_hs"]
            r, g, b = (1.0, 0.82, 0.15) if hs else (1.0, 1.0, 1.0)
            gl.draw_line_2d(cx - 10, cy - 10, cx - 4, cy - 4, r, g, b, 1.0, 2.5)
            gl.draw_line_2d(cx + 4, cy + 4, cx + 10, cy + 10, r, g, b, 1.0, 2.5)
            gl.draw_line_2d(cx + 10, cy - 10, cx + 4, cy - 4, r, g, b, 1.0, 2.5)
            gl.draw_line_2d(cx - 4, cy + 4, cx - 10, cy + 10, r, g, b, 1.0, 2.5)
            if hs:
                gl.draw_text_2d("HEADSHOT!", cx, cy - 26, gl.f_micro, (255, 220, 60), align="center_both")

    def _draw_awp_scope(self, gl):
        cx, cy = SCREEN_W * 0.5, SCREEN_H * 0.5
        # Crisp black outer scope mask leaving a clean tactical center window
        gl.fill_rect_2d(0, 0, SCREEN_W, 52, 0.0, 0.0, 0.0, 0.96)
        gl.fill_rect_2d(0, SCREEN_H - 52, SCREEN_W, 52, 0.0, 0.0, 0.0, 0.96)
        gl.fill_rect_2d(0, 52, 130, SCREEN_H - 104, 0.0, 0.0, 0.0, 0.96)
        gl.fill_rect_2d(SCREEN_W - 130, 52, 130, SCREEN_H - 104, 0.0, 0.0, 0.0, 0.96)
        gl.draw_rect_2d(130, 52, SCREEN_W - 260, SCREEN_H - 104, 0.05, 0.05, 0.05, 1.0, t=4.0)
        # Precision crosshair wires + mil-dots
        gl.draw_line_2d(130, cy, SCREEN_W - 130, cy, 0.05, 0.05, 0.05, 0.95, 1.5)
        gl.draw_line_2d(cx, 52, cx, SCREEN_H - 52, 0.05, 0.05, 0.05, 0.95, 1.5)
        gl.fill_rect_2d(cx - 2, cy - 2, 4, 4, 1.0, 0.15, 0.15, 1.0)

    def _draw_radar(self, gl, viewer, soldiers: list, dust_map, bomb, t: float):
        rx, ry, rs = 12.0, 10.0, 106.0
        cx, cy = rx + rs * 0.5, ry + rs * 0.5
        sc = 1.35  # 68m map -> ~92px inside radar!
        gl.fill_rect_2d(rx, ry, rs, rs, 0.05, 0.07, 0.11, 0.80)
        gl.draw_rect_2d(rx, ry, rs, rs, 0.35, 0.55, 0.82, 0.85, t=1.5)

        cos_v, sin_v = math.cos(viewer.yaw), math.sin(viewer.yaw)
        vx, vz = viewer.x, viewer.z

        def proj(wx: float, wz: float):
            dx, dz = wx - vx, wz - vz
            fwd = dx * sin_v + dz * cos_v
            rgt = -dx * cos_v + dz * sin_v
            return cx + rgt * sc, cy - fwd * sc

        # Map walls (clipped to radar bounds)
        for x0, z0, x1, z1, _ in dust_map.radar_walls:
            px, py = proj((x0 + x1) * 0.5, (z0 + z1) * 0.5)
            if rx + 4 < px < rx + rs - 4 and ry + 4 < py < ry + rs - 4:
                bw = min(14.0, max(3.0, (x1 - x0) * sc * 0.55))
                bd = min(14.0, max(3.0, (z1 - z0) * sc * 0.55))
                gl.fill_rect_2d(px - bw * 0.5, py - bd * 0.5, bw, bd, 0.48, 0.44, 0.36, 0.72)

        # Bombsite A & B markers on radar
        for lbl, (sx, sz, _) in (("A", dust_map.site_a), ("B", dust_map.site_b)):
            px, py = proj(sx, sz)
            px = max(rx + 8, min(rx + rs - 8, px))
            py = max(ry + 8, min(ry + rs - 8, py))
            gl.draw_text_2d(lbl, px, py, gl.f_micro, (255, 110, 95), align="center_both")

        # Teammates & spotted/firing enemies
        for s in soldiers:
            if not s.alive or s is viewer:
                continue
            same_team = (s.team == viewer.team)
            # Show all teammates + enemies within close range or currently firing/visible
            dist = math.hypot(s.x - vx, s.z - vz)
            if not same_team and dist > 26.0 and s.shoot_flash <= 0.0:
                continue
            px, py = proj(s.x, s.z)
            if rx + 4 < px < rx + rs - 4 and ry + 4 < py < ry + rs - 4:
                if same_team:
                    gl.fill_rect_2d(px - 2.5, py - 2.5, 5, 5, 0.25, 0.78, 1.0, 1.0)
                else:
                    gl.fill_rect_2d(px - 2.5, py - 2.5, 5, 5, 1.0, 0.22, 0.22, 1.0)

        # Planted C4 blinking beacon
        if bomb.planted and not bomb.defused:
            px, py = proj(bomb.x, bomb.z)
            px = max(rx + 6, min(rx + rs - 6, px))
            py = max(ry + 6, min(ry + rs - 6, py))
            if int(t * 8.0) % 2 == 0:
                gl.fill_rect_2d(px - 3.5, py - 3.5, 7, 7, 1.0, 0.15, 0.15, 1.0)

        # Viewer center arrow
        gl.fill_rect_2d(cx - 3, cy - 3, 6, 6, 1.0, 1.0, 1.0, 1.0)
        gl.draw_line_2d(cx, cy, cx, cy - 8, 0.25, 1.0, 0.45, 1.0, 2.0)

    def _draw_buy_menu(self, gl, human, state: dict):
        gl.fill_rect_2d(0, 0, SCREEN_W, SCREEN_H, 0.03, 0.04, 0.08, 0.70)
        px, py, pw, ph = 90, 42, 460, 396
        gl.fill_rect_2d(px, py, pw, ph, 0.06, 0.08, 0.14, 0.96)
        gl.draw_rect_2d(px, py, pw, ph, 0.96, 0.72, 0.22, 0.95, t=2.0)

        gl.draw_text_2d("BUY MENU — EQUIPMENT & WEAPONS", px + 18, py + 14, gl.f_title, (255, 220, 110))
        gl.draw_text_2d(f"CASH: ${human.cash}", px + pw - 18, py + 15, gl.f_title, (82, 232, 132), align="right")

        sel = state["buy_sel"]
        y = py + 50
        for i, (item_id, name, price, desc) in enumerate(BUY_ITEMS):
            can = human.cash >= price
            if i == sel:
                gl.fill_rect_2d(px + 16, y, pw - 32, 36, 0.22, 0.44, 0.74, 0.92)
            else:
                gl.fill_rect_2d(px + 16, y, pw - 32, 36, 0.10, 0.13, 0.21, 0.85)
            gl.draw_text_2d(name, px + 28, y + 6, gl.f_h2, (255, 255, 255) if can else (120, 130, 145))
            gl.draw_text_2d(desc, px + 28, y + 22, gl.f_micro, (170, 195, 220))
            gl.draw_text_2d(f"${price}", px + pw - 28, y + 12, gl.f_h2, (90, 235, 135) if can else (235, 85, 85), align="right")
            y += 40

        gl.draw_text_2d("[Up/Dn] Select   [A] Buy Item   [B / SELECT] Close",
                        px + pw * 0.5, py + ph - 16, gl.f_micro, (255, 225, 135), align="center_both")

    def _draw_pause_menu(self, gl, human, soldiers: list, state: dict):
        gl.fill_rect_2d(0, 0, SCREEN_W, SCREEN_H, 0.02, 0.03, 0.06, 0.78)
        px, py, pw, ph = 54, 34, 532, 412
        gl.fill_rect_2d(px, py, pw, ph, 0.06, 0.08, 0.14, 0.96)
        gl.draw_rect_2d(px, py, pw, ph, 0.30, 0.65, 0.95, 0.95, t=2.0)

        gl.draw_text_2d(f"COUNTER-STRIKE 3D   •   CT {state['score_ct']} - {state['score_t']} T",
                        px + pw * 0.5, py + 20, gl.f_title, (255, 230, 130), align="center_both")

        # Left column: Menu options
        items = [
            "Resume Match",
            "Open Buy Menu",
            f"Switch Team  (Current: {human.team})",
            f"Bot Skill:  {DIFFICULTIES[state['diff_idx']]['name']}",
            "Restart Match (0 - 0)",
            "Quit to muOS",
        ]
        sel = state["pause_sel"]
        y = py + 48
        for i, lbl in enumerate(items):
            bg = (0.20, 0.48, 0.80, 0.92) if i == sel else (0.10, 0.13, 0.21, 0.85)
            gl.fill_rect_2d(px + 16, y, 238, 32, *bg)
            gl.draw_text_2d(lbl, px + 26, y + 16, gl.f_h2, (255, 255, 255), align="left")
            y += 38

        # Right column: Live 5v5 K/D Scoreboard!
        sx = px + 268
        gl.fill_rect_2d(sx, py + 48, 248, 230, 0.08, 0.10, 0.17, 0.90)
        gl.draw_text_2d("SCOREBOARD (K / D)", sx + 10, py + 54, gl.f_micro, (180, 215, 245))
        ry = py + 72
        for team, col in ((TEAM_CT, (110, 195, 255)), (TEAM_T, (255, 190, 100))):
            team_list = sorted([s for s in soldiers if s.team == team], key=lambda x: (-x.kills, x.deaths))
            for s in team_list:
                tag = f"{s.name}{' *' if s.is_human else ''}"
                gl.draw_text_2d(tag, sx + 10, ry, gl.f_micro, (255, 255, 255) if s.is_human else col)
                gl.draw_text_2d(f"{s.kills:2d} / {s.deaths:2d}", sx + 238, ry, gl.f_micro, (220, 230, 240), align="right")
                ry += 19
            ry += 6

        # Controls summary at bottom
        gl.draw_text_2d("L-Stick Move | R-Stick Aim | R2/X Fire | L2 Scope/ADS | L1/R1 Weapons | A Jump | B Crouch",
                        px + pw * 0.5, py + ph - 52, gl.f_micro, (165, 215, 245), align="center")
        gl.draw_text_2d("Y Reload / Hold Plant or Defuse C4 | SELECT Buy Menu | START Pause | MENU+START Exit",
                        px + pw * 0.5, py + ph - 34, gl.f_micro, (165, 215, 245), align="center")
        gl.draw_text_2d("[Up/Dn] Select   [A] Confirm   [B / START] Resume",
                        px + pw * 0.5, py + ph - 14, gl.f_micro, (255, 225, 120), align="center")
