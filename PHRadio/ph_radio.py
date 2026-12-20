#!/usr/bin/env python3
"""
PH Radio — Dedicated Philippine Online Radio Player for Anbernic (muOS / RG35XX H)
Modular SOLID orchestrator delegating to radio_core/ package:
  - radio_core/constants.py  : Palette, paths & RG35XX H button indices
  - radio_core/sdl_gfx.py    : Optimized SDL2/TTF/IMG/GFX renderer & hardware controls
  - radio_core/feeds.py      : OnlineRadio.ph Podcasts & Top Songs live scrapers
  - radio_core/audio.py      : mpv JSON-IPC RadioEngine & live FFT AudioSpectrumAnalyzer
  - radio_core/logos.py      : Async LRU LogoManager
  - radio_core/catalog.py    : Catalog normalization, sorting/grouping & Cover-Flow state
  - radio_core/views.py      : Browser, Player, Cover-Flow & Winamp/Sine/Bar visualizers
  - radio_core/input_ctrl.py : Gamepad input polling & animation loop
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

from radio_core.constants import *  # noqa: F401,F403
from radio_core.sdl_gfx import (
    RadioGfxMixin, sdl, ttf, img,
    get_battery_percent, get_system_volume, get_saved_brightness, set_screen_backlight,
)
from radio_core.audio import RadioEngine, AudioSpectrumAnalyzer
from radio_core.logos import LogoManager
from radio_core.catalog import CatalogControllerMixin
from radio_core.views import RadioViewsMixin
from radio_core.input_ctrl import RadioInputMixin


class PHRadioApp(RadioGfxMixin, CatalogControllerMixin, RadioViewsMixin, RadioInputMixin):
    def __init__(self):
        self.running = True
        self.stations = []
        self.stations_by_id = {}
        self.stations_by_href = {}
        self.regions = []
        self.genres = []
        self.podcasts = []
        self.podcasts_by_id = {}
        self.podcast_genres = []
        self.top_songs = []

        # Live async episode / chart caches
        self.pod_episodes_cache = {}   # pod_id -> {"episodes": [...], "next": int, "more": bool, "loading": bool, "error": str}
        self.pod_episodes_lock = threading.Lock()
        self.top_songs_loading = False
        self.top_songs_refreshed = False
        self._pending_rebuild = False
        self._pending_play = None

        # User persistent state
        self.favorites = []       # list of station ids
        self.recents = []         # list of station ids (most recent first)
        self.last_station_id = None
        self.sort_idx = 0
        self.group_idx = 0
        self.vis_idx = 0
        self.bg_audio_on_quit = True
        self._bg_yield = False
        self.collapsed_groups = set()

        self._load_catalog()
        self._load_state()

        # UI navigation state
        self.view = "browser"     # browser | coverflow | player | search | tools
        self.tab_idx = 0
        self.sub_filter = None    # None or ("region", name) | ("genre", name) | ("band", code)
        self.search_query = ""

        # Cover Flow state
        self.cf_groups = []       # list of (group_name, [station, ...])
        self.cf_group_idx = 0
        self.cf_idx = 0
        self.cf_pos = 0.0         # smooth animated float position
        self.cf_is_grouped = False
        self.cf_return_view = "browser"

        self.list_items = []      # current list of stations or category dicts
        self.list_mode = "stations"  # "stations" | "categories"
        self.sel_idx = 0
        self.scroll_idx = 0
        self.cat_sel_memory = {}  # tab_idx -> last category index

        # On-screen keyboard state
        self.osk_text = ""
        self.osk_row = 1
        self.osk_col = 0
        self.osk_in_quick = False
        self.osk_quick_idx = 0

        # Tools modal state
        self.tools_idx = 0
        self.sleep_preset_idx = 0
        self.sleep_deadline = 0.0
        self.screen_off = False
        self.saved_brightness = get_saved_brightness()

        # System telemetry cache
        self.battery_pct = get_battery_percent()
        self.volume_pct = get_system_volume()
        self.last_sys_poll = 0.0
        self.vol_toast_until = 0.0
        self.toast_msg = ""
        self.toast_until = 0.0

        # Input repeat & combos
        self.dpad_dir = (0, 0)
        self.dpad_next_repeat = 0.0
        self.dpad_repeat_count = 0
        self.btn_held = {}
        self.exit_confirm_until = 0.0

        # Visual animation & live spectrum state
        self.eq_bars = [0.04] * 24
        self.eq_peaks = [0.04] * 24
        self.eq_peak_vel = [0.0] * 24
        self.eq_peak_hold = [0] * 24
        self.wave_buf = [0.0] * 128
        self.vu_level = 0.0
        self.vis_is_live = False
        self.t_start = time.time()

        # Text texture cache (key -> (tex, w, h))
        self.text_cache = collections.OrderedDict()
        self.max_text_cache = 320

        # Init SDL2
        self._init_sdl()
        self.logos = LogoManager(self.rend)
        self.engine = RadioEngine()
        self.engine.on_track_ended = self._on_track_ended
        self.analyzer = AudioSpectrumAnalyzer()

        self._rebuild_list()

        # If re-attaching to a live background stream (via ALT+TAB or re-launch), restore exact UI session!
        if self.engine.reattached and self._restore_bg_session():
            self.show_toast("Resumed Background Playback", 1.8)
        elif self.last_station_id and self.last_station_id in self.stations_by_id:
            for idx, st in enumerate(self.list_items):
                if isinstance(st, dict) and st.get("id") == self.last_station_id:
                    self.sel_idx = idx
                    self._ensure_visible()
                    break

    # -----------------------------------------------------------------------
    # Catalog & Persistence
    # -----------------------------------------------------------------------

    def _load_state(self):
        if not os.path.exists(STATE_PATH):
            return
        try:
            with open(STATE_PATH, "r", encoding="utf-8") as f:
                st = json.load(f)
            self.favorites = [
                sid for sid in st.get("favorites", []) if sid in self.stations_by_id
            ]
            self.recents = [
                sid for sid in st.get("recents", []) if sid in self.stations_by_id
            ]
            self.last_station_id = st.get("last_station_id")
            if st.get("sort_default_v2"):
                sm = st.get("sort_mode")
                for i, (code, _) in enumerate(SORT_MODES):
                    if code == sm:
                        self.sort_idx = i
                        break
            else:
                self.sort_idx = 0  # Migrate existing state to Name A-Z default once
            gm = st.get("group_mode")
            for i, (code, _) in enumerate(GROUP_MODES):
                if code == gm:
                    self.group_idx = i
                    break
            vm = st.get("vis_mode")
            for i, (code, _) in enumerate(VIS_MODES):
                if code == vm:
                    self.vis_idx = i
                    break
            self.bg_audio_on_quit = bool(st.get("bg_audio_on_quit", True))
        except Exception:
            pass

    def _save_state(self):
        try:
            data = {
                "favorites": self.favorites[:200],
                "recents": self.recents[:60],
                "last_station_id": self.last_station_id,
                "sort_mode": SORT_MODES[self.sort_idx][0],
                "sort_default_v2": True,
                "group_mode": GROUP_MODES[self.group_idx][0],
                "vis_mode": VIS_MODES[self.vis_idx][0],
                "bg_audio_on_quit": self.bg_audio_on_quit,
            }
            tmp = STATE_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f)
            os.replace(tmp, STATE_PATH)
        except Exception:
            pass

    # -----------------------------------------------------------------------
    # SDL2 Init & Rendering Primitives
    # -----------------------------------------------------------------------

    def render(self):
        if self.screen_off:
            return
        self.fill_rect(0, 0, SCREEN_W, SCREEN_H, C_BG)
        snap = self.engine.snapshot()
        self.draw_header(snap)

        if self.view == "browser":
            self.draw_tabs_bar()
            self.draw_all_sort_bar()
            self.draw_browser_list(snap)
            self.draw_mini_player(snap)
            grouped = self._is_all_tab_active() and GROUP_MODES[self.group_idx][0] != "none"
            tab = TABS[self.tab_idx]
            y_lbl = "Latest" if (tab == "PODCAST" and not self.sub_filter) else ("Stations" if (tab == "TOP 40" and not self.sub_filter) else "Fav")
            a_lbl = "Eps" if (tab == "PODCAST" and not self.sub_filter) else "Play"
            self.draw_footer([
                ("A", a_lbl),
                ("Y", y_lbl),
                ("X", "Search"),
                ("L2/R2", "Group" if grouped else "Page"),
                ("START", "Flow"),
                ("SEL", "Tools"),
                ("B", "Quit"),
            ])
        elif self.view == "coverflow":
            self.draw_coverflow_view(snap)
        elif self.view == "player":
            self.draw_player_view(snap)
        elif self.view == "search":
            self.draw_tabs_bar()
            self.draw_all_sort_bar()
            self.draw_browser_list(snap)
            self.draw_search_modal()
        elif self.view == "tools":
            self.draw_tabs_bar()
            self.draw_all_sort_bar()
            self.draw_browser_list(snap)
            self.draw_mini_player(snap)
            self.draw_tools_modal()

        self.draw_toast()
        sdl.SDL_RenderPresent(self.rend)

    def _save_bg_session(self):
        try:
            os.makedirs(os.path.dirname(PH_SESSION_PATH), exist_ok=True)
            sess = {
                "view": self.view if self.view in ("browser", "player", "coverflow") else "player",
                "tab_idx": self.tab_idx,
                "sel_idx": self.sel_idx,
                "scroll_idx": self.scroll_idx,
                "cf_idx": self.cf_idx,
                "cf_group_idx": self.cf_group_idx,
                "cf_return_view": self.cf_return_view,
            }
            tmp = PH_SESSION_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(sess, f)
            os.replace(tmp, PH_SESSION_PATH)
        except Exception:
            pass

    def _restore_bg_session(self) -> bool:
        try:
            if not os.path.isfile(PH_SESSION_PATH):
                if self.engine.snapshot().get("station"):
                    self.view = "player"
                    return True
                return False
            with open(PH_SESSION_PATH, "r", encoding="utf-8") as f:
                sess = json.load(f)
            self.tab_idx = int(sess.get("tab_idx", 0)) % len(TABS)
            self._rebuild_list()
            if self.list_items:
                self.sel_idx = max(0, min(len(self.list_items) - 1, int(sess.get("sel_idx", 0))))
                self.scroll_idx = max(0, int(sess.get("scroll_idx", 0)))
                self._ensure_visible()
            target_view = sess.get("view", "player")
            if target_view == "coverflow":
                self.enter_coverflow()
                self.cf_group_idx = max(0, min(max(0, len(self.cf_groups) - 1), int(sess.get("cf_group_idx", 0))))
                _, lst = self._cf_current_group()
                if lst:
                    self.cf_idx = max(0, min(len(lst) - 1, int(sess.get("cf_idx", 0))))
                    self.cf_pos = float(self.cf_idx)
            elif target_view == "player" and self.engine.snapshot().get("station"):
                self.view = "player"
            else:
                self.view = "browser"
            return True
        except Exception:
            return False

    def _capture_alttab_thumb(self):
        try:
            os.makedirs(os.path.dirname(PH_THUMB_PATH), exist_ok=True)
            SDL_PIXELFORMAT_RGB24 = 0x17101803
            sdl.SDL_CreateRGBSurfaceWithFormat.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint32]
            sdl.SDL_CreateRGBSurfaceWithFormat.restype = ctypes.c_void_p
            sdl.SDL_RenderReadPixels.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_int]
            sdl.SDL_RenderReadPixels.restype = ctypes.c_int
            sdl.SDL_RWFromFile.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
            sdl.SDL_RWFromFile.restype = ctypes.c_void_p
            sdl.SDL_SaveBMP_RW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int]
            sdl.SDL_SaveBMP_RW.restype = ctypes.c_int
            class _SH(ctypes.Structure):
                _fields_ = [("flags", ctypes.c_uint32), ("format", ctypes.c_void_p), ("w", ctypes.c_int), ("h", ctypes.c_int), ("pitch", ctypes.c_int), ("pixels", ctypes.c_void_p)]
            surf = sdl.SDL_CreateRGBSurfaceWithFormat(0, SCREEN_W, SCREEN_H, 24, SDL_PIXELFORMAT_RGB24)
            if surf:
                sh = ctypes.cast(surf, ctypes.POINTER(_SH)).contents
                if sdl.SDL_RenderReadPixels(self.rend, None, SDL_PIXELFORMAT_RGB24, sh.pixels, sh.pitch) == 0:
                    tmp = PH_THUMB_PATH + ".tmp"
                    rw = sdl.SDL_RWFromFile(tmp.encode("utf-8"), b"wb")
                    if rw and sdl.SDL_SaveBMP_RW(surf, rw, 1) == 0:
                        os.replace(tmp, PH_THUMB_PATH)
                sdl.SDL_FreeSurface(surf)
        except Exception:
            pass

    # -----------------------------------------------------------------------
    # Main Loop & Clean Teardown
    # -----------------------------------------------------------------------
    def run(self):
        def _sig_handler(_signum, _frame):
            self.running = False

        def _sig_alttab(_signum, _frame):
            self._bg_yield = True
            self.running = False

        signal.signal(signal.SIGTERM, _sig_handler)
        signal.signal(signal.SIGINT, _sig_handler)
        if hasattr(signal, "SIGUSR1"):
            signal.signal(signal.SIGUSR1, _sig_alttab)

        try:
            while self.running:
                t0 = time.time()
                self.poll_inputs()
                self.update()
                self.render()
                dt = time.time() - t0
                sleep_s = (0.12 if self.screen_off else 0.025) - dt
                if sleep_s > 0:
                    time.sleep(sleep_s)
        finally:
            self.cleanup()

    def cleanup(self):
        if self.screen_off:
            set_screen_backlight(True, self.saved_brightness)
        keep_bg = bool(self._bg_yield or self.bg_audio_on_quit)
        self._capture_alttab_thumb()
        if keep_bg:
            self._save_bg_session()
        self._save_state()
        self.analyzer.shutdown()
        self.engine.shutdown(keep_bg=keep_bg)
        self.logos.shutdown()
        for _, (tex, _, _) in list(self.text_cache.items()):
            sdl.SDL_DestroyTexture(tex)
        self.text_cache.clear()
        if self.joy:
            sdl.SDL_JoystickClose(self.joy)
        for f in (
            self.font_brand, self.font_h1, self.font_freq, self.font_title,
            self.font_body, self.font_bold, self.font_small, self.font_sbold, self.font_key,
        ):
            if f:
                ttf.TTF_CloseFont(f)
        img.IMG_Quit()
        ttf.TTF_Quit()
        # Flush all 3 Mali-G31 KMSDRM swapchain buffers to black so zero PH Radio pixels leak into next app!
        if self.rend:
            sdl.SDL_SetRenderDrawBlendMode(self.rend, 0)
            sdl.SDL_SetRenderDrawColor(self.rend, 0, 0, 0, 255)
            for _ in range(3):
                sdl.SDL_RenderClear(self.rend)
                sdl.SDL_RenderPresent(self.rend)
        sdl.SDL_DestroyRenderer(self.rend)
        sdl.SDL_DestroyWindow(self.win)
        sdl.SDL_Quit()


def main():
    app = PHRadioApp()
    app.run()


if __name__ == "__main__":
    main()
