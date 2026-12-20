#!/usr/bin/env python3
"""
Earth Radio (Radio Garden 3D Globe Clone) for Anbernic RG35XX H (muOS 640x480)
Modular SOLID orchestrator delegating to earth_radio/ package:
  - earth_radio/constants.py   : Palette, controls, globe styles & World Tour presets
  - earth_radio/gl_bindings.py : SDL2/GLES2 bindings, GLSL shaders & hardware controls
  - earth_radio/audio.py       : RadioEngine (mpv/ffmpeg) & LiveFFT spectrum analyzer
  - earth_radio/geo.py         : Spherical math, spatial city grid & World Tour AI
  - earth_radio/renderer.py    : Optimized GLES2 Globe/Coastlines/Beacons & HUD renderer
  - earth_radio/input_ctrl.py  : Gamepad pan/zoom, search/drawer/tools input & update
"""

import collections
import ctypes
import json
import os
import signal
import sys
import threading
import time

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from earth_radio.constants import *  # noqa: F401,F403
from earth_radio.gl_bindings import (
    sdl, ttf, img, gles, get_battery_percent, get_system_volume, get_saved_brightness,
    set_screen_backlight,
)
from earth_radio.audio import RadioEngine, LiveFFT
from earth_radio.geo import GeoNavMixin
from earth_radio.renderer import GlobeRendererMixin
from earth_radio.input_ctrl import EarthRadioInputMixin


