#!/usr/bin/env python3
"""
Sea Simulator — Realistic Top-Down Pixel Ocean Simulation (GLES2 / Mali-G31) for Anbernic RG35XX H.

Controls:
  Left Stick         : Glide water cursor & leave trailing ripples
  [A]                : Splash ripple ring at cursor
  Hold [X]           : Stir a swirling whirlpool eddy
  [Y]                : Trigger rolling rogue swell surge
  [L1/R1] or [L/R]   : Switch Sea Scene (Tropical/Sunset/Biolum Cove, Deep Pacific, Stormy Atlantic, Biolum Sea)
  [D-Pad Up/Down]    : Adjust Wave Intensity / Chop (20%..100%)
  [L2/R2]            : Cycle Pixel Scale (1x Native 640x480 .. 4x Chunky Pixel)
  [SELECT]           : Toggle Ambient Ocean Surf Audio ON/OFF
  [START]            : Toggle / Pin HUD Overlay (auto-hides after 3s)
  [B] / [F]          : Exit
"""

import ctypes
import json
import os
import signal
import sys
import time

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from sea_core.constants import (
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
    PIXEL_SCALES,
    SCREEN_H,
    SCREEN_W,
    STATE_PATH,
)
from sea_core.gl_engine import SDL_Event, SeaGLEngine, sdl
from sea_core.ocean_sim import OceanSimulation
from sea_core.surf_audio import OceanSurfAudio
from sea_core.themes import SeaThemeRegistry


