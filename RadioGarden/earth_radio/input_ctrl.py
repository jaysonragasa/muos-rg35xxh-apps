#!/usr/bin/env python3
"""Earth Radio Input Controller: Analog Stick Globe Pan/Zoom, D-Pad & Update Loop."""

import ctypes
import math
import time

from earth_radio.constants import *  # noqa: F401,F403
from earth_radio.gl_bindings import (
    sdl, SDL_Event, adjust_system_volume, get_battery_percent, get_system_volume,
)


class EarthRadioInputMixin:
    """Handles globe pan/zoom, search modal, station drawer, tools & per-frame physics."""

    def _update_search_results(self):
        q = self.osk_text.strip().lower()
        if not q:
            self.search_results = self.major_places[:40]
        else:
            parts = q.split()
            self.search_results = [
                p for p in self.places if all(pt in p["_search"] for pt in parts)
            ][:40]
        self.search_res_idx = 0
        self.search_res_scroll = 0

    # -----------------------------------------------------------------------
    # Input Handling
    # -----------------------------------------------------------------------
    def on_menu_dpad(self, dx: int, dy: int):
        if self.mode == "stations":
            place = self.locked_place or self.playing_place
            chs = self.channels_cache.get(place["id"], []) if place else []
            if dy != 0 and chs:
                self.drawer_sel = (self.drawer_sel + dy) % len(chs)
                if self.drawer_sel < self.drawer_scroll:
                    self.drawer_scroll = self.drawer_sel
                elif self.drawer_sel >= self.drawer_scroll + 8:
                    self.drawer_scroll = self.drawer_sel - 7

        elif self.mode == "favorites":
            if dy != 0 and self.favorites:
                self.drawer_sel = (self.drawer_sel + dy) % len(self.favorites)
                if self.drawer_sel < self.drawer_scroll:
                    self.drawer_scroll = self.drawer_sel
                elif self.drawer_sel >= self.drawer_scroll + 8:
                    self.drawer_scroll = self.drawer_sel - 7

        elif self.mode == "search":
            if self.search_in_results:
                if dy != 0 and self.search_results:
                    self.search_res_idx = (self.search_res_idx + dy) % len(self.search_results)
                    if self.search_res_idx < self.search_res_scroll:
                        self.search_res_scroll = self.search_res_idx
                    elif self.search_res_idx >= self.search_res_scroll + 7:
                        self.search_res_scroll = self.search_res_idx - 6
                elif dx < 0:
                    self.search_in_results = False
            else:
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
                        rlen = len(OSK_ROWS[self.osk_row])
                        if dx > 0 and self.osk_col == rlen - 1 and self.search_results:
                            self.search_in_results = True
                        else:
                            self.osk_col = (self.osk_col + dx) % rlen

        elif self.mode == "tools":
            if dy != 0:
                self.tools_idx = (self.tools_idx + dy) % 7
            elif dx != 0:
                if self.tools_idx == 0:
                    self.cycle_world_tour(dx)
                elif self.tools_idx == 1:
                    self.auto_tune = not self.auto_tune
                    self._save_state()
                elif self.tools_idx == 2:
                    self.style_idx = (self.style_idx + dx) % len(GLOBE_STYLES)
                    self._save_state()
                elif self.tools_idx == 4:
                    self.cycle_sleep_timer()

    def on_button(self, btn: int):
        if self.screen_off:
            self.set_screen_off(False)
            self.show_toast("Screen On", 1.2)
            return

        if (self.btn_held.get(BTN_F) and btn == BTN_START) or (
            self.btn_held.get(BTN_START) and btn == BTN_F
        ):
            self.running = False
            return

        if btn in (BTN_VOL_UP, BTN_VOL_DOWN):
            self.last_sys_poll = 0.0
            return

        # ---------------- GLOBE MODE ----------------
        if self.mode == "globe":
            if btn == BTN_A:
                if self.locked_place:
                    snap = self.engine.snapshot()
                    if self.playing_place and self.playing_place["id"] == self.locked_place["id"] and snap["channel"]:
                        self.engine.toggle_pause()
                    else:
                        self.tune_place(self.locked_place)
                        self.show_toast(f"Tuning {self.locked_place['title']}...", 1.5)
                else:
                    self.engine.toggle_pause()
            elif btn == BTN_Y:
                target = self.locked_place or self.playing_place
                if target:
                    self.drawer_sel = 0
                    self.drawer_scroll = 0
                    self.mode = "stations"
                    if target["id"] not in self.channels_cache:
                        self.tune_place(target, silent=True)
                else:
                    self.show_toast("Move reticle over a green dot", 1.6)
            elif btn == BTN_X:
                self.osk_text = ""
                self.osk_in_quick = False
                self.search_in_results = False
                self._update_search_results()
                self.mode = "search"
            elif btn == BTN_L1:
                self.drawer_sel = 0
                self.drawer_scroll = 0
                self.mode = "favorites"
            elif btn == BTN_R1:
                self.next_station_in_city(1)
            elif btn == BTN_START:
                self.teleport_random(is_tour=False)
            elif btn in (BTN_L3, BTN_R3):
                self.cycle_world_tour(1)
            elif btn == BTN_SELECT:
                self.tools_idx = 0
                self.mode = "tools"
            elif btn == BTN_B:
                now = time.time()
                if now < self.exit_confirm_until:
                    self.running = False
                else:
                    self.exit_confirm_until = now + 2.2
                    self.show_toast("Press B again to Quit (or F+START)", 2.2)

        # ---------------- STATIONS DRAWER ----------------
        elif self.mode == "stations":
            place = self.locked_place or self.playing_place
            chs = self.channels_cache.get(place["id"], []) if place else []
            if btn in (BTN_B, BTN_Y):
                self.mode = "globe"
            elif btn == BTN_A and chs:
                ch = chs[self.drawer_sel]
                self.playing_place = place
                self.playing_place_channels = chs
                self.playing_ch_idx = self.drawer_sel
                self.engine.play(ch)
                self.mode = "globe"
            elif btn in (BTN_X, BTN_R1) and chs:
                self.toggle_favorite(chs[self.drawer_sel])

        # ---------------- FAVORITES DRAWER ----------------
        elif self.mode == "favorites":
            if btn in (BTN_B, BTN_L1):
                self.mode = "globe"
            elif btn == BTN_A and self.favorites:
                fav = self.favorites[self.drawer_sel]
                place = self.places_by_id.get(fav.get("place_id"))
                lat = fav.get("lat", place["lat"] if place else 14.6)
                lon = fav.get("lon", place["lon"] if place else 121.0)
                self.mode = "globe"
                self.fly_to(lat, lon, 1.72, place=place, channel=fav, dur=1.2)
            elif btn in (BTN_Y, BTN_X) and self.favorites:
                self.toggle_favorite(self.favorites[self.drawer_sel])
                self.drawer_sel = min(self.drawer_sel, max(0, len(self.favorites) - 1))

        # ---------------- GLOBAL SEARCH ----------------
        elif self.mode == "search":
            if btn == BTN_B:
                if self.search_in_results:
                    self.search_in_results = False
                else:
                    self.mode = "globe"
            elif btn == BTN_START:
                if self.search_results:
                    p = self.search_results[self.search_res_idx]
                    self.mode = "globe"
                    self.fly_to(p["lat"], p["lon"], 1.72, place=p, dur=1.2)
            elif btn == BTN_Y:
                self.osk_text = self.osk_text[:-1]
                self._update_search_results()
            elif btn == BTN_X:
                self.osk_text = ""
                self._update_search_results()
            elif btn == BTN_A:
                if self.search_in_results and self.search_results:
                    p = self.search_results[self.search_res_idx]
                    self.mode = "globe"
                    self.fly_to(p["lat"], p["lon"], 1.72, place=p, dur=1.2)
                elif self.osk_in_quick:
                    self.osk_text = OSK_QUICK[self.osk_quick_idx]
                    self._update_search_results()
                    if self.search_results:
                        p = self.search_results[0]
                        self.mode = "globe"
                        self.fly_to(p["lat"], p["lon"], 1.72, place=p, dur=1.2)
                else:
                    key = OSK_ROWS[self.osk_row][self.osk_col]
                    if key == "SPACE":
                        if len(self.osk_text) < 22:
                            self.osk_text += " "
                            self._update_search_results()
                    elif key == "BKSP":
                        self.osk_text = self.osk_text[:-1]
                        self._update_search_results()
                    elif key == "CLEAR":
                        self.osk_text = ""
                        self._update_search_results()
                    elif key == "GO":
                        if self.search_results:
                            self.search_in_results = True
                    else:
                        if len(self.osk_text) < 22:
                            self.osk_text += key.lower()
                            self._update_search_results()

        # ---------------- TOOLS MODAL ----------------
        elif self.mode == "tools":
            if btn in (BTN_B, BTN_SELECT):
                self.mode = "globe"
            elif btn == BTN_A:
                if self.tools_idx == 0:
                    self.cycle_world_tour(1)
                elif self.tools_idx == 1:
                    self.auto_tune = not self.auto_tune
                    self._save_state()
                elif self.tools_idx == 2:
                    self.style_idx = (self.style_idx + 1) % len(GLOBE_STYLES)
                    self._save_state()
                elif self.tools_idx == 3:
                    self.mode = "globe"
                    self.set_screen_off(True)
                elif self.tools_idx == 4:
                    self.cycle_sleep_timer()
                elif self.tools_idx == 5:
                    self.engine.stop()
                    self.show_toast("Audio Stopped", 1.5)
                    self.mode = "globe"
                elif self.tools_idx == 6:
                    self.running = False

    def poll_inputs(self, dt: float):
        ev = SDL_Event()
        while sdl.SDL_PollEvent(ctypes.byref(ev)):
            etype = int.from_bytes(ev.raw[0:4], "little")
            if etype == 0x100:
                self.running = False
            elif etype == 0x603:
                btn = int(ev.raw[12])
                self.btn_held[btn] = True
                self.on_button(btn)
            elif etype == 0x604:
                btn = int(ev.raw[12])
                self.btn_held[btn] = False
            elif etype == 0x300:
                sym = int.from_bytes(ev.raw[20:24], "little")
                if sym in (27, 113):
                    self.on_button(BTN_B)

        # Read continuous analog sticks + D-Pad hat
        sx, sy, sz = 0.0, 0.0, 0.0
        dpad_x, dpad_y = 0, 0
        if self.joy:
            hat = sdl.SDL_JoystickGetHat(self.joy, 0)
            if hat & 1:
                dpad_y = -1
            elif hat & 4:
                dpad_y = 1
            if hat & 8:
                dpad_x = -1
            elif hat & 2:
                dpad_x = 1

            ax0 = sdl.SDL_JoystickGetAxis(self.joy, 0) / 32767.0
            ax1 = sdl.SDL_JoystickGetAxis(self.joy, 1) / 32767.0
            ax3 = sdl.SDL_JoystickGetAxis(self.joy, 3) / 32767.0  # Right stick Y for smooth zoom
            if abs(ax0) > 0.14:
                sx = ax0
            if abs(ax1) > 0.14:
                sy = ax1
            if abs(ax3) > 0.18:
                sz = ax3

        if self.mode == "globe" and not self.screen_off:
            in_x = sx if abs(sx) > 0.0 else float(dpad_x)
            in_y = sy if abs(sy) > 0.0 else float(dpad_y)
            in_z = sz
            if self.btn_held.get(BTN_R2):
                in_z -= 0.95  # Zoom IN
            if self.btn_held.get(BTN_L2):
                in_z += 0.95  # Zoom OUT

            if abs(in_x) > 0.05 or abs(in_y) > 0.05 or abs(in_z) > 0.05:
                self.fly_active = False
                sec = TOUR_PRESETS[self.tour_idx][0]
                if sec > 0:
                    self.tour_next_at = time.time() + sec

            # Smooth logarithmic zoom & altitude-scaled precision pan (works down to ~38km!)
            alt = max(0.006, self.cam_dist - 1.0)
            speed_deg = 42.0 * alt
            self.vel_lon += (in_x * speed_deg - self.vel_lon) * min(1.0, dt * 11.0)
            self.vel_lat += (-in_y * speed_deg - self.vel_lat) * min(1.0, dt * 11.0)
            # Logarithmic zoom velocity (in_z in -1..+1 -> ~2.6x zoom per second)
            self.vel_dist += (in_z * 1.85 - self.vel_dist) * min(1.0, dt * 10.0)
        else:
            # Discrete menu navigation with smooth repeat
            mx = dpad_x if dpad_x != 0 else (1 if sx > 0.55 else (-1 if sx < -0.55 else 0))
            my = dpad_y if dpad_y != 0 else (1 if sy > 0.55 else (-1 if sy < -0.55 else 0))
            now = time.time()
            cur = (mx, my)
            if cur != (0, 0):
                if cur != self.dpad_dir:
                    self.dpad_dir = cur
                    self.dpad_repeat_count = 0
                    self.dpad_next_repeat = now + 0.28
                    self.on_menu_dpad(mx, my)
                elif now >= self.dpad_next_repeat:
                    self.dpad_repeat_count += 1
                    self.dpad_next_repeat = now + (0.05 if self.dpad_repeat_count > 6 else 0.10)
                    self.on_menu_dpad(mx, my)
            else:
                self.dpad_dir = (0, 0)

    # -----------------------------------------------------------------------
    # Simulation & Update Loop
    # -----------------------------------------------------------------------
    def update(self, dt: float):
        now = time.time()

        # Process async station tune completion on main thread
        if self._pending_tune_channel is not None:
            place, chs, idx = self._pending_tune_channel
            self._pending_tune_channel = None
            self.playing_place = place
            self.playing_place_channels = chs
            self.playing_ch_idx = idx
            if chs:
                self.engine.play(chs[idx])

        # System telemetry poll every 3s
        if now - self.last_sys_poll > 3.0:
            self.battery_pct = get_battery_percent()
            self.volume_pct = get_system_volume()
            self.last_sys_poll = now

        # Sleep timer check
        if self.sleep_deadline > 0 and now >= self.sleep_deadline:
            self.sleep_deadline = 0.0
            self.sleep_preset_idx = 0
            self.engine.stop()
            self.set_screen_off(False)
            self.show_toast("Sleep Timer Ended", 3.0)

        # Globe camera physics / Fly-To animation
        if self.fly_active:
            self.fly_t += dt / self.fly_dur
            if self.fly_t >= 1.0:
                self.fly_active = False
                self.cam_lat = self.fly_end[0]
                self.cam_lon = ((self.fly_end[1] + 180.0) % 360.0) - 180.0
                self.cam_dist = self.fly_end[2]
                if self.fly_on_arrive_place:
                    self.locked_place = self.fly_on_arrive_place
                    self.tune_place(
                        self.fly_on_arrive_place,
                        preferred_channel=self.fly_on_arrive_channel,
                        random_channel=(TOUR_PRESETS[self.tour_idx][0] > 0 and self.fly_on_arrive_channel is None),
                    )
                elif self.fly_on_arrive_channel:
                    self.engine.play(self.fly_on_arrive_channel)
                sec = TOUR_PRESETS[self.tour_idx][0]
                if sec > 0:
                    self.tour_next_at = now + sec
            else:
                # Smoothstep ease + parabolic orbital zoom arc
                u = self.fly_t
                e = u * u * (3.0 - 2.0 * u)
                self.cam_lat = self.fly_start[0] + (self.fly_end[0] - self.fly_start[0]) * e
                lon = self.fly_start[1] + (self.fly_end[1] - self.fly_start[1]) * e
                self.cam_lon = ((lon + 180.0) % 360.0) - 180.0
                base_d = self.fly_start[2] + (self.fly_end[2] - self.fly_start[2]) * e
                arc = math.sin(math.pi * u) * max(0.0, self.fly_peak_dist - base_d)
                self.cam_dist = base_d + arc
        else:
            self.cam_lon = ((self.cam_lon + self.vel_lon * dt + 180.0) % 360.0) - 180.0
            self.cam_lat = max(-84.0, min(84.0, self.cam_lat + self.vel_lat * dt))
            alt = max(0.006, self.cam_dist - 1.0)
            alt = max(0.006, min(2.40, alt * math.exp(self.vel_dist * dt)))
            self.cam_dist = 1.0 + alt

            # Gentle magnetic reticle damping scaled cleanly to zoom altitude
            cap_deg = max(0.03, alt * 1.85)
            snap_vel = max(0.15, alt * 3.5)
            if abs(self.vel_lon) < snap_vel and abs(self.vel_lat) < snap_vel and self.locked_place:
                dlon = ((self.locked_place["lon"] - self.cam_lon + 180.0) % 360.0) - 180.0
                dlat = self.locked_place["lat"] - self.cam_lat
                if math.hypot(dlon, dlat) < cap_deg * 0.75:
                    self.cam_lon = ((self.cam_lon + dlon * min(1.0, dt * 5.0) + 180.0) % 360.0) - 180.0
                    self.cam_lat += dlat * min(1.0, dt * 5.0)

        # Find city inside green targeting reticle (surgical precision up close!)
        alt = max(0.006, self.cam_dist - 1.0)
        capture_deg = max(0.03, alt * 1.85)
        nearest = self._find_nearest_place(
            self.cam_lat, self.cam_lon, max_deg=capture_deg, size_bias=(alt > 0.22)
        )
        if nearest is not self.locked_place:
            self.locked_place = nearest
            self.locked_since = now

        # Radio Garden signature Auto-Tune after hovering ~0.42s over a new city
        hover_vel = max(0.35, alt * 6.0)
        if (
            self.auto_tune
            and not self.fly_active
            and self.mode == "globe"
            and self.locked_place
            and self.locked_place["id"] != self.auto_tuned_place_id
            and abs(self.vel_lon) < hover_vel and abs(self.vel_lat) < hover_vel
            and (now - self.locked_since) > 0.42
        ):
            self.tune_place(self.locked_place, silent=True)

        # World Tour Auto-Jump timer (jumps smoothly across the globe every configured interval!)
        tour_sec = TOUR_PRESETS[self.tour_idx][0]
        if tour_sec > 0:
            if self.mode != "globe":
                # Pause countdown cleanly while browsing drawers/search/settings
                self.tour_next_at = max(self.tour_next_at, now + 2.0)
            elif not self.fly_active:
                if self.tour_next_at <= 0.0:
                    self.tour_next_at = now + tour_sec
                elif now >= self.tour_next_at:
                    self.teleport_random(is_tour=True)

        # Update live FFT spectrum bars
        snap = self.engine.snapshot()
        raw_b, is_live = self.fft.snapshot()
        for i in range(len(self.eq_bars)):
            if snap["state"] == "playing" and is_live:
                tgt = raw_b[i]
                self.eq_bars[i] += (tgt - self.eq_bars[i]) * (0.68 if tgt > self.eq_bars[i] else 0.24)
            else:
                self.eq_bars[i] *= 0.80

    # -----------------------------------------------------------------------
