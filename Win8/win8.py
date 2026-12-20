#!/usr/bin/env python3
"""
Windows 8 Metro / Modern UI Shell Orchestrator for Anbernic RG35XX H (640x480 @ 60 FPS).

Modular SOLID Architecture:
  - shell/constants.py  : Paths, RG35XX H button indices, tile grid geometry
  - shell/telemetry.py  : CPU / RAM / battery / thermal telemetry & photo scanning
  - shell/tiles.py      : Start Screen tiles, state persistence & 2D bin-packing layout
  - shell/launcher.py   : Metro app launch/close, external muOS app/ROM handoff & dual-boot
  - shell/input_ctrl.py : USB/stick mouse, B+Stick slow mode, drag-and-drop, Charms & D-Pad
  - shell/renderer.py   : Live Tile animations, Start Screen, App Bar, Charms & transitions
  - apps/               : Built-in Metro apps registered via @MetroAppRegistry.register
  - screensavers/       : Pluggable screensavers registered via @ScreenSaverRegistry.register
"""

import math
import os
import signal
import sys
import time

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from apps import create_builtin_apps
from feeds import NewsService, WeatherService, discover_anbernic_apps
from metro_gfx import MetroGFX, SCREEN_H, SCREEN_W, sdl
from nt_kernel import NTKernel
from screensavers import ScreenSaverHost
from shell.constants import *  # noqa: F401,F403
from shell.input_ctrl import ShellInputMixin
from shell.launcher import AppLauncherMixin
from shell.renderer import ShellRendererMixin
from shell.telemetry import SystemTelemetryMixin
from shell.tiles import TileManagerMixin


