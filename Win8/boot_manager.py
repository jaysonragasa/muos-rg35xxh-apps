#!/usr/bin/env python3
"""
Windows 8 Blue Metro Dual-Boot Manager ("Choose an operating system")
for Anbernic RG35XX H (muOS).

Displays an authentic Windows 8 blue boot menu at startup allowing you to choose:
  - Windows 8 (Metro Live Tiles, Weather, News, Games & Apps)
  - MustardOS (Stock muOS Retro Gaming Frontend)
  - Windows 3.1 (if installed)

Writes the selected OS key ("win8" | "muos" | "win31") to /tmp/boot_choice
and exits cleanly so /opt/muos/script/mux/frontend.sh launches it immediately.
"""

import ctypes
import json
import math
import os
import signal
import sys
import time

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from metro_gfx import (
    MetroGFX, SDL_Event, sdl, SCREEN_W, SCREEN_H,
    ease_out_quint, clamp01,
)

CFG_PATH = os.path.join(APP_DIR, "boot_manager.json")
CHOICE_OUT = "/tmp/boot_choice"
WIN31_LAUNCHER = "/mnt/mmc/MUOS/application/Windows 3.1/mux_launch.sh"

# RG35XX H muOS-Keys button indices
BTN_A      = 3
BTN_B      = 4
BTN_Y      = 5
BTN_X      = 6
BTN_SELECT = 9
BTN_START  = 10
BTN_F      = 11
BTN_L3     = 12