class SeaSimulatorApp:
    def __init__(self):
        self.cfg = self._load_cfg()
        self.themes = SeaThemeRegistry.all_themes()
        saved_tid = self.cfg.get("theme_id", "tropical_cove")
        self.theme_idx = next((i for i, th in enumerate(self.themes) if th.theme_id == saved_tid), 0)
        self.pixel_idx = int(self.cfg.get("pixel_idx", 0)) % len(PIXEL_SCALES)
        self.audio_on = bool(self.cfg.get("audio_on", True))

        self.gl = SeaGLEngine(create_window=True)
        self.joy = sdl.SDL_JoystickOpen(0) if sdl.SDL_NumJoysticks() > 0 else None
        self.joy_axes = sdl.SDL_JoystickNumAxes(self.joy) if self.joy else 0

        chop_init = float(self.cfg.get("chop", self.themes[self.theme_idx].chop_default))
        self.sim = OceanSimulation(chop=chop_init)
        self.audio = OceanSurfAudio(enabled=self.audio_on)

        self.running = True
        self.dpad_prev = (0, 0)
        self.hud_pinned = False
        self.hud_until = time.time() + 4.0
        self.toast = ""
        self.toast_until = 0.0
        self.fps_ema = 60.0

    def _load_cfg(self) -> dict:
        try:
            if os.path.isfile(STATE_PATH):
                with open(STATE_PATH, "r", encoding="utf-8") as f:
                    return json.load(f)
        except Exception:
            pass
        return {}

    def _save_cfg(self):
        data = {
            "theme_id": self.themes[self.theme_idx].theme_id,
            "pixel_idx": self.pixel_idx,
            "chop": round(self.sim.chop, 2),
            "audio_on": self.audio.enabled,
        }
        try:
            tmp = STATE_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            os.replace(tmp, STATE_PATH)
        except OSError:
            pass

    def _poke_hud(self, msg: str = "", dur: float = 3.2):
        now = time.time()
        self.hud_until = max(self.hud_until, now + dur)
        if msg:
            self.toast = msg
            self.toast_until = now + min(dur, 2.4)

    def _switch_theme(self, delta: int):
        self.theme_idx = (self.theme_idx + delta) % len(self.themes)
        th = self.themes[self.theme_idx]
        self.sim.set_chop(th.chop_default)
        self._save_cfg()
        self._poke_hud(f"Sea Biome: {th.name}")

    def _switch_pixel_scale(self, delta: int):
        self.pixel_idx = (self.pixel_idx + delta) % len(PIXEL_SCALES)
        _, lbl = PIXEL_SCALES[self.pixel_idx]
        self._save_cfg()
        self._poke_hud(f"Resolution: {lbl}")

    def _handle_button_down(self, btn: int):
        if btn in (BTN_B, BTN_F):
            self.running = False
        elif btn == BTN_A:
            self.sim.spawn_ripple(self.sim.cur_x, self.sim.cur_y, amp=1.15)
        elif btn == BTN_X:
            self.sim.vortex_hold = True
        elif btn == BTN_Y:
            self.sim.trigger_rogue_swell()
            self._poke_hud("Rogue Swell Surge!", 1.8)
        elif btn == BTN_L1:
            self._switch_theme(-1)
        elif btn == BTN_R1:
            self._switch_theme(1)
        elif btn == BTN_L2:
            self._switch_pixel_scale(-1)
        elif btn == BTN_R2:
            self._switch_pixel_scale(1)
        elif btn == BTN_SELECT:
            en = self.audio.toggle()
            self._save_cfg()
            self._poke_hud(f"Ocean Surf Audio: {'ON' if en else 'OFF'}")
        elif btn == BTN_START:
            self.hud_pinned = not self.hud_pinned
            self.hud_until = time.time() + (9999.0 if self.hud_pinned else 0.0)

    def _handle_button_up(self, btn: int):
        if btn == BTN_X:
            self.sim.vortex_hold = False

    def _poll_inputs(self, dt: float):
        ev = SDL_Event()
        while sdl.SDL_PollEvent(ctypes.byref(ev)):
            etype = int.from_bytes(ev.raw[0:4], "little")
            if etype == 0x100:  # SDL_QUIT
                self.running = False
            elif etype == 0x603:  # SDL_JOYBUTTONDOWN
                self._handle_button_down(int(ev.raw[12]))
            elif etype == 0x604:  # SDL_JOYBUTTONUP
                self._handle_button_up(int(ev.raw[12]))

        if self.joy:
            hat = sdl.SDL_JoystickGetHat(self.joy, 0)
            dx = -1 if (hat & 8) else (1 if (hat & 2) else 0)
            dy = -1 if (hat & 1) else (1 if (hat & 4) else 0)
            cur = (dx, dy)
            if cur != (0, 0) and cur != self.dpad_prev:
                if dx != 0:
                    self._switch_theme(dx)
                elif dy == -1:
                    c = self.sim.step_chop(0.10)
                    self._save_cfg()
                    self._poke_hud(f"Wave Intensity: {int(round(c * 100))}%", 2.0)
                elif dy == 1:
                    c = self.sim.step_chop(-0.10)
                    self._save_cfg()
                    self._poke_hud(f"Wave Intensity: {int(round(c * 100))}%", 2.0)
            self.dpad_prev = cur

            # Left analog stick glides across the sea leaving trailing ripples
            if self.joy_axes >= 2:
                ax = sdl.SDL_JoystickGetAxis(self.joy, 0) / 32767.0
                ay = -sdl.SDL_JoystickGetAxis(self.joy, 1) / 32767.0  # OpenGL UV Y goes up
                if abs(ax) < 0.16:
                    ax = 0.0
                if abs(ay) < 0.16:
                    ay = 0.0
                if ax != 0.0 or ay != 0.0:
                    self.sim.move_cursor(ax, ay, dt)

    def _render_hud(self, now: float):
        alpha = 1.0 if self.hud_pinned else max(0.0, min(1.0, (self.hud_until - now) * 1.4))
        if alpha <= 0.02:
            return

        th = self.themes[self.theme_idx]
        _, px_lbl = PIXEL_SCALES[self.pixel_idx]
        g = self.gl
        g.begin_hud()

        # Sleek translucent top telemetry ribbon
        g.hud_rect(12, 10, SCREEN_W - 24, 46, (0.03, 0.07, 0.12, 0.72 * alpha))
        g.hud_rect(12, 55, SCREEN_W - 24, 1, (0.35, 0.85, 0.96, 0.45 * alpha))
        g.hud_text(f"Sea Simulator  •  {th.name}", 24, 16, g.f_h1, (0.94, 0.98, 1.0, alpha))
        g.hud_text(th.subtitle, 24, 38, g.f_micro, (0.62, 0.86, 0.94, 0.92 * alpha))

        rt1 = f"CHOP {int(round(self.sim.chop * 100))}%  •  {px_lbl.split()[0]}  •  {int(round(self.fps_ema))} FPS"
        rt2 = f"SURF AUDIO: {'ON' if self.audio.enabled else 'OFF'}"
        g.hud_text(rt1, SCREEN_W - 24, 17, g.f_micro, (0.88, 0.96, 1.0, alpha), align="right")
        g.hud_text(
            rt2, SCREEN_W - 24, 35, g.f_micro,
            (0.32, 0.92, 0.72, alpha) if self.audio.enabled else (0.70, 0.75, 0.82, alpha),
            align="right",
        )

        # Toast pill if active
        if self.toast and now < self.toast_until:
            ta = min(alpha, max(0.0, min(1.0, (self.toast_until - now) * 2.0)))
            g.hud_rect(SCREEN_W * 0.5 - 140, 66, 280, 26, (0.02, 0.09, 0.16, 0.78 * ta))
            g.hud_text(self.toast, SCREEN_W * 0.5, 72, g.f_micro, (0.92, 0.99, 1.0, ta), align="center")

        # Bottom controls legend
        g.hud_rect(12, SCREEN_H - 34, SCREEN_W - 24, 24, (0.03, 0.07, 0.12, 0.70 * alpha))
        legend = "[Stick] Stir  [A] Ripple  [Hold X] Eddy  [Y] Swell  [L1/R1] Biome  [Up/Dn] Chop  [L2/R2] Pixel  [SEL] Audio  [ST] HUD  [B] Exit"
        g.hud_text(legend, SCREEN_W * 0.5, SCREEN_H - 28, g.f_micro, (0.84, 0.94, 0.98, alpha), align="center")
        g.end_hud()

    def run(self):
        def _stop(_sig, _frame):
            self.running = False

        signal.signal(signal.SIGTERM, _stop)
        signal.signal(signal.SIGINT, _stop)

        last_t = time.perf_counter()
        try:
            while self.running:
                now_pc = time.perf_counter()
                dt = max(0.004, min(0.05, now_pc - last_t))
                last_t = now_pc
                self.fps_ema = self.fps_ema * 0.90 + (1.0 / dt) * 0.10

                self._poll_inputs(dt)
                if not self.running:
                    break

                self.sim.update(dt)
                self.audio.set_intensity(self.sim.effective_surf_intensity())

                th = self.themes[self.theme_idx]
                px_scale = PIXEL_SCALES[self.pixel_idx][0]
                self.gl.render_ocean(self.sim, th, px_scale)
                self._render_hud(time.time())
                self.gl.present()
        finally:
            self._save_cfg()
            self.audio.shutdown()
            if self.joy:
                sdl.SDL_JoystickClose(self.joy)
            self.gl.shutdown()


def main():
    SeaSimulatorApp().run()


if __name__ == "__main__":
    main()