class Win8Shell(
    SystemTelemetryMixin,
    TileManagerMixin,
    AppLauncherMixin,
    ShellInputMixin,
    ShellRendererMixin,
):
    """Thin Windows 8 Start Screen + Live Tile Animation + Metro App Host coordinator."""

    def __init__(self):
        self.running = True
        self.gfx = MetroGFX()
        self.joy = sdl.SDL_JoystickOpen(0) if sdl.SDL_NumJoysticks() > 0 else None
        self.joy_axes = sdl.SDL_JoystickNumAxes(self.joy) if self.joy else 0

        self.theme_idx = 0
        self.bg_image_path = ""
        self.ss_cfg = {
            "kind": "maze3d",
            "timeout": 120,
            "speed": 1.0,
            "maze_style": "brick_swirl",
            "pipes_style": "classic",
            "matrix_theme": "reloaded",
            "aquarium_theme": "biolum",
            "starfield_mode": "normal",
            "text3d": "MuOS Live Tiles",
            "text3d_style": "Spin",
            "text3d_color": "rainbow",
        }
        self.kernel = NTKernel()
        self.screensaver = ScreenSaverHost(self)
        self.last_user_activity = time.time()
        self._last_render_ms = 0.0
        self.tiles = []
        self.group_headers = []
        self.anbernic_apps = discover_anbernic_apps()
        self.photo_paths = []
        self.scan_photos()

        # Smooth Animation & Camera State
        self.anim_t = 0.0
        self.entrance_t = 0.0
        self.scroll_x = 0.0
        self.target_scroll_x = 0.0
        self.max_scroll_x = 0.0
        self.sel_idx = 0

        # Live Async Services (Open-Meteo Weather + Live News RSS)
        self.weather = WeatherService()
        self.news = NewsService()
        self.load_state()
        if not self.tiles:
            self.reset_default_tiles(save=False)

        self.weather.refresh_async()
        self.news.refresh_async()

        # Built-in Metro Apps (OCP registry)
        self.apps = create_builtin_apps(self)
        self.active_app_id = None
        self.trans = None

        # Bottom App Bar & Right Charms Bar Animations
        self.appbar_open = False
        self.appbar_anim = 0.0
        self.appbar_tile_idx = -1
        self.appbar_hits = []

        self.charms_open = False
        self.charms_anim = 0.0
        self.charms_hits = []

        # Drag-and-Drop Tile State
        self.drag_arm = None
        self.drag_idx = -1
        self.drag_off = (0.0, 0.0)
        self.drag_pos = (0.0, 0.0)

        # Mouse & Left Stick Pointer
        self.mx = float(SCREEN_W // 2)
        self.my = float(SCREEN_H // 2)
        self.mouse_active = False
        self.mouse_slow = False
        self.btn_held = {}
        self.b_used_as_mod = False
        self.dpad_dir = (0, 0)
        self.dpad_next_rep = 0.0
        self.last_frame_t = time.time()

        # System Telemetry
        self.sys_stats = {
            "batt": 100, "ram_used": 120, "ram_tot": 973,
            "sd_free": 40.0, "sd_tot": 50.0, "temp": 42,
            "cpu": 0.0, "cores": [0.0, 0.0, 0.0, 0.0],
            "cpu_hist": [0.0] * 40, "cpu_mhz": 0, "load1": 0.0,
        }
        self._prev_cpu_ticks = {}
        self.last_sys_poll = 0.0
        self._poll_sys_stats()

        self.toast_msg = ""
        self.toast_until = 0.0
        self.exit_confirm_until = 0.0
        self.header_hits = []
        self.dirty = True
        self.last_render_t = 0.0
        self._last_feed_sig = None

        self.layout_tiles(snap=True)
        self.trigger_entrance()

    def show_toast(self, msg: str, dur: float = 2.0):
        self.toast_msg = msg
        self.toast_until = time.time() + dur

    def update(self, dt: float):
        self.anim_t += dt
        if self.entrance_t > 0.0:
            self.entrance_t += dt
            if self.entrance_t > 1.8:
                self.entrance_t = 0.0

        now = time.time()
        poll_int = 0.75 if self.active_app_id in ("monitor", "taskmgr") else 2.5
        if now - self.last_sys_poll > poll_int:
            self._poll_sys_stats()
            self.last_sys_poll = now
            self.dirty = True

        self.kernel.tick(dt, self.active_app_id, self._last_render_ms)
        if self.screensaver.active:
            self.screensaver.update(dt)
            self.dirty = True
            return

        ss_to = int(self.ss_cfg.get("timeout", 120))
        if ss_to > 0 and self.ss_cfg.get("kind", "maze3d") != "off" and self.trans is None:
            if (now - self.last_user_activity) >= ss_to:
                self.screensaver.start()
                self.dirty = True
                return

        fsig = (getattr(self.weather, "last_updated", 0.0), getattr(self.news, "last_updated", 0.0))
        if fsig != self._last_feed_sig:
            self._last_feed_sig = fsig
            self.dirty = True

        scroll_k = 1.0 - math.exp(-13.0 * dt)
        self.scroll_x += (self.target_scroll_x - self.scroll_x) * scroll_k

        bar_k = 1.0 - math.exp(-16.0 * dt)
        self.appbar_anim += ((1.0 if self.appbar_open else 0.0) - self.appbar_anim) * bar_k
        self.charms_anim += ((1.0 if self.charms_open else 0.0) - self.charms_anim) * bar_k

        if self.trans:
            self.trans["t"] += dt
            if self.trans["t"] >= self.trans["dur"]:
                tr = self.trans
                self.trans = None
                if tr["mode"] == "launch":
                    self._complete_launch(tr["app_id"])

        pos_k = 1.0 - math.exp(-15.0 * dt)
        for idx, t in enumerate(self.tiles):
            if idx != self.drag_idx:
                t["ax"] += (t["tx"] - t["ax"]) * pos_k
                t["ay"] += (t["ty"] - t["ay"]) * pos_k
            t["aw"] += (t["tw"] - t["aw"]) * pos_k
            t["ah"] += (t["th"] - t["ah"]) * pos_k
            if t["press"] > 0.0:
                t["press"] = max(0.0, t["press"] - dt * 5.0)

            if t["live"] and t["size"] != "small" and self.active_app_id is None:
                if t["l_anim"] > 0.0:
                    t["l_anim"] += dt / 0.68
                    if t["l_anim"] >= 1.0:
                        t["l_anim"] = 0.0
                        t["face"] = t["next_face"]
                        t["l_wait"] = t["l_period"]
                else:
                    t["l_wait"] -= dt
                    if t["l_wait"] <= 0.0:
                        n_faces = self._tile_face_count(t)
                        if n_faces > 1:
                            t["next_face"] = (t["face"] + 1) % n_faces
                            t["l_anim"] = 0.001
                        else:
                            t["l_wait"] = t["l_period"]

        if self.drag_idx != -1:
            if self.mx > SCREEN_W - 56:
                self.target_scroll_x = min(self.max_scroll_x, self.target_scroll_x + 320.0 * dt)
            elif self.mx < 56:
                self.target_scroll_x = max(0.0, self.target_scroll_x - 320.0 * dt)

    def run(self):
        def _sig(_s, _f):
            self.running = False
        signal.signal(signal.SIGTERM, _sig)
        signal.signal(signal.SIGINT, _sig)
        try:
            while self.running:
                t0 = time.time()
                dt = self.poll_inputs()
                self.update(dt)
                full_fps = self._needs_full_fps()
                if self.toast_until > 0.0 and t0 >= self.toast_until:
                    self.toast_until = 0.0
                    self.dirty = True
                if full_fps or self.dirty or (t0 - self.last_render_t >= 0.5):
                    self.render()
                    el = time.time() - t0
                    if full_fps and el < 0.008:
                        time.sleep(0.016 - el)
                    elif not full_fps:
                        time.sleep(0.016)
                else:
                    time.sleep(0.016)
        finally:
            self.cleanup()

    def cleanup(self):
        self.screensaver.stop()
        if os.path.isfile("/tmp/alttab/trigger"):
            try:
                self.gfx.capture_bmp("/tmp/alttab/thumb_muos_live_tiles.bmp")
            except Exception:
                pass
        self.save_state()
        if self.joy:
            sdl.SDL_JoystickClose(self.joy)
            self.joy = None
        self.gfx.shutdown_sdl()


def main():
    Win8Shell().run()


if __name__ == "__main__":
    main()