class RadioGardenApp(GeoNavMixin, GlobeRendererMixin, EarthRadioInputMixin):
    def __init__(self):
        self.running = True
        self.places = []
        self.places_by_id = {}
        self.grid = collections.defaultdict(list)
        self.major_places = []

        # User persistent state
        self.favorites = []       # list of channel dicts (with lat, lon)
        self.auto_tune = True
        self.style_idx = 0        # 0 = Vector Outline (DEFAULT), 1 = Satellite, 2 = Satellite Dusk
        self.last_place_id = None
        self.tour_idx = 0
        self.tour_next_at = 0.0
        self.tour_recent_ids = collections.deque(maxlen=25)

        self._load_places()
        self._load_state()

        # 3D Globe Camera State (start over Manila or last visited city!)
        start_lat, start_lon = 14.6, 121.0
        if self.last_place_id and self.last_place_id in self.places_by_id:
            lp = self.places_by_id[self.last_place_id]
            start_lat, start_lon = lp["lat"], lp["lon"]

        self.cam_lat = start_lat
        self.cam_lon = start_lon
        self.cam_dist = 2.35      # 1.24 (close) .. 3.40 (far orbital)
        self.vel_lat = 0.0
        self.vel_lon = 0.0
        self.vel_dist = 0.0

        # Smooth Fly-To animation target
        self.fly_active = False
        self.fly_t = 0.0
        self.fly_dur = 1.2
        self.fly_start = (start_lat, start_lon, 2.35)
        self.fly_end = (start_lat, start_lon, 1.85)
        self.fly_peak_dist = 2.65
        self.fly_on_arrive_place = None
        self.fly_on_arrive_channel = None

        # Reticle Lock & Auto-Tune State
        self.locked_place = None
        self.locked_since = 0.0
        self.auto_tuned_place_id = None
        self.channels_cache = {}  # place_id -> list[dict]
        self.channels_loading = set()
        self.channels_lock = threading.Lock()
        self._pending_tune_channel = None

        # Active City Channel Index
        self.playing_place = None
        self.playing_place_channels = []
        self.playing_ch_idx = 0

        # Overlays: "globe" | "stations" | "favorites" | "search" | "tools"
        self.mode = "globe"
        self.drawer_sel = 0
        self.drawer_scroll = 0

        # Search OSK state
        self.osk_text = ""
        self.osk_row = 0
        self.osk_col = 0
        self.osk_in_quick = False
        self.osk_quick_idx = 0
        self.search_results = []
        self.search_in_results = False
        self.search_res_idx = 0
        self.search_res_scroll = 0

        # Tools & Power state
        self.tools_idx = 0
        self.sleep_preset_idx = 0
        self.sleep_deadline = 0.0
        self.screen_off = False
        self.saved_brightness = get_saved_brightness()

        # Telemetry & UI state
        self.battery_pct = get_battery_percent()
        self.volume_pct = get_system_volume()
        self.last_sys_poll = 0.0
        self.toast_msg = ""
        self.toast_until = 0.0
        self.exit_confirm_until = 0.0
        self.t_start = time.time()

        # Live FFT bars
        self.eq_bars = [0.04] * 16

        # Input state
        self.btn_held = {}
        self.dpad_dir = (0, 0)
        self.dpad_next_repeat = 0.0
        self.dpad_repeat_count = 0

        # Text texture LRU cache
        self.text_cache = collections.OrderedDict()
        self.max_text_cache = 280

        # Init SDL2 + GLES2 + GPU buffers + Audio + FFT
        self._init_gl()
        self.engine = RadioEngine()
        self.fft = LiveFFT()

        # Kick off smooth entry zoom onto starting city!
        start_place = self._find_nearest_place(start_lat, start_lon, max_deg=4.0)
        if start_place:
            self.cam_dist = 3.1
            self.fly_to(start_place["lat"], start_place["lon"], 1.85,
                        place=start_place, dur=1.0)

    # -----------------------------------------------------------------------
    # Places Data & Spatial Index
    # -----------------------------------------------------------------------

    def _load_state(self):
        if not os.path.exists(STATE_PATH):
            return
        try:
            with open(STATE_PATH, "r", encoding="utf-8") as f:
                s = json.load(f)
            self.favorites = s.get("favorites", [])[:120]
            self.auto_tune = bool(s.get("auto_tune", True))
            st_code = s.get("globe_style", "outline")
            for idx, (code, _) in enumerate(GLOBE_STYLES):
                if code == st_code:
                    self.style_idx = idx
                    break
            self.last_place_id = s.get("last_place_id")
            ti = int(s.get("tour_interval", 0))
            for idx, (sec, _) in enumerate(TOUR_PRESETS):
                if sec == ti:
                    self.tour_idx = idx
                    if sec > 0:
                        self.tour_next_at = time.time() + sec + 1.5
                    break
        except Exception:
            pass

    def _save_state(self):
        try:
            tmp = STATE_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({
                    "favorites": self.favorites[:120],
                    "auto_tune": self.auto_tune,
                    "globe_style": GLOBE_STYLES[self.style_idx][0],
                    "last_place_id": self.last_place_id,
                    "tour_interval": TOUR_PRESETS[self.tour_idx][0],
                }, f)
            os.replace(tmp, STATE_PATH)
        except Exception:
            pass

    # -----------------------------------------------------------------------
    # SDL2 + OpenGL ES 2.0 Initialization
    # -----------------------------------------------------------------------

    def run(self):
        self._bg_yield = False

        def _sig(_s, _f):
            self.running = False

        def _sig_alttab(_s, _f):
            self._bg_yield = True
            self.running = False

        signal.signal(signal.SIGTERM, _sig)
        signal.signal(signal.SIGINT, _sig)
        if hasattr(signal, "SIGUSR1"):
            signal.signal(signal.SIGUSR1, _sig_alttab)

        last_t = time.time()
        try:
            while self.running:
                now = time.time()
                dt = min(0.08, max(0.004, now - last_t))
                last_t = now
                self.poll_inputs(dt)
                self.update(dt)
                self.render()
                if self.screen_off:
                    time.sleep(0.10)
        finally:
            self.cleanup()

    def cleanup(self):
        if self.screen_off:
            set_screen_backlight(True, self.saved_brightness)
        self._save_state()
        self.fft.shutdown()
        self.engine.shutdown(keep_bg=bool(getattr(self, "_bg_yield", False)))
        for _, (tex, _, _) in list(self.text_cache.items()):
            t_arr = (ctypes.c_uint * 1)(tex)
            gles.glDeleteTextures(1, t_arr)
        self.text_cache.clear()
        if self.earth_tex:
            t_arr = (ctypes.c_uint * 1)(self.earth_tex)
            gles.glDeleteTextures(1, t_arr)
        if self.joy:
            sdl.SDL_JoystickClose(self.joy)
        for f in (
            self.font_brand, self.font_h1, self.font_title, self.font_body,
            self.font_bold, self.font_small, self.font_sbold, self.font_mono, self.font_cjk,
        ):
            if f:
                ttf.TTF_CloseFont(f)
        img.IMG_Quit()
        ttf.TTF_Quit()
        sdl.SDL_GL_DeleteContext(self.gl_ctx)
        sdl.SDL_DestroyWindow(self.win)
        sdl.SDL_Quit()


def main():
    app = RadioGardenApp()
    app.run()


if __name__ == "__main__":
    main()
