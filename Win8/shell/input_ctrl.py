#!/usr/bin/env python3
"""Input handling for Windows 8 Shell: USB/Stick Mouse, B+Stick Precision, Drag/Drop, Charms & D-Pad."""

import ctypes
import os
import time

from metro_gfx import SCREEN_H, SCREEN_W, SDL_Event, WIN8_THEMES, sdl
from shell.constants import (
    BTN_A,
    BTN_B,
    BTN_F,
    BTN_L1,
    BTN_L2,
    BTN_L3,
    BTN_R1,
    BTN_R2,
    BTN_SELECT,
    BTN_START,
    BTN_X,
    BTN_Y,
    WIN8_FROM_BOOT_FLAG,
)


class ShellInputMixin:
    """Single-responsibility input controller for Windows 8 Start Screen and active Metro apps."""

    def _on_mouse_move(self, x: float, y: float):
        self.mx = max(0.0, min(SCREEN_W - 1.0, float(x)))
        self.my = max(0.0, min(SCREEN_H - 1.0, float(y)))
        self.mouse_active = True

        # Windows 8 Right-Edge Hot Corner slides out the Charms Bar!
        if self.drag_idx == -1 and self.trans is None:
            if self.mx >= SCREEN_W - 6 and not self.charms_open:
                self.charms_open = True
            elif self.charms_open and self.mx < SCREEN_W - 110:
                self.charms_open = False

        # Drag-and-Drop Tile Rearrangement with Live Elastic Reflow!
        if self.active_app_id is None and (self.drag_arm is not None or self.drag_idx != -1):
            if self.drag_idx == -1 and self.drag_arm is not None:
                dx = self.mx - self.drag_arm["sx"]
                dy = self.my - self.drag_arm["sy"]
                if dx * dx + dy * dy >= 64.0:  # 8px drag threshold
                    idx = self.drag_arm["idx"]
                    if 0 <= idx < len(self.tiles):
                        self.drag_idx = idx
                        t = self.tiles[idx]
                        self.drag_off = (self.mx - (t["ax"] - self.scroll_x), self.my - t["ay"])
                        self.appbar_open = False
            if self.drag_idx != -1 and 0 <= self.drag_idx < len(self.tiles):
                t = self.tiles[self.drag_idx]
                t["ax"] = self.mx - self.drag_off[0] + self.scroll_x
                t["ay"] = self.my - self.drag_off[1]
                px = self.mx + self.scroll_x
                py = self.my
                for oi, ot in enumerate(self.tiles):
                    if oi == self.drag_idx:
                        continue
                    if ot["tx"] <= px < ot["tx"] + ot["tw"] and ot["ty"] <= py < ot["ty"] + ot["th"]:
                        t["group"] = ot.get("group", t.get("group", "Essentials"))
                        self.tiles[self.drag_idx], self.tiles[oi] = self.tiles[oi], self.tiles[self.drag_idx]
                        self.drag_idx = oi
                        self.sel_idx = oi
                        self.layout_tiles(snap=False)
                        break

    def _on_mouse_down(self, mbtn: int, mx: int, my: int):
        if self.trans is not None:
            return

        # 1. Charms Bar hits (highest priority when visible)
        if self.charms_anim > 0.35:
            for x1, y1, x2, y2, cid in self.charms_hits:
                if x1 <= mx < x2 and y1 <= my < y2:
                    self.charms_open = False
                    if cid == "start":
                        self.close_app()
                    elif cid == "games":
                        self.launch_entry_id("games")
                    elif cid == "muos":
                        self.request_muos_action("launcher")
                    elif cid == "muos_cfg":
                        self.request_muos_action("config")
                    elif cid == "reboot":
                        self.request_muos_action("reboot")
                    elif cid == "shutdown":
                        self.request_muos_action("shutdown")
                    return

        # 2. Active full-screen Metro App
        if self.active_app_id is not None:
            if mbtn == 1:
                self.apps[self.active_app_id].on_click(mx, my)
            elif mbtn == 3:
                self.close_app()
            return

        # 3. Bottom App Bar hits (Resize / Live / Unpin / Theme)
        if self.appbar_anim > 0.35 and my >= SCREEN_H - 72:
            for x1, y1, x2, y2, act in self.appbar_hits:
                if x1 <= mx < x2 and y1 <= my < y2:
                    ti = self.appbar_tile_idx
                    if act in ("small", "medium", "wide", "large"):
                        self.resize_tile(ti, act)
                    elif act == "toggle_live" and 0 <= ti < len(self.tiles):
                        self.tiles[ti]["live"] = not self.tiles[ti]["live"]
                        self.save_state()
                        self.show_toast(f"Live Tile: {'ON' if self.tiles[ti]['live'] else 'OFF'}")
                    elif act == "unpin":
                        self.unpin_tile(ti)
                    elif act == "allapps":
                        self.appbar_open = False
                        self.launch_entry_id("allapps")
                    elif act == "theme":
                        self.theme_idx = (self.theme_idx + 1) % len(WIN8_THEMES)
                        self.save_state()
                        self.show_toast(f"Theme: {WIN8_THEMES[self.theme_idx][0]}")
                    return
            return

        # 4. Header hits (All Apps pill, Charms pill)
        for x1, y1, x2, y2, hact in self.header_hits:
            if x1 <= mx < x2 and y1 <= my < y2 and mbtn == 1:
                if hact == "allapps":
                    self.launch_entry_id("allapps")
                elif hact == "charms":
                    self.charms_open = not self.charms_open
                return

        # 5. Start Screen Tiles
        idx = self._tile_at(mx, my)
        if idx != -1:
            self.sel_idx = idx
            if mbtn == 3:
                self.appbar_tile_idx = idx
                self.appbar_open = True
                return
            if mbtn == 1:
                self.tiles[idx]["press"] = 1.0
                self.drag_arm = {"idx": idx, "sx": mx, "sy": my}
        else:
            self.appbar_open = False
            self.charms_open = False

    def _on_mouse_up(self, mbtn: int, mx: int, my: int):
        if mbtn != 1:
            return
        if self.drag_idx != -1:
            self.drag_idx = -1
            self.drag_arm = None
            self.layout_tiles(snap=False)
            self.save_state()
            self.show_toast("Tile position saved", 1.2)
            return
        if self.drag_arm is not None:
            idx = self.drag_arm["idx"]
            self.drag_arm = None
            if self.active_app_id is None and 0 <= idx < len(self.tiles):
                self.launch_tile(idx)

    def _on_dpad(self, dx: int, dy: int):
        if self.trans is not None:
            return
        if self.active_app_id is not None:
            self.apps[self.active_app_id].on_dpad(dx, dy)
            return
        if not self.tiles:
            return
        cur = self.tiles[self.sel_idx]
        cx, cy = cur["tx"] + cur["tw"] * 0.5, cur["ty"] + cur["th"] * 0.5
        best_i, best_score = -1, 1e12
        for i, t in enumerate(self.tiles):
            if i == self.sel_idx:
                continue
            tx, ty = t["tx"] + t["tw"] * 0.5, t["ty"] + t["th"] * 0.5
            vx, vy = tx - cx, ty - cy
            if dx > 0 and vx <= 12: continue
            if dx < 0 and vx >= -12: continue
            if dy > 0 and vy <= 12: continue
            if dy < 0 and vy >= -12: continue
            primary = abs(vx) if dx != 0 else abs(vy)
            ortho = abs(vy) if dx != 0 else abs(vx)
            sc = primary + ortho * 2.2
            if sc < best_score:
                best_score = sc
                best_i = i
        if best_i != -1:
            self.sel_idx = best_i
            self._ensure_sel_visible()
        elif dx != 0:
            self.target_scroll_x = max(0.0, min(self.max_scroll_x, self.target_scroll_x + dx * 160))

    def poll_inputs(self) -> float:
        now = time.time()
        dt = max(0.001, min(0.05, now - self.last_frame_t))
        self.last_frame_t = now

        ev = SDL_Event()
        while sdl.SDL_PollEvent(ctypes.byref(ev)):
            self.dirty = True
            etype = int.from_bytes(ev.raw[0:4], "little")
            # Wake cleanly from active Screensaver on any button press / click (after 0.45s grace)
            if self.screensaver.active:
                if etype in (0x100, 0x401, 0x603) and self.screensaver.fade_t >= 0.45:
                    self.screensaver.stop()
                    self.last_user_activity = now
                continue
            if etype in (0x400, 0x401, 0x403, 0x603):
                self.last_user_activity = now
            if etype == 0x100:
                self.running = False
            elif etype == 0x400:
                self._on_mouse_move(
                    int.from_bytes(ev.raw[20:24], "little", signed=True),
                    int.from_bytes(ev.raw[24:28], "little", signed=True),
                )
            elif etype == 0x401:
                mbtn = int(ev.raw[16])
                mx = int.from_bytes(ev.raw[20:24], "little", signed=True)
                my = int.from_bytes(ev.raw[24:28], "little", signed=True)
                self._on_mouse_move(mx, my)
                self._on_mouse_down(mbtn, mx, my)
            elif etype == 0x402:
                mbtn = int(ev.raw[16])
                mx = int.from_bytes(ev.raw[20:24], "little", signed=True)
                my = int.from_bytes(ev.raw[24:28], "little", signed=True)
                self._on_mouse_up(mbtn, mx, my)
            elif etype == 0x403:
                wy = int.from_bytes(ev.raw[20:24], "little", signed=True)
                if self.active_app_id is None and wy != 0:
                    self.target_scroll_x = max(0.0, min(self.max_scroll_x, self.target_scroll_x - wy * 95))
            elif etype == 0x603:  # JOYBUTTONDOWN
                btn = int(ev.raw[12])
                self.btn_held[btn] = True
                if (self.btn_held.get(BTN_F) and btn == BTN_START) or (self.btn_held.get(BTN_START) and btn == BTN_F):
                    self.running = False
                    continue
                if btn == BTN_B:
                    self.b_used_as_mod = False
                elif btn in (BTN_A, BTN_L3):
                    if self.btn_held.get(BTN_B):
                        self.b_used_as_mod = True
                    if self.mouse_active:
                        self._on_mouse_down(1, int(self.mx), int(self.my))
                    elif self.active_app_id is not None:
                        self.apps[self.active_app_id].on_button("A")
                    else:
                        self.launch_tile(self.sel_idx)
                elif btn == BTN_X:
                    if self.active_app_id is not None:
                        self.apps[self.active_app_id].on_button("X")
                    elif self.mouse_active:
                        self._on_mouse_down(3, int(self.mx), int(self.my))
                    else:
                        self.appbar_tile_idx = self.sel_idx
                        self.appbar_open = not self.appbar_open
                elif btn == BTN_Y:
                    if self.active_app_id is not None:
                        self.apps[self.active_app_id].on_button("Y")
                    else:
                        if 0 <= self.sel_idx < len(self.tiles):
                            order = ["small", "medium", "wide", "large"]
                            cur_s = self.tiles[self.sel_idx]["size"]
                            self.resize_tile(self.sel_idx, order[(order.index(cur_s) + 1) % len(order)])
                elif btn == BTN_L1:
                    if self.active_app_id is not None:
                        self.apps[self.active_app_id].on_button("L1")
                    else:
                        self.target_scroll_x = max(0.0, self.target_scroll_x - 220)
                elif btn == BTN_R1:
                    if self.active_app_id is not None:
                        self.apps[self.active_app_id].on_button("R1")
                    else:
                        self.charms_open = not self.charms_open
                elif btn == BTN_L2:
                    self.target_scroll_x = max(0.0, self.target_scroll_x - 260)
                elif btn == BTN_R2:
                    self.target_scroll_x = min(self.max_scroll_x, self.target_scroll_x + 260)
                elif btn == BTN_SELECT:
                    if self.active_app_id is None:
                        self.launch_entry_id("allapps")
                elif btn == BTN_START:
                    if self.active_app_id is not None:
                        self.close_app()
                    else:
                        self.charms_open = not self.charms_open
            elif etype == 0x604:  # JOYBUTTONUP
                btn = int(ev.raw[12])
                self.btn_held[btn] = False
                if btn == BTN_B:
                    was_mod = self.b_used_as_mod
                    self.b_used_as_mod = False
                    self.mouse_slow = False
                    if not was_mod:
                        if self.active_app_id is not None:
                            self.apps[self.active_app_id].on_button("B")
                        elif self.appbar_open:
                            self.appbar_open = False
                        elif self.charms_open:
                            self.charms_open = False
                        elif os.path.exists(WIN8_FROM_BOOT_FLAG):
                            self.show_toast("Use Charms [R1] -> muOS or Power", 2.0)
                        elif now < self.exit_confirm_until:
                            self.running = False
                        else:
                            self.exit_confirm_until = now + 2.2
                            self.show_toast("Press B again to Exit MuOS Live Tiles (or F+START)", 2.2)
                elif btn in (BTN_A, BTN_L3):
                    if self.drag_arm is not None or self.drag_idx != -1:
                        self._on_mouse_up(1, int(self.mx), int(self.my))

        # D-Pad & Left/Right Analog Sticks
        dx, dy = 0, 0
        b_held = bool(self.btn_held.get(BTN_B))
        if self.joy:
            hat = sdl.SDL_JoystickGetHat(self.joy, 0)
            if hat & 1: dy = -1
            elif hat & 4: dy = 1
            elif hat & 8: dx = -1
            elif hat & 2: dx = 1

            if self.joy_axes >= 2:
                ax0 = sdl.SDL_JoystickGetAxis(self.joy, 0)
                ax1 = sdl.SDL_JoystickGetAxis(self.joy, 1)
                dz = 4500.0
                mag = (ax0 * ax0 + ax1 * ax1) ** 0.5
                if mag > dz:
                    self.last_user_activity = now
                    if self.screensaver.active and self.screensaver.fade_t >= 0.45:
                        self.screensaver.stop()
                        return dt
                    norm = min(1.0, (mag - dz) / (32767.0 - dz))
                    ux, uy = ax0 / mag, ax1 / mag
                    if b_held:
                        self.b_used_as_mod = True
                        self.mouse_slow = True
                        spd = 82.0 * (norm ** 1.15)
                    else:
                        self.mouse_slow = False
                        spd = 380.0 * (norm ** 1.4)
                    self._on_mouse_move(self.mx + ux * spd * dt, self.my + uy * spd * dt)
                    self.dirty = True
                else:
                    self.mouse_slow = bool(b_held and self.b_used_as_mod)

            if self.joy_axes >= 4 and self.active_app_id is None:
                rx = sdl.SDL_JoystickGetAxis(self.joy, 2)
                if abs(rx) > 9000:
                    self.target_scroll_x = max(0.0, min(self.max_scroll_x, self.target_scroll_x + (rx / 32767.0) * 440.0 * dt))
                    self.dirty = True

        cur = (dx, dy)
        if cur != (0, 0):
            self.last_user_activity = now
            if self.screensaver.active:
                if self.screensaver.fade_t >= 0.45:
                    self.screensaver.stop()
                return dt
            self.mouse_active = False
            if cur != self.dpad_dir:
                self.dpad_dir = cur
                self.dpad_next_rep = now + 0.25
                self._on_dpad(dx, dy)
                self.dirty = True
            elif now >= self.dpad_next_rep:
                self.dpad_next_rep = now + 0.095
                self._on_dpad(dx, dy)
                self.dirty = True
        else:
            self.dpad_dir = (0, 0)

        return dt
