#!/usr/bin/env python3
"""ROM Downloader Gamepad, Pointer/Mouse & OSK Input Controller."""

import ctypes
import time

from metro_gfx import SDL_Event, sdl, SCREEN_W, SCREEN_H
from ui.views import OSK_ROWS, VISIBLE_ROWS

BTN_A      = 3
BTN_B      = 4
BTN_Y      = 5
BTN_X      = 6
BTN_L1     = 7
BTN_R1     = 8
BTN_SELECT = 9
BTN_START  = 10
BTN_F      = 11
BTN_L3     = 12
BTN_L2     = 13
BTN_R2     = 14


class RomDownloaderInputMixin:
    """Handles D-Pad, gamepad buttons, stick/USB mouse, and OSK search input."""

    def _press_osk_key(self, key: str):
        if key == "SEARCH":
            self.search_query = self.osk_buf.strip()
            self.osk_open = False
            self.page = 1
            self._fetch_catalog_async()
        elif key == "CANCEL":
            self.osk_open = False
        elif key == "CLEAR":
            self.osk_buf = ""
        elif key == "BKSP":
            self.osk_buf = self.osk_buf[:-1]
        elif key == "SPACE":
            if len(self.osk_buf) < 36:
                self.osk_buf += " "
        else:
            if len(self.osk_buf) < 36:
                self.osk_buf += key

    def _on_click(self, mx: int, my: int) -> bool:
        for x1, y1, x2, y2, kind, val in reversed(self.hits):
            if x1 <= mx < x2 and y1 <= my < y2:
                if self.osk_open:
                    if kind == "osk_key":
                        self._press_osk_key(val)
                        return True
                    return False

                if kind == "back":
                    if self.view_mode != "browse":
                        self.view_mode = "browse"
                    else:
                        self.downloader.cancel()
                        self.running = False
                elif kind == "prov_prev":
                    self._switch_provider(-1)
                elif kind == "prov_next":
                    self._switch_provider(1)
                elif kind == "cons_prev":
                    self._switch_console(-1)
                elif kind == "cons_next":
                    self._switch_console(1)
                elif kind == "open_search":
                    self.osk_buf = self.search_query
                    self.osk_open = True
                elif kind == "clear_search":
                    self.search_query = ""
                    self.page = 1
                    self._fetch_catalog_async()
                elif kind == "toggle_downloads":
                    self.view_mode = "browse" if self.view_mode == "downloads" else "downloads"
                elif kind == "page_prev" and self.page > 1:
                    self.page -= 1
                    self._fetch_catalog_async()
                elif kind == "page_next" and self.has_more:
                    self.page += 1
                    self._fetch_catalog_async()
                elif kind == "row":
                    self.sel_idx = val
                    self._clamp_cursor(len(self.entries))
                elif kind == "dl_row":
                    self.sel_idx = val[0]
                    self._start_download(val[1])
                elif kind == "dl_sel":
                    if self.entries:
                        self._clamp_cursor(len(self.entries))
                        self._start_download(self.entries[self.sel_idx])
                elif kind == "cancel_dl":
                    self.downloader.cancel()
                    self._show_toast("Cancelling download...")
                elif kind == "toggle_extract":
                    self.auto_extract = not self.auto_extract
                    self._show_toast(f"Auto-Extract Archives: {'ON' if self.auto_extract else 'OFF'}")
                elif kind == "toggle_del_arc":
                    self.delete_archive = not self.delete_archive
                    self._show_toast(f"Delete Archive After Extract: {'ON' if self.delete_archive else 'OFF'}")
                elif kind == "dl_hist_row":
                    self.dl_sel = val
                elif kind == "extract_rec":
                    self._extract_record(val)
                return True
        return False

    def _on_dpad(self, dx: int, dy: int):
        if self.osk_open:
            if dy != 0:
                self.osk_r = (self.osk_r + dy) % len(OSK_ROWS)
                self.osk_c = min(self.osk_c, len(OSK_ROWS[self.osk_r]) - 1)
            if dx != 0:
                self.osk_c = (self.osk_c + dx) % len(OSK_ROWS[self.osk_r])
            return

        if self.view_mode == "downloads":
            hist = self.downloader.snapshot()["history"]
            if dy != 0 and hist:
                self.dl_sel = max(0, min(len(hist) - 1, self.dl_sel + dy))
            return

        if dy != 0 and self.entries:
            self.sel_idx = max(0, min(len(self.entries) - 1, self.sel_idx + dy))
            self._clamp_cursor(len(self.entries))
        elif dx < 0 and self.page > 1:
            self.page -= 1
            self._fetch_catalog_async()
        elif dx > 0 and self.has_more:
            self.page += 1
            self._fetch_catalog_async()

    def poll_inputs(self, dt: float):
        ev = SDL_Event()
        while sdl.SDL_PollEvent(ctypes.byref(ev)):
            etype = int.from_bytes(ev.raw[0:4], "little")
            if etype == 0x100:
                self.downloader.cancel()
                self.running = False
            elif etype == 0x400:  # MOUSEMOTION
                self.mx = float(int.from_bytes(ev.raw[20:24], "little", signed=True))
                self.my = float(int.from_bytes(ev.raw[24:28], "little", signed=True))
                self.mouse_active = True
            elif etype == 0x401:  # MOUSEBUTTONDOWN
                mbtn = int(ev.raw[16])
                mx = int.from_bytes(ev.raw[20:24], "little", signed=True)
                my = int.from_bytes(ev.raw[24:28], "little", signed=True)
                self.mx, self.my, self.mouse_active = float(mx), float(my), True
                if mbtn == 1:
                    self._on_click(mx, my)
            elif etype == 0x403:  # MOUSEWHEEL
                wy = int.from_bytes(ev.raw[20:24], "little", signed=True)
                if wy != 0 and not self.osk_open:
                    self._on_dpad(0, -2 if wy > 0 else 2)
            elif etype == 0x602:  # JOYHATMOTION
                hat = int(ev.raw[13])
                dx = (-1 if (hat & 8) else 0) + (1 if (hat & 2) else 0)
                dy = (-1 if (hat & 1) else 0) + (1 if (hat & 4) else 0)
                self.hat_dir = (dx, dy)
                self.hat_next_rep = time.time() + 0.28
                if dx or dy:
                    self.mouse_active = False
                    self._on_dpad(dx, dy)
            elif etype == 0x603:  # JOYBUTTONDOWN
                btn = int(ev.raw[12])
                self.btn_held[btn] = True
                if (self.btn_held.get(BTN_F) and btn == BTN_START) or (self.btn_held.get(BTN_START) and btn == BTN_F):
                    self.downloader.cancel()
                    self.running = False
                    continue

                if self.osk_open:
                    if btn in (BTN_A, BTN_L3):
                        if self.mouse_active and self._on_click(int(self.mx), int(self.my)):
                            pass
                        else:
                            self._press_osk_key(OSK_ROWS[self.osk_r][self.osk_c])
                    elif btn == BTN_B:
                        self.osk_open = False
                    elif btn == BTN_X:
                        self._press_osk_key("BKSP")
                    elif btn == BTN_START:
                        self._press_osk_key("SEARCH")
                    continue

                if btn in (BTN_A, BTN_L3):
                    if self.mouse_active and self._on_click(int(self.mx), int(self.my)):
                        pass
                    elif self.view_mode == "downloads":
                        hist = self.downloader.snapshot()["history"]
                        if hist:
                            self._extract_record(hist[min(self.dl_sel, len(hist) - 1)])
                    elif self.entries:
                        self._clamp_cursor(len(self.entries))
                        self._start_download(self.entries[self.sel_idx])
                elif btn == BTN_B:
                    if self.downloader.busy:
                        self.downloader.cancel()
                        self._show_toast("Cancelling...")
                    elif self.view_mode != "browse":
                        self.view_mode = "browse"
                    else:
                        self.running = False
                elif btn == BTN_X:
                    self.osk_buf = self.search_query
                    self.osk_open = True
                elif btn == BTN_Y:
                    self.auto_extract = not self.auto_extract
                    self._show_toast(f"Auto-Extract Archives: {'ON' if self.auto_extract else 'OFF'}")
                elif btn == BTN_L1:
                    self._switch_console(-1)
                elif btn == BTN_R1:
                    self._switch_console(1)
                elif btn == BTN_L2:
                    self._switch_provider(-1)
                elif btn == BTN_R2:
                    self._switch_provider(1)
            elif etype == 0x604:
                self.btn_held[int(ev.raw[12])] = False

        now = time.time()
        if self.hat_dir[1] != 0 and now >= self.hat_next_rep:
            self._on_dpad(0, self.hat_dir[1])
            self.hat_next_rep = now + 0.085

        if self.joy and self.joy_axes >= 2:
            ax0 = sdl.SDL_JoystickGetAxis(self.joy, 0)
            ax1 = sdl.SDL_JoystickGetAxis(self.joy, 1)
            if (ax0 * ax0 + ax1 * ax1) ** 0.5 > 5500:
                self.mouse_active = True
                spd = 120.0 if self.btn_held.get(BTN_B) else 340.0
                self.mx = max(0.0, min(SCREEN_W - 1.0, self.mx + (ax0 / 32767.0) * spd * dt))
                self.my = max(0.0, min(SCREEN_H - 1.0, self.my + (ax1 / 32767.0) * spd * dt))
            if self.joy_axes >= 4 and not self.osk_open and now >= self.rstick_next:
                ry = sdl.SDL_JoystickGetAxis(self.joy, 3)
                if abs(ry) > 10000:
                    self._on_dpad(0, 1 if ry > 0 else -1)
                    self.rstick_next = now + 0.09
