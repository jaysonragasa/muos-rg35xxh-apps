#!/usr/bin/env python3
"""PH Radio Input Controller: D-Pad, Gamepad Buttons, Polling & Per-Frame Update Loop."""

import ctypes
import math
import time

from radio_core.constants import *  # noqa: F401,F403
from radio_core.sdl_gfx import (
    sdl, SDL_Event, adjust_system_volume, get_battery_percent, get_system_volume,
)


class RadioInputMixin:
    """Handles browser, player, Cover-Flow, search & tools input and animation ticks."""

    def on_dpad(self, dx: int, dy: int):
        if self.screen_off:
            self.set_screen_off(False)
            return

        if self.view == "browser":
            if dy != 0 and self.list_items:
                self.sel_idx = (self.sel_idx + dy) % len(self.list_items)
                self._ensure_visible()
            elif dx != 0:
                if self._is_all_tab_active():
                    if dx < 0:
                        self.cycle_sort(1)
                    else:
                        self.cycle_group(1)
                elif not self.sub_filter and not self.search_query:
                    self.tab_idx = (self.tab_idx + dx) % len(TABS)
                    self.sub_filter = None
                    self._rebuild_list()

        elif self.view == "coverflow":
            if dx != 0:
                self._cf_move_station(dx)
            elif dy != 0:
                if self.cf_is_grouped:
                    self._cf_move_group(dy)
                else:
                    adjust_system_volume(-5 * dy)
                    self.vol_toast_until = time.time() + 1.8
                    self.last_sys_poll = 0.0

        elif self.view == "player":
            snap = self.engine.snapshot()
            if dx != 0:
                if snap["kind"] == "podcast":
                    step = 30.0 if dx > 0 else -15.0
                    self.engine.seek(step)
                    self.show_toast("+30s" if dx > 0 else "-15s", 1.0)
                else:
                    self.tune_relative(dx)
            elif dy != 0:
                adjust_system_volume(-5 * dy)
                self.vol_toast_until = time.time() + 1.8
                self.last_sys_poll = 0.0

        elif self.view == "search":
            if self.osk_in_quick:
                if dy > 0:
                    self.osk_in_quick = False
                    self.osk_row = 0
                elif dx != 0:
                    self.osk_quick_idx = (self.osk_quick_idx + dx) % len(OSK_QUICK)
            else:
                if dy < 0 and self.osk_row == 0:
                    self.osk_in_quick = True
                elif dy != 0:
                    self.osk_row = (self.osk_row + dy) % len(OSK_ROWS)
                    self.osk_col = min(self.osk_col, len(OSK_ROWS[self.osk_row]) - 1)
                elif dx != 0:
                    row_len = len(OSK_ROWS[self.osk_row])
                    self.osk_col = (self.osk_col + dx) % row_len

        elif self.view == "tools":
            opts = self._tools_options()
            if dy != 0:
                self.tools_idx = (self.tools_idx + dy) % len(opts)
            elif dx != 0:
                act = opts[self.tools_idx][0]
                if act == "sort":
                    self.cycle_sort(dx)
                elif act == "group":
                    self.cycle_group(dx)
                elif act == "vis":
                    self.cycle_visualizer(dx)
                elif act == "sleep":
                    self.cycle_sleep_timer()
                elif act == "bg_audio":
                    self.bg_audio_on_quit = not self.bg_audio_on_quit
                    self._save_state()
                    self.show_toast(f"Background Playback: {'ON' if self.bg_audio_on_quit else 'OFF'}")

    def on_button(self, btn: int):
        # Any button wakes up Pocket Mode (screen-off listening) without triggering action
        if self.screen_off:
            self.set_screen_off(False)
            self.show_toast("Screen On", 1.2)
            return

        # Instant exit combo: F + START or SELECT + START
        if (self.btn_held.get(BTN_F) and btn == BTN_START) or (
            self.btn_held.get(BTN_START) and btn == BTN_F
        ):
            self.running = False
            return

        # Hardware volume keys — refresh HUD volume promptly
        if btn in (BTN_VOL_UP, BTN_VOL_DOWN):
            self.vol_toast_until = time.time() + 1.8
            self.last_sys_poll = 0.0
            return

        # ---------------- BROWSER VIEW ----------------
        if self.view == "browser":
            if btn == BTN_A:
                if not self.list_items:
                    return
                item = self.list_items[self.sel_idx]
                if self.list_mode == "categories":
                    self.cat_sel_memory[self.tab_idx] = self.sel_idx
                    val = item.get("code", item["name"])
                    self.sub_filter = (item["type"], val)
                    self._rebuild_list()
                elif item.get("_is_header"):
                    gk = item["group_key"]
                    if gk in self.collapsed_groups:
                        self.collapsed_groups.remove(gk)
                    else:
                        self.collapsed_groups.add(gk)
                    self._rebuild_list(keep_selection=True)
                elif item.get("_is_load_more"):
                    pod = item["podcast"]
                    with self.pod_episodes_lock:
                        ent = self.pod_episodes_cache.get(pod["id"])
                        nxt = ent["next"] if ent else 0
                    self._fetch_episodes_async(pod, offset=nxt)
                    self.show_toast("Loading more episodes...", 1.5)
                elif item.get("kind") == "podcast_show":
                    self.cat_sel_memory[self.tab_idx] = self.sel_idx
                    self.sub_filter = ("podcast", item)
                    with self.pod_episodes_lock:
                        has_cache = item["id"] in self.pod_episodes_cache and bool(self.pod_episodes_cache[item["id"]]["episodes"])
                    if not has_cache:
                        self._fetch_episodes_async(item, offset=0)
                    self._rebuild_list()
                else:
                    snap = self.engine.snapshot()
                    if snap["station"] and snap["station"]["id"] == item["id"]:
                        self.engine.toggle_pause()
                    else:
                        if item.get("stream_url"):
                            self.play_station(item)
                        else:
                            self.show_toast("No audio preview available", 1.5)

            elif btn == BTN_B:
                if self.search_query:
                    self.search_query = ""
                    self._rebuild_list()
                elif self.sub_filter:
                    self.sub_filter = None
                    self._rebuild_list()
                    if self.tab_idx in self.cat_sel_memory:
                        self.sel_idx = self.cat_sel_memory[self.tab_idx]
                        self._ensure_visible()
                else:
                    now = time.time()
                    if now < self.exit_confirm_until:
                        self.running = False
                    else:
                        self.exit_confirm_until = now + 2.2
                        self.show_toast("Press B again to Quit (or F+START)", 2.2)

            elif btn == BTN_Y:
                if self.list_mode == "stations" and self.list_items:
                    item = self.list_items[self.sel_idx]
                    if item.get("kind") == "song":
                        if item.get("stations"):
                            self.cat_sel_memory[self.tab_idx] = self.sel_idx
                            self.sub_filter = ("song_stations", item)
                            self._rebuild_list()
                        else:
                            self.show_toast("No station history for this track", 1.5)
                    elif item.get("kind") == "radio" and not item.get("_is_header"):
                        self.toggle_favorite(item)
                    elif item.get("kind") == "podcast_show":
                        self.show_toast("Loading latest episode...", 1.6)
                        self._fetch_episodes_async(item, offset=0, auto_play_first=True)

            elif btn == BTN_X:
                self.osk_text = self.search_query
                self.osk_in_quick = False
                self.view = "search"

            elif btn == BTN_L1:
                self.search_query = ""
                self.sub_filter = None
                self.tab_idx = (self.tab_idx - 1) % len(TABS)
                self._rebuild_list()

            elif btn == BTN_R1:
                self.search_query = ""
                self.sub_filter = None
                self.tab_idx = (self.tab_idx + 1) % len(TABS)
                self._rebuild_list()

            elif btn == BTN_L3 and self._is_all_tab_active():
                self.cycle_sort(1)

            elif btn == BTN_R3 and self._is_all_tab_active():
                self.cycle_group(1)

            elif btn == BTN_L2 and self.list_items:
                if self._is_all_tab_active() and GROUP_MODES[self.group_idx][0] != "none":
                    self.jump_group(-1)
                else:
                    self.sel_idx = max(0, self.sel_idx - 10)
                    self._ensure_visible()

            elif btn == BTN_R2 and self.list_items:
                if self._is_all_tab_active() and GROUP_MODES[self.group_idx][0] != "none":
                    self.jump_group(1)
                else:
                    self.sel_idx = min(len(self.list_items) - 1, self.sel_idx + 10)
                    self._ensure_visible()

            elif btn == BTN_START:
                self.enter_coverflow()

            elif btn == BTN_SELECT:
                self.tools_idx = 0
                self.view = "tools"

        # ---------------- COVER FLOW VIEW ----------------
        elif self.view == "coverflow":
            if btn == BTN_A:
                st = self._cf_current_station()
                if st:
                    if st.get("kind") == "podcast_show":
                        with self.pod_episodes_lock:
                            ent = self.pod_episodes_cache.get(st["id"])
                            eps = ent["episodes"] if ent else []
                        if eps:
                            self.play_station(eps[0])
                            self.show_toast(f"Playing: {eps[0]['title']}", 1.8)
                        else:
                            self.show_toast(f"Loading latest {st['title']}...", 1.8)
                            self._fetch_episodes_async(st, offset=0, auto_play_first=True)
                    else:
                        snap = self.engine.snapshot()
                        if snap["station"] and snap["station"]["id"] == st["id"]:
                            self.engine.toggle_pause()
                        elif st.get("stream_url"):
                            self.play_station(st)
                        else:
                            self.show_toast("No audio stream available", 1.5)
            elif btn == BTN_B:
                self._cf_sync_to_browser()
                self.view = "browser"
            elif btn == BTN_START:
                self._cf_sync_to_browser()
                st = self._cf_current_station()
                snap = self.engine.snapshot()
                if snap["station"] is None and st:
                    self.play_station(st)
                self.view = "player"
            elif btn == BTN_Y:
                st = self._cf_current_station()
                if st:
                    self.toggle_favorite(st)
            elif btn == BTN_X:
                self.osk_text = self.search_query
                self.osk_in_quick = False
                self.view = "search"
            elif btn == BTN_L1:
                if self.cf_is_grouped:
                    self._cf_move_group(-1)
                else:
                    self._cf_move_station(-10)
            elif btn == BTN_R1:
                if self.cf_is_grouped:
                    self._cf_move_group(1)
                else:
                    self._cf_move_station(10)
            elif btn == BTN_L2:
                self._cf_move_station(-10)
            elif btn == BTN_R2:
                self._cf_move_station(10)
            elif btn == BTN_SELECT:
                self.tools_idx = 0
                self.view = "tools"

        # ---------------- NOW PLAYING VIEW ----------------
        elif self.view == "player":
            if btn == BTN_A:
                snap = self.engine.snapshot()
                if snap["station"]:
                    self.engine.toggle_pause()
                elif self.stations:
                    self.play_station(self.stations[0])
            elif btn == BTN_B:
                self.view = "browser"
            elif btn == BTN_START:
                self.enter_coverflow()
            elif btn == BTN_Y:
                snap = self.engine.snapshot()
                if snap["station"]:
                    self.toggle_favorite(snap["station"])
            elif btn == BTN_X:
                self.cycle_sleep_timer()
            elif btn == BTN_L1:
                self.tune_relative(-1)
            elif btn == BTN_R1:
                self.tune_relative(1)
            elif btn == BTN_SELECT:
                self.set_screen_off(True)
            elif btn == BTN_L2:
                self.tune_random()
            elif btn in (BTN_R2, BTN_R3, BTN_L3):
                self.cycle_visualizer(1)

        # ---------------- SEARCH (OSK) VIEW ----------------
        elif self.view == "search":
            if btn == BTN_B:
                self.view = "browser"
            elif btn == BTN_START:
                self.search_query = self.osk_text.strip()
                self.sub_filter = None
                self.view = "browser"
                self._rebuild_list()
            elif btn == BTN_Y:
                self.osk_text = self.osk_text[:-1]
            elif btn == BTN_X:
                self.osk_text = ""
            elif btn == BTN_A:
                if self.osk_in_quick:
                    self.search_query = OSK_QUICK[self.osk_quick_idx]
                    self.sub_filter = None
                    self.view = "browser"
                    self._rebuild_list()
                else:
                    key = OSK_ROWS[self.osk_row][self.osk_col]
                    if key == "SPACE":
                        if len(self.osk_text) < 28:
                            self.osk_text += " "
                    elif key == "BKSP":
                        self.osk_text = self.osk_text[:-1]
                    elif key == "CLEAR":
                        self.osk_text = ""
                    elif key == "SEARCH":
                        self.search_query = self.osk_text.strip()
                        self.sub_filter = None
                        self.view = "browser"
                        self._rebuild_list()
                    else:
                        if len(self.osk_text) < 28:
                            self.osk_text += key.lower()

        # ---------------- TOOLS POPUP ----------------
        elif self.view == "tools":
            opts = self._tools_options()
            self.tools_idx = min(self.tools_idx, len(opts) - 1)
            if btn in (BTN_B, BTN_SELECT):
                self.view = "browser"
            elif btn == BTN_A:
                act = opts[self.tools_idx][0]
                if act == "sort":
                    self.cycle_sort(1)
                elif act == "group":
                    self.cycle_group(1)
                elif act == "vis":
                    self.cycle_visualizer(1)
                elif act == "coverflow":
                    self.enter_coverflow()
                elif act == "collapse_all":
                    self.toggle_collapse_all_groups()
                elif act == "bg_audio":
                    self.bg_audio_on_quit = not self.bg_audio_on_quit
                    self._save_state()
                    self.show_toast(f"Background Playback: {'ON' if self.bg_audio_on_quit else 'OFF'}")
                elif act == "pocket":
                    self.view = "player"
                    self.set_screen_off(True)
                elif act == "sleep":
                    self.cycle_sleep_timer()
                elif act == "random":
                    self.tune_random()
                elif act == "stop":
                    self.engine.stop()
                    self.show_toast("Playback Stopped")
                    self.view = "browser"
                elif act == "quit":
                    self.running = False

    def poll_inputs(self):
        ev = SDL_Event()
        while sdl.SDL_PollEvent(ctypes.byref(ev)):
            etype = int.from_bytes(ev.raw[0:4], "little")
            if etype == 0x100:  # SDL_QUIT
                self.running = False
            elif etype == 0x603:  # SDL_JOYBUTTONDOWN
                btn = int(ev.raw[12])
                self.btn_held[btn] = True
                self.on_button(btn)
            elif etype == 0x604:  # SDL_JOYBUTTONUP
                btn = int(ev.raw[12])
                self.btn_held[btn] = False
            elif etype == 0x300:  # SDL_KEYDOWN (keyboard fallback)
                sym = int.from_bytes(ev.raw[20:24], "little")
                if sym in (27, 113):  # Esc / q
                    self.on_button(BTN_B)
                elif sym == 1073741906:
                    self.on_dpad(0, -1)
                elif sym == 1073741905:
                    self.on_dpad(0, 1)
                elif sym == 1073741904:
                    self.on_dpad(-1, 0)
                elif sym == 1073741903:
                    self.on_dpad(1, 0)
                elif sym in (13, 32):
                    self.on_button(BTN_A)

        # Poll Hat + Left Analog Stick with smooth hold-to-repeat acceleration
        dx, dy = 0, 0
        if self.joy:
            hat = sdl.SDL_JoystickGetHat(self.joy, 0)
            if hat & 1:
                dy = -1
            elif hat & 4:
                dy = 1
            elif hat & 8:
                dx = -1
            elif hat & 2:
                dx = 1
            else:
                ax0 = sdl.SDL_JoystickGetAxis(self.joy, 0)
                ax1 = sdl.SDL_JoystickGetAxis(self.joy, 1)
                if abs(ax1) > 16000:
                    dy = 1 if ax1 > 0 else -1
                elif abs(ax0) > 16000:
                    dx = 1 if ax0 > 0 else -1

        now = time.time()
        cur_dir = (dx, dy)
        if cur_dir != (0, 0):
            if cur_dir != self.dpad_dir:
                self.dpad_dir = cur_dir
                self.dpad_repeat_count = 0
                self.dpad_next_repeat = now + 0.28
                self.on_dpad(dx, dy)
            elif now >= self.dpad_next_repeat:
                self.dpad_repeat_count += 1
                interval = 0.045 if self.dpad_repeat_count > 8 else 0.09
                self.dpad_next_repeat = now + interval
                self.on_dpad(dx, dy)
        else:
            self.dpad_dir = (0, 0)
            self.dpad_repeat_count = 0

    # -----------------------------------------------------------------------
    # Update Animations & System Telemetry
    # -----------------------------------------------------------------------
    def update(self):
        now = time.time()
        # Process async background completions safely on main thread
        if self._pending_play is not None:
            to_play = self._pending_play
            self._pending_play = None
            self.play_station(to_play)
        if self._pending_rebuild:
            self._pending_rebuild = False
            self._rebuild_list(keep_selection=True)

        # System poll every 3s
        if now - self.last_sys_poll > 3.0:
            self.battery_pct = get_battery_percent()
            self.volume_pct = get_system_volume()
            self.last_sys_poll = now

        # Check sleep timer
        if self.sleep_deadline > 0 and now >= self.sleep_deadline:
            self.sleep_deadline = 0.0
            self.sleep_preset_idx = 0
            self.engine.stop()
            self.set_screen_off(False)
            self.show_toast("Sleep Timer Ended — Radio Stopped", 3.5)

        # Update live FFT spectrum bars, Winamp gravity peak-hold caps, and waveform
        snap = self.engine.snapshot()
        state = snap["state"]
        raw_bands, raw_wave, rms, is_live = self.analyzer.snapshot()
        self.vis_is_live = is_live and (state == "playing")
        self.vu_level += (min(1.0, rms * 3.5) - self.vu_level) * 0.35

        t = now - self.t_start
        for i in range(len(self.eq_bars)):
            if state == "playing" and is_live:
                target = raw_bands[i]
                # Fast Winamp attack, smooth musical decay
                if target > self.eq_bars[i]:
                    self.eq_bars[i] += (target - self.eq_bars[i]) * 0.72
                else:
                    self.eq_bars[i] += (target - self.eq_bars[i]) * 0.24
            elif state in ("connecting", "buffering"):
                pulse = 0.12 + 0.22 * (0.5 + 0.5 * math.sin(t * 5.0 - i * 0.4))
                self.eq_bars[i] += (pulse - self.eq_bars[i]) * 0.22
            else:
                self.eq_bars[i] *= 0.80
                if self.eq_bars[i] < 0.01:
                    self.eq_bars[i] = 0.0

            # Classic Winamp peak-hold dot with brief hover + gravity fall
            val = self.eq_bars[i]
            if val >= self.eq_peaks[i]:
                self.eq_peaks[i] = val
                self.eq_peak_vel[i] = 0.0
                self.eq_peak_hold[i] = 8
            else:
                if self.eq_peak_hold[i] > 0:
                    self.eq_peak_hold[i] -= 1
                else:
                    self.eq_peak_vel[i] += 0.0045
                    self.eq_peaks[i] = max(val, self.eq_peaks[i] - self.eq_peak_vel[i])

        # Smooth waveform trace (keeps sine-wave crisp without harsh single-frame flicker)
        if state == "playing" and is_live:
            for i in range(len(self.wave_buf)):
                self.wave_buf[i] += (raw_wave[i] - self.wave_buf[i]) * 0.65
        else:
            for i in range(len(self.wave_buf)):
                self.wave_buf[i] *= 0.78

        # Smooth Cover Flow carousel glide + pre-warm nearby logos
        if self.view == "coverflow":
            diff = float(self.cf_idx) - self.cf_pos
            if abs(diff) < 0.005:
                self.cf_pos = float(self.cf_idx)
            else:
                self.cf_pos += diff * 0.28
            _, st_list = self._cf_current_group()
            if st_list:
                n = len(st_list)
                for off in range(-4, 5):
                    i = self.cf_idx + off
                    if 0 <= i < n:
                        self.logos.get_texture(st_list[i])

        # Upload at most 3 logos per frame on main thread
        self.logos.pump_gpu_uploads(max_per_frame=3 if self.view == "coverflow" else 2)

    # -----------------------------------------------------------------------
    # Drawing Helpers
    # -----------------------------------------------------------------------