class Win8BootManager:
    def __init__(self):
        self.gfx = MetroGFX()
        self.joy = sdl.SDL_JoystickOpen(0) if sdl.SDL_NumJoysticks() > 0 else None
        self.joy_axes = sdl.SDL_JoystickNumAxes(self.joy) if self.joy else 0

        self.entries = [
            {
                "id": "win8",
                "name": "MuOS Live Tiles",
                "desc": "Modern UI • Live Tiles, Weather, News, MuBox Games & Anbernic Apps",
                "icon": "allapps",
                "accent": (27, 161, 226),
            },
            {
                "id": "muos",
                "name": "MustardOS (muOS)",
                "desc": "Stock Retro Gaming Frontend, Emulators & System Settings",
                "icon": "muos",
                "accent": (224, 158, 22),
            },
        ]
        if os.path.isfile(WIN31_LAUNCHER):
            self.entries.append({
                "id": "win31",
                "name": "Windows 3.1",
                "desc": "Classic 1992 KRNL386 Multitasking Desktop & Microsoft SkiFree",
                "icon": "allapps",
                "accent": (0, 128, 128),
            })

        self.default_id = "win8"
        self.timeout_sec = 5  # 5 | 10 | 0 (off)
        self._load_cfg()

        self.sel = 0
        for i, e in enumerate(self.entries):
            if e["id"] == self.default_id:
                self.sel = i
                break

        self.timer_paused = (self.timeout_sec <= 0)
        self.countdown = float(self.timeout_sec)
        self.anim_t = 0.0
        self.chosen_id = None
        self.running = True

        self.mx = float(SCREEN_W // 2)
        self.my = float(SCREEN_H // 2)
        self.mouse_active = False
        self.dpad_dir = (0, 0)
        self.hits = []
        self.toast = ""
        self.toast_until = 0.0

    def _load_cfg(self):
        try:
            if os.path.exists(CFG_PATH):
                with open(CFG_PATH, "r", encoding="utf-8") as f:
                    d = json.load(f)
                self.default_id = d.get("default_id", "win8")
                self.timeout_sec = int(d.get("timeout_sec", 5))
        except Exception:
            pass

    def _save_cfg(self):
        try:
            tmp = CFG_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"default_id": self.default_id, "timeout_sec": self.timeout_sec}, f, indent=2)
            os.replace(tmp, CFG_PATH)
        except Exception:
            pass

    def _show_toast(self, msg: str):
        self.toast = msg
        self.toast_until = time.time() + 1.8

    def _choose(self, os_id: str):
        self.chosen_id = os_id
        self.running = False

    def _pause_timer(self):
        self.timer_paused = True

    def poll_inputs(self, dt: float):
        ev = SDL_Event()
        while sdl.SDL_PollEvent(ctypes.byref(ev)):
            etype = int.from_bytes(ev.raw[0:4], "little")
            if etype == 0x100:
                self._choose("muos")
            elif etype == 0x400:
                self.mx = float(int.from_bytes(ev.raw[20:24], "little", signed=True))
                self.my = float(int.from_bytes(ev.raw[24:28], "little", signed=True))
                self.mouse_active = True
                self._pause_timer()
            elif etype == 0x401:
                mbtn = int(ev.raw[16])
                mx = int.from_bytes(ev.raw[20:24], "little", signed=True)
                my = int.from_bytes(ev.raw[24:28], "little", signed=True)
                self.mx, self.my, self.mouse_active = float(mx), float(my), True
                self._pause_timer()
                if mbtn == 1:
                    self._on_click(mx, my)
            elif etype == 0x603:  # JOYBUTTONDOWN
                btn = int(ev.raw[12])
                self._pause_timer()
                if btn in (BTN_A, BTN_L3, BTN_START):
                    self._choose(self.entries[self.sel]["id"])
                elif btn == BTN_B:
                    # Quick fail-safe: B boots stock MustardOS immediately!
                    self._choose("muos")
                elif btn == BTN_Y:
                    self.default_id = self.entries[self.sel]["id"]
                    self._save_cfg()
                    self._show_toast(f"Default OS set to {self.entries[self.sel]['name']}")
                elif btn == BTN_X:
                    nxt = {5: 10, 10: 0, 0: 5}.get(self.timeout_sec, 5)
                    self.timeout_sec = nxt
                    self._save_cfg()
                    self._show_toast(f"Auto-Boot Timer: {f'{nxt}s' if nxt else 'OFF'}")

        if self.joy:
            hat = sdl.SDL_JoystickGetHat(self.joy, 0)
            dy = -1 if (hat & 1) else (1 if (hat & 4) else 0)
            if dy != 0 and self.dpad_dir != (0, dy):
                self.dpad_dir = (0, dy)
                self.sel = (self.sel + dy) % len(self.entries)
                self._pause_timer()
            elif dy == 0:
                self.dpad_dir = (0, 0)

            if self.joy_axes >= 2:
                ax0 = sdl.SDL_JoystickGetAxis(self.joy, 0)
                ax1 = sdl.SDL_JoystickGetAxis(self.joy, 1)
                mag = (ax0 * ax0 + ax1 * ax1) ** 0.5
                if mag > 6000:
                    self._pause_timer()
                    self.mouse_active = True
                    self.mx = max(0.0, min(SCREEN_W - 1.0, self.mx + (ax0 / 32767.0) * 320.0 * dt))
                    self.my = max(0.0, min(SCREEN_H - 1.0, self.my + (ax1 / 32767.0) * 320.0 * dt))

    def _on_click(self, mx: int, my: int):
        for x1, y1, x2, y2, kind, val in reversed(self.hits):
            if x1 <= mx < x2 and y1 <= my < y2:
                if kind == "os":
                    self.sel = val
                    self._choose(self.entries[val]["id"])
                elif kind == "set_def":
                    self.default_id = self.entries[self.sel]["id"]
                    self._save_cfg()
                    self._show_toast(f"Default OS set to {self.entries[self.sel]['name']}")
                elif kind == "timer":
                    nxt = {5: 10, 10: 0, 0: 5}.get(self.timeout_sec, 5)
                    self.timeout_sec = nxt
                    self._save_cfg()
                    self._show_toast(f"Auto-Boot Timer: {f'{nxt}s' if nxt else 'OFF'}")
                return

    def render(self):
        g = self.gfx
        self.hits = []
        g.clear(0, 92, 168)
        # Authentic Windows 8 Blue Boot Manager gradient
        g.fill_vgrad(0, 0, SCREEN_W, SCREEN_H, (0, 106, 186), (0, 74, 140), steps=20)

        ep = ease_out_quint(clamp01(self.anim_t / 0.35))
        ex = int((1.0 - ep) * 40)

        # Header
        g.draw_text("Choose an operating system", 48 + ex, 38, g.f_title, (255, 255, 255))
        g.draw_text("Anbernic RG35XX H  •  MuOS Live Tiles Boot Manager", 50 + ex, 76, g.f_small, (195, 228, 255))

        # OS Selection Cards
        y = 114
        card_h = 84
        for i, e in enumerate(self.entries):
            sel = (i == self.sel)
            is_def = (e["id"] == self.default_id)
            cx = 48 + ex
            cw = SCREEN_W - 96
            g.fill_rect(cx, y, cw, card_h, (255, 255, 255), 42 if sel else 18)
            if sel:
                g.draw_rect(cx, y, cw, card_h, (255, 255, 255), 255, thick=2)
            else:
                g.draw_rect(cx, y, cw, card_h, (255, 255, 255), 65, thick=1)

            # Iconic Square Metro OS Badge on left
            g.fill_rect(cx + 12, y + 12, 60, 60, e["accent"], 255)
            g.draw_metro_icon(e["icon"], cx + 42, y + 42, 30, self.anim_t)

            g.draw_text(e["name"], cx + 88, y + 18, g.f_h1, (255, 255, 255))
            g.draw_text(e["desc"], cx + 88, y + 48, g.f_small, (215, 238, 255), max_w=cw - 104)

            if is_def:
                g.fill_rect(cx + cw - 86, y + 14, 72, 20, (0, 52, 102), 185)
                g.draw_text("DEFAULT", cx + cw - 50, y + 24, g.f_micro, (150, 230, 255), align="center_both")

            self.hits.append((cx, y, cx + cw, y + card_h, "os", i))
            y += card_h + 12

        # Bottom Controls & Live Auto-Boot Countdown Bar
        by = SCREEN_H - 76
        if not self.timer_paused and self.timeout_sec > 0:
            def_name = next((e["name"] for e in self.entries if e["id"] == self.default_id), "MuOS Live Tiles")
            sec_left = max(1, int(math.ceil(self.countdown)))
            g.draw_text(f"Starting {def_name} in {sec_left}s...  (Move D-Pad to pause)",
                        48, by, g.f_body, (225, 242, 255))
            frac = clamp01(self.countdown / float(self.timeout_sec))
            g.fill_rect(48, by + 22, SCREEN_W - 96, 5, (255, 255, 255), 45)
            g.fill_rect(48, by + 22, int((SCREEN_W - 96) * frac), 5, (255, 255, 255), 230)
        else:
            g.draw_text("Auto-boot paused  •  Press [A] to boot selected OS",
                        48, by + 4, g.f_body, (225, 242, 255))

        # Action pills
        g.fill_rect(48, SCREEN_H - 38, 152, 24, (255, 255, 255), 28)
        g.draw_text("[Y] Set as Default", 124, SCREEN_H - 26, g.f_micro, (255, 255, 255), align="center_both")
        self.hits.append((48, SCREEN_H - 38, 200, SCREEN_H - 14, "set_def", None))

        tlbl = f"[X] Timer: {self.timeout_sec}s" if self.timeout_sec else "[X] Timer: OFF"
        g.fill_rect(210, SCREEN_H - 38, 128, 24, (255, 255, 255), 28)
        g.draw_text(tlbl, 274, SCREEN_H - 26, g.f_micro, (255, 255, 255), align="center_both")
        self.hits.append((210, SCREEN_H - 38, 338, SCREEN_H - 14, "timer", None))

        g.draw_text("[A] Boot   [B] MustardOS", SCREEN_W - 48, SCREEN_H - 26, g.f_micro,
                    (205, 232, 255), align="right")

        if time.time() < self.toast_until and self.toast:
            tw, _ = g.measure_text(self.toast, g.f_sbold)
            pw = min(SCREEN_W - 40, tw + 24)
            px = SCREEN_W - pw - 20
            g.fill_rect(px, 16, pw, 28, (12, 24, 42), 230)
            g.fill_rect(px, 16, 4, 28, (120, 220, 255))
            g.draw_text(self.toast, px + 12, 23, g.f_sbold, (255, 255, 255))

        if self.mouse_active:
            g.draw_cursor(int(self.mx), int(self.my))
        g.present()

    def run(self) -> str:
        def _sig(_s, _f):
            self._choose("muos")
        signal.signal(signal.SIGTERM, _sig)
        signal.signal(signal.SIGINT, _sig)

        last_t = time.time()
        try:
            while self.running:
                now = time.time()
                dt = max(0.001, min(0.05, now - last_t))
                last_t = now
                self.anim_t += dt

                self.poll_inputs(dt)
                if not self.timer_paused and self.timeout_sec > 0:
                    self.countdown -= dt
                    if self.countdown <= 0.0:
                        self._choose(self.default_id)
                        break

                self.render()
                el = time.time() - now
                if el < 0.016:
                    time.sleep(0.016 - el)
        finally:
            if self.joy:
                sdl.SDL_JoystickClose(self.joy)
            self.gfx.shutdown_sdl()

        choice = self.chosen_id or "muos"
        try:
            with open(CHOICE_OUT, "w", encoding="utf-8") as f:
                f.write(choice + "\n")
        except Exception:
            pass
        return choice


def main():
    Win8BootManager().run()


if __name__ == "__main__":
    main()
