#!/usr/bin/env python3
"""
Boxart Scraper — Windows 8 Live Metro Companion App for Anbernic RG35XX H (muOS).

Features:
  - Clickable top KPI cards (ROMS IN SCOPE, HAVE BOXART, MISSING ART, DOWNLOADED)
    to browse filtered game lists directly.
  - Per-game scraping: click a game's [Scrape] button or press [A] on any game
    to scrape ONLY that game without re-scraping your entire library.
  - Live single-game preview on the right panel (boxart + system + filename).
  - Batch Auto-Scrape + non-destructive muOS global.json Name Cleaner.
"""

import ctypes
import os
import signal
import sys
import threading
import time

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from metro_gfx import MetroGFX, SDL_Event, sdl, SCREEN_W, SCREEN_H, clamp01
from scraper_engine import BoxartScraperEngine, scan_all_roms, apply_clean_names

# RG35XX H muOS-Keys button indices
BTN_A      = 3
BTN_B      = 4
BTN_Y      = 5
BTN_X      = 6
BTN_L1     = 7
BTN_R1     = 8
BTN_START  = 10
BTN_F      = 11
BTN_L3     = 12

KPI_MODES = [
    ("all",        "ROMS IN SCOPE", (27, 161, 226)),
    ("have",       "HAVE BOXART",   (0, 168, 84)),
    ("missing",    "MISSING ART",   (240, 163, 10)),
    ("downloaded", "DOWNLOADED",    (142, 68, 173)),
]

LIST_ROWS_VISIBLE = 7
LIST_ROW_H = 26


class MetroBoxartScraperApp:
    def __init__(self):
        self.running = True
        self.gfx = MetroGFX()
        self.joy = sdl.SDL_JoystickOpen(0) if sdl.SDL_NumJoysticks() > 0 else None
        self.joy_axes = sdl.SDL_JoystickNumAxes(self.joy) if self.joy else 0

        self.engine = BoxartScraperEngine()
        self.roms = []
        self.sys_filters = ["All Systems"]
        self.filter_idx = 0
        self.overwrite = False
        self.clean_names = True

        # View state: "log" | "all" | "have" | "missing" | "downloaded"
        self.view_mode = "log"
        self.list_sel = 0
        self.list_scroll = 0
        self.checked_keys = set()  # {(folder, stem)} multi-selected in game lists
        self._pending_evict_paths = []
        self._pending_lock = threading.Lock()
        self._rescan()

        self.anim_t = 0.0
        self.mx = float(SCREEN_W // 2)
        self.my = float(SCREEN_H // 2)
        self.mouse_active = False
        self.btn_held = {}
        self.hat_dir = (0, 0)
        self.hat_next_rep = 0.0
        self.rstick_next = 0.0
        self.hits = []
        self.toast = ""
        self.toast_until = 0.0

    def _rescan(self):
        self.roms = scan_all_roms()
        flds = sorted({r["folder"] for r in self.roms}, key=lambda s: s.lower())
        self.sys_filters = ["All Systems"] + flds
        self.filter_idx = min(self.filter_idx, len(self.sys_filters) - 1)

    def _filtered_roms(self) -> list[dict]:
        flt = self.sys_filters[self.filter_idx]
        if flt == "All Systems":
            return self.roms
        return [r for r in self.roms if r["folder"] == flt]

    def _list_roms_for_mode(self, mode: str, snap: dict | None = None) -> list[dict]:
        base = self._filtered_roms()
        if mode == "all":
            return base
        if mode == "have":
            return [r for r in base if r["has_box"]]
        if mode == "missing":
            return [r for r in base if not r["has_box"]]
        if mode == "downloaded":
            dl_ids = (snap or self.engine.snapshot()).get("downloaded_ids", set())
            return [r for r in base if (r["folder"], r["stem"]) in dl_ids]
        return []

    def _clamp_list_cursor(self, count: int):
        if count <= 0:
            self.list_sel = 0
            self.list_scroll = 0
            return
        self.list_sel = max(0, min(self.list_sel, count - 1))
        if self.list_sel < self.list_scroll:
            self.list_scroll = self.list_sel
        elif self.list_sel >= self.list_scroll + LIST_ROWS_VISIBLE:
            self.list_scroll = self.list_sel - LIST_ROWS_VISIBLE + 1
        max_sc = max(0, count - LIST_ROWS_VISIBLE)
        self.list_scroll = max(0, min(self.list_scroll, max_sc))

    def _set_view_mode(self, mode: str, toggle_to_log: bool = True):
        if toggle_to_log and self.view_mode == mode:
            self.view_mode = "log"
            return
        self.view_mode = mode
        self.list_sel = 0
        self.list_scroll = 0

    def _show_toast(self, msg: str, dur: float = 2.4):
        self.toast = msg
        self.toast_until = time.time() + dur

    def _evict_cached_images(self):
        with self._pending_lock:
            paths = list(self._pending_evict_paths)
            self._pending_evict_paths.clear()
        for p in paths:
            cached = self.gfx.img_cache.pop(p, None)
            if cached and cached[0]:
                sdl.SDL_DestroyTexture(cached[0])

    def _rom_key(self, rom: dict) -> tuple[str, str]:
        return (rom["folder"], rom["stem"])

    def _checked_in_list(self, items: list[dict]) -> list[dict]:
        return [r for r in items if self._rom_key(r) in self.checked_keys]

    def _toggle_check_rom(self, rom: dict):
        k = self._rom_key(rom)
        if k in self.checked_keys:
            self.checked_keys.discard(k)
        else:
            self.checked_keys.add(k)

    def _toggle_select_all(self):
        items = self._list_roms_for_mode(self.view_mode)
        if not items:
            return
        keys = {self._rom_key(r) for r in items}
        if keys.issubset(self.checked_keys):
            self.checked_keys -= keys
            self._show_toast("Cleared selection")
        else:
            self.checked_keys |= keys
            self._show_toast(f"Selected all {len(items)} game(s) in list")

    def _scrape_selected_list(self):
        if self.engine.running:
            self._show_toast("Scrape already running — press [B] to stop")
            return
        items = self._list_roms_for_mode(self.view_mode)
        if not items:
            self._show_toast("No games in this list")
            return
        checked = self._checked_in_list(items)
        if len(checked) > 1:
            self._show_toast(f"Scraping {len(checked)} selected games...", dur=2.5)
            paths = [r["box_path"] for r in checked]

            def _on_batch_done():
                with self._pending_lock:
                    self._pending_evict_paths.extend(paths)
                self._rescan()
                self._show_toast(f"Finished scraping {len(checked)} selected games!", dur=2.6)

            self.engine.start_async(
                checked, overwrite=True, clean_names=self.clean_names, on_done=_on_batch_done,
            )
            return
        if len(checked) == 1:
            self._scrape_single(checked[0])
            return
        self._clamp_list_cursor(len(items))
        self._scrape_single(items[self.list_sel])

    def _scrape_single(self, rom: dict):
        if self.engine.running:
            self._show_toast("Scrape already running — press [B] to stop")
            return
        if not rom:
            self._show_toast("No game selected")
            return
        self._show_toast(f"Scraping: {rom['clean_name']}...", dur=2.5)

        def _on_single_done(r, ok, info):
            if ok:
                with self._pending_lock:
                    self._pending_evict_paths.append(r["box_path"])
                self._show_toast(f"Found boxart: {r['clean_name']}", dur=2.6)
            else:
                self._show_toast(f"No match ({info}): {r['clean_name']}", dur=2.8)

        self.engine.scrape_single_async(rom, clean_names=self.clean_names, on_done=_on_single_done)

    def _start_or_stop(self):
        if self.engine.running:
            self.engine.stop()
            self._show_toast("Stopping scrape...")
        else:
            targets = self._filtered_roms()
            if not targets:
                self._show_toast("No ROMs found to scrape")
                return
            self.engine.start_async(
                targets, overwrite=self.overwrite, clean_names=self.clean_names,
                on_done=self._rescan,
            )

    def _clean_only(self):
        if self.engine.running:
            return
        if self.view_mode != "log":
            items = self._list_roms_for_mode(self.view_mode)
            if items:
                checked = self._checked_in_list(items)
                targets = checked if checked else [items[min(self.list_sel, len(items) - 1)]]
                n = apply_clean_names(targets)
                if len(targets) == 1:
                    rom = targets[0]
                    msg = f"Cleaned name: {rom['clean_name']}" if n else f"Already clean: {rom['clean_name']}"
                else:
                    msg = f"Cleaned {n} of {len(targets)} selected ROM name(s)!"
                self._show_toast(msg)
                return
        targets = self._filtered_roms()
        n = apply_clean_names(targets)
        self._show_toast(f"Cleaned {n} ROM display name(s) in global.json!")

    def _move_list(self, delta: int):
        if self.view_mode == "log":
            # Jump straight into Missing Art (or All ROMs if none missing) when pressing D-Pad Up/Down
            missing = self._list_roms_for_mode("missing")
            self._set_view_mode("missing" if missing else "all", toggle_to_log=False)
            return
        items = self._list_roms_for_mode(self.view_mode)
        if not items:
            return
        self.list_sel = max(0, min(len(items) - 1, self.list_sel + delta))
        self._clamp_list_cursor(len(items))

    def _cycle_kpi_tab(self, delta: int):
        order = [k for k, _, _ in KPI_MODES]
        if self.view_mode not in order:
            self._set_view_mode("missing" if delta > 0 else "all", toggle_to_log=False)
            return
        idx = (order.index(self.view_mode) + delta) % len(order)
        self._set_view_mode(order[idx], toggle_to_log=False)

    def _on_click(self, mx: int, my: int) -> bool:
        for x1, y1, x2, y2, kind, val in reversed(self.hits):
            if x1 <= mx < x2 and y1 <= my < y2:
                if kind == "back":
                    if self.view_mode != "log":
                        self.view_mode = "log"
                    else:
                        self.engine.stop()
                        self.running = False
                elif kind == "kpi":
                    self._set_view_mode(val, toggle_to_log=True)
                elif kind == "show_log":
                    self.view_mode = "log"
                elif kind == "row":
                    self.list_sel = val
                    items = self._list_roms_for_mode(self.view_mode)
                    self._clamp_list_cursor(len(items))
                elif kind == "check_row":
                    self.list_sel = val[0]
                    self._toggle_check_rom(val[1])
                elif kind == "select_all":
                    self._toggle_select_all()
                elif kind == "scrape_one":
                    self.list_sel = val[0]
                    self._scrape_single(val[1])
                elif kind == "scrape_sel":
                    self._scrape_selected_list()
                elif kind == "start":
                    self._start_or_stop()
                elif kind == "clean":
                    self._clean_only()
                elif kind == "overwrite":
                    self.overwrite = not self.overwrite
                    self._show_toast(f"Overwrite Existing Art: {'ON' if self.overwrite else 'OFF'}")
                elif kind == "filter_prev":
                    self.filter_idx = (self.filter_idx - 1) % len(self.sys_filters)
                    self.list_sel = 0
                    self.list_scroll = 0
                elif kind == "filter_next":
                    self.filter_idx = (self.filter_idx + 1) % len(self.sys_filters)
                    self.list_sel = 0
                    self.list_scroll = 0
                return True
        return False

    def poll_inputs(self, dt: float):
        ev = SDL_Event()
        while sdl.SDL_PollEvent(ctypes.byref(ev)):
            etype = int.from_bytes(ev.raw[0:4], "little")
            if etype == 0x100:
                self.engine.stop()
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
                if wy != 0 and self.view_mode != "log":
                    self._move_list(-2 if wy > 0 else 2)
            elif etype == 0x602:  # JOYHATMOTION (D-Pad)
                hat = int(ev.raw[13])
                dx = (-1 if (hat & 8) else 0) + (1 if (hat & 2) else 0)
                dy = (-1 if (hat & 1) else 0) + (1 if (hat & 4) else 0)
                self.hat_dir = (dx, dy)
                self.hat_next_rep = time.time() + 0.28
                if dy != 0:
                    self.mouse_active = False
                    self._move_list(dy)
                elif dx != 0:
                    self.mouse_active = False
                    self._cycle_kpi_tab(dx)
            elif etype == 0x603:  # JOYBUTTONDOWN
                btn = int(ev.raw[12])
                self.btn_held[btn] = True
                if (self.btn_held.get(BTN_F) and btn == BTN_START) or (self.btn_held.get(BTN_START) and btn == BTN_F):
                    self.engine.stop()
                    self.running = False
                    continue
                if btn in (BTN_A, BTN_L3):
                    if self.mouse_active and self._on_click(int(self.mx), int(self.my)):
                        pass
                    elif self.view_mode != "log":
                        self._scrape_selected_list()
                    else:
                        self._start_or_stop()
                elif btn == BTN_B:
                    if self.engine.running:
                        self.engine.stop()
                        self._show_toast("Stopping scrape...")
                    elif self.view_mode != "log":
                        self.view_mode = "log"
                    else:
                        self.running = False
                elif btn == BTN_X:
                    self._clean_only()
                elif btn == BTN_Y:
                    if self.view_mode != "log":
                        items = self._list_roms_for_mode(self.view_mode)
                        if items:
                            self._clamp_list_cursor(len(items))
                            self._toggle_check_rom(items[self.list_sel])
                    else:
                        self.overwrite = not self.overwrite
                        self._show_toast(f"Overwrite Existing: {'ON' if self.overwrite else 'OFF'}")
                elif btn == BTN_L1:
                    self.filter_idx = (self.filter_idx - 1) % len(self.sys_filters)
                    self.list_sel = 0
                    self.list_scroll = 0
                elif btn == BTN_R1:
                    self.filter_idx = (self.filter_idx + 1) % len(self.sys_filters)
                    self.list_sel = 0
                    self.list_scroll = 0
            elif etype == 0x604:
                self.btn_held[int(ev.raw[12])] = False

        # D-Pad auto-repeat for smooth list scrolling
        now = time.time()
        if self.hat_dir[1] != 0 and now >= self.hat_next_rep:
            self._move_list(self.hat_dir[1])
            self.hat_next_rep = now + 0.085

        # Left Stick cursor + Right Stick list scroll
        if self.joy and self.joy_axes >= 2:
            ax0 = sdl.SDL_JoystickGetAxis(self.joy, 0)
            ax1 = sdl.SDL_JoystickGetAxis(self.joy, 1)
            if (ax0 * ax0 + ax1 * ax1) ** 0.5 > 5500:
                self.mouse_active = True
                spd = 120.0 if self.btn_held.get(BTN_B) else 340.0
                self.mx = max(0.0, min(SCREEN_W - 1.0, self.mx + (ax0 / 32767.0) * spd * dt))
                self.my = max(0.0, min(SCREEN_H - 1.0, self.my + (ax1 / 32767.0) * spd * dt))
            if self.joy_axes >= 4 and self.view_mode != "log" and now >= self.rstick_next:
                ry = sdl.SDL_JoystickGetAxis(self.joy, 3)
                if abs(ry) > 10000:
                    self._move_list(1 if ry > 0 else -1)
                    self.rstick_next = now + 0.09

    def _render_kpi_cards(self, g, filtered: list[dict], snap: dict):
        have_art = sum(1 for r in filtered if r["has_box"])
        missing = len(filtered) - have_art
        dl_ids = snap.get("downloaded_ids", set())
        dl_in_scope = sum(1 for r in filtered if (r["folder"], r["stem"]) in dl_ids)
        counts = {
            "all":        str(len(filtered)),
            "have":       str(have_art),
            "missing":    str(missing),
            "downloaded": str(dl_in_scope if dl_in_scope else snap["found"]),
        }
        mx, my = int(self.mx), int(self.my)
        for i, (mode, lbl, col) in enumerate(KPI_MODES):
            kx = 20 + i * 152
            ky, kw, kh = 68, 144, 64
            active = (self.view_mode == mode)
            hovered = self.mouse_active and (kx <= mx < kx + kw and ky <= my < ky + kh)
            bg_a = 155 if active else (125 if hovered else 95)
            g.fill_rect(kx, ky, kw, kh, (12, 34, 58) if active else (0, 0, 0), bg_a)
            g.fill_rect(kx, ky, 5, kh, col)
            if active:
                g.fill_rect(kx, ky, kw, 3, col)
                g.draw_rect(kx, ky, kw, kh, (255, 255, 255), 235, thick=2)
            elif hovered:
                g.draw_rect(kx, ky, kw, kh, (255, 255, 255), 145)
            g.draw_text(lbl, kx + 12, ky + 8, g.f_micro, (220, 240, 255) if active else (190, 225, 250))
            g.draw_text(counts[mode], kx + 12, ky + 24, g.f_title, (255, 255, 255))
            cue = "ACTIVE" if active else "View list >"
            cue_col = col if active else (165, 208, 238)
            g.draw_text(cue, kx + kw - 8, ky + kh - 15, g.f_micro, cue_col, align="right")
            self.hits.append((kx, ky, kx + kw, ky + kh, "kpi", mode))

    def _render_log_panel(self, g, lx: int, ly: int, lw: int, lh: int, snap: dict):
        g.draw_text(snap["current_label"], lx + 12, ly + 10, g.f_sbold, (255, 255, 255), max_w=lw - 24)
        frac = clamp01(snap["done"] / float(max(1, snap["total"]))) if snap["total"] > 0 else 0.0
        g.fill_rect(lx + 12, ly + 32, lw - 24, 12, (255, 255, 255), 35)
        g.fill_rect(lx + 12, ly + 32, int((lw - 24) * frac), 12, (27, 195, 240))
        if snap["total"] > 0:
            g.draw_text(f"{snap['done']} / {snap['total']} ({int(frac * 100)}%)",
                        lx + lw - 12, ly + 48, g.f_micro, (190, 230, 255), align="right")

        g.draw_text("SCRAPE LOG  (click any top card to inspect list)", lx + 12, ly + 50, g.f_micro, (170, 215, 245))
        g.fill_rect(lx + 12, ly + 66, lw - 24, 174, (8, 16, 28), 165)
        logs = snap["logs"]
        if not logs:
            g.draw_text("Press [A] to download missing boxarts & clean names.",
                        lx + 20, ly + 78, g.f_small, (185, 215, 240))
            g.draw_text("Click MISSING ART above to view missing games and",
                        lx + 20, ly + 98, g.f_micro, (252, 206, 118))
            g.draw_text("scrape individual games one by one without re-scraping all!",
                        lx + 20, ly + 114, g.f_micro, (252, 206, 118))
        else:
            for li, ln in enumerate(logs[-10:]):
                col = (120, 240, 165) if ln.startswith("OK ") else (
                    (245, 195, 110) if ln.startswith("---") else (205, 230, 250))
                g.draw_text(ln, lx + 18, ly + 72 + li * 16, g.f_micro, col, max_w=lw - 36)

        by = ly + lh - 46
        b_col = (196, 48, 56) if snap["running"] else (0, 162, 86)
        b_lbl = "Stop Scrape [A]" if snap["running"] else "Auto-Scrape + Clean [A]"
        g.fill_rect(lx + 12, by, 176, 34, b_col, 245)
        g.draw_text(b_lbl, lx + 100, by + 17, g.f_sbold, (255, 255, 255), align="center_both")
        self.hits.append((lx + 12, by, lx + 188, by + 34, "start", None))

        g.fill_rect(lx + 196, by, 92, 34, (27, 138, 198), 235)
        g.draw_text("Clean [X]", lx + 242, by + 17, g.f_sbold, (255, 255, 255), align="center_both")
        self.hits.append((lx + 196, by, lx + 288, by + 34, "clean", None))

        g.fill_rect(lx + 296, by, 78, 34, (218, 138, 18) if self.overwrite else (64, 78, 98), 235)
        g.draw_text(f"All:{'ON' if self.overwrite else 'OFF'}", lx + 335, by + 17, g.f_micro,
                    (255, 255, 255), align="center_both")
        self.hits.append((lx + 296, by, lx + 374, by + 34, "overwrite", None))

    def _render_game_list_panel(self, g, lx: int, ly: int, lw: int, lh: int, items: list[dict], snap: dict):
        meta = dict((m, (lbl, col)) for m, lbl, col in KPI_MODES)
        title, accent = meta.get(self.view_mode, ("GAMES", (27, 161, 226)))
        self._clamp_list_cursor(len(items))

        checked_items = self._checked_in_list(items)
        all_checked = bool(items) and (len(checked_items) == len(items))

        # Panel Header + Back to Log pill
        g.fill_rect(lx + 12, ly + 10, 4, 20, accent)
        hdr_txt = f"{title} ({len(items)})" + (f"  •  {len(checked_items)} checked" if checked_items else "")
        g.draw_text(hdr_txt, lx + 22, ly + 12, g.f_sbold, (255, 255, 255), max_w=lw - 118)
        log_x = lx + lw - 86
        g.fill_rect(log_x, ly + 8, 74, 22, (255, 255, 255), 34)
        g.draw_rect(log_x, ly + 8, 74, 22, (255, 255, 255), 115)
        g.draw_text("Log [B]", log_x + 37, ly + 19, g.f_micro, (255, 255, 255), align="center_both")
        self.hits.append((log_x, ly + 8, log_x + 74, ly + 30, "show_log", None))

        # Compact live status bar (shows single-game / selected scrape status without leaving list!)
        sy = ly + 36
        g.fill_rect(lx + 12, sy, lw - 24, 18, (8, 16, 28), 160)
        if snap["running"]:
            frac = clamp01(snap["done"] / float(max(1, snap["total"]))) if snap["total"] > 0 else 0.0
            g.fill_rect(lx + 12, sy + 15, int((lw - 24) * max(0.18, frac)), 3, (27, 195, 240))
        st_col = (120, 240, 165) if snap["current_label"].startswith(("Downloaded:", "Complete!")) else (
            (252, 196, 100) if snap["current_label"].startswith("Not found") else (195, 228, 252)
        )
        g.draw_text(snap["current_label"], lx + 18, sy + 3, g.f_micro, st_col, max_w=lw - 36)

        # Scrollable Game List
        list_x, list_y = lx + 12, ly + 58
        list_w = lw - 24
        list_h = LIST_ROWS_VISIBLE * LIST_ROW_H
        g.fill_rect(list_x, list_y, list_w, list_h, (8, 16, 28), 170)

        if not items:
            empty_msg = (
                "All games in scope already have boxart!" if self.view_mode == "missing"
                else ("No games downloaded yet in this session." if self.view_mode == "downloaded"
                      else "No games found in this filter.")
            )
            g.draw_text(empty_msg, list_x + list_w // 2, list_y + list_h // 2,
                        g.f_small, (175, 210, 238), align="center_both")
        else:
            sb_w = 6 if len(items) > LIST_ROWS_VISIBLE else 0
            row_w = list_w - sb_w - 2
            mx, my = int(self.mx), int(self.my)
            vis_end = min(len(items), self.list_scroll + LIST_ROWS_VISIBLE)
            for idx in range(self.list_scroll, vis_end):
                r = items[idx]
                ry = list_y + (idx - self.list_scroll) * LIST_ROW_H
                is_sel = (idx == self.list_sel)
                is_chk = (self._rom_key(r) in self.checked_keys)
                is_hov = self.mouse_active and (list_x <= mx < list_x + row_w and ry <= my < ry + LIST_ROW_H)
                if is_sel:
                    g.fill_rect(list_x + 1, ry + 1, row_w - 1, LIST_ROW_H - 2, (24, 96, 152), 225)
                    g.fill_rect(list_x + 1, ry + 1, 3, LIST_ROW_H - 2, accent)
                elif is_chk:
                    g.fill_rect(list_x + 1, ry + 1, row_w - 1, LIST_ROW_H - 2, (20, 74, 118), 155)
                elif is_hov:
                    g.fill_rect(list_x + 1, ry + 1, row_w - 1, LIST_ROW_H - 2, (255, 255, 255), 26)
                elif idx % 2 == 1:
                    g.fill_rect(list_x + 1, ry + 1, row_w - 1, LIST_ROW_H - 2, (255, 255, 255), 10)

                # Multi-select Checkbox
                cb_x, cb_y = list_x + 7, ry + 6
                if is_chk:
                    g.fill_rect(cb_x, cb_y, 14, 14, (27, 161, 226), 255)
                    g.draw_rect(cb_x, cb_y, 14, 14, (255, 255, 255), 220)
                    g.draw_text("v", cb_x + 7, cb_y + 7, g.f_micro, (255, 255, 255), align="center_both")
                else:
                    g.fill_rect(cb_x, cb_y, 14, 14, (12, 24, 42), 200)
                    g.draw_rect(cb_x, cb_y, 14, 14, (165, 205, 235), 190)
                self.hits.append((list_x + 2, ry, list_x + 25, ry + LIST_ROW_H, "check_row", (idx, r)))

                # Status dot + System badge + Clean Name
                dot_c = (72, 224, 128) if r["has_box"] else (245, 172, 32)
                g.fill_rect(list_x + 26, ry + 10, 5, 5, dot_c)
                sys_tag = r["folder"][:6]
                g.fill_rect(list_x + 35, ry + 5, 42, 16, (255, 255, 255), 28)
                g.draw_text(sys_tag, list_x + 56, ry + 13, g.f_micro, (195, 232, 255), align="center_both", max_w=38)

                btn_w = 52
                btn_x = list_x + row_w - btn_w - 4
                name_max_w = btn_x - (list_x + 83) - 4
                g.draw_text(r["clean_name"], list_x + 83, ry + 6, g.f_small, (255, 255, 255), max_w=name_max_w)

                # Row select hit area (middle of row)
                self.hits.append((list_x + 25, ry, btn_x - 2, ry + LIST_ROW_H, "row", idx))

                # Per-game [Scrape] pill button on each row!
                s_col = (0, 162, 86) if not r["has_box"] else (27, 132, 188)
                g.fill_rect(btn_x, ry + 4, btn_w, 18, s_col, 235 if (is_sel or is_hov) else 185)
                g.draw_text("Scrape", btn_x + btn_w // 2, ry + 13, g.f_micro, (255, 255, 255), align="center_both")
                self.hits.append((btn_x, ry + 2, btn_x + btn_w, ry + LIST_ROW_H - 2, "scrape_one", (idx, r)))

            # Scrollbar
            if sb_w > 0:
                sb_x = list_x + list_w - sb_w
                g.fill_rect(sb_x, list_y + 2, sb_w - 1, list_h - 4, (255, 255, 255), 28)
                thumb_h = max(18, int((list_h - 4) * (LIST_ROWS_VISIBLE / float(len(items)))))
                max_sc = max(1, len(items) - LIST_ROWS_VISIBLE)
                thumb_y = list_y + 2 + int((list_h - 4 - thumb_h) * (self.list_scroll / float(max_sc)))
                g.fill_rect(sb_x, thumb_y, sb_w - 1, thumb_h, accent, 225)

        # Bottom action buttons: [Scrape Selected] [Select All] [Clean] [Log]
        by = ly + lh - 46
        if snap["running"]:
            g.fill_rect(lx + 12, by, 140, 34, (196, 48, 56), 245)
            g.draw_text("Stop Scrape [B]", lx + 82, by + 17, g.f_sbold, (255, 255, 255), align="center_both")
            self.hits.append((lx + 12, by, lx + 152, by + 34, "start", None))
        else:
            en = bool(items)
            s_lbl = f"Scrape ({len(checked_items)}) [A]" if checked_items else "Scrape Selected [A]"
            g.fill_rect(lx + 12, by, 140, 34, (0, 162, 86) if en else (62, 74, 92), 245)
            g.draw_text(s_lbl, lx + 82, by + 17, g.f_sbold, (255, 255, 255), align="center_both", max_w=132)
            if en:
                self.hits.append((lx + 12, by, lx + 152, by + 34, "scrape_sel", None))

        sa_col = (218, 138, 18) if all_checked else (52, 118, 178)
        sa_lbl = "Clear All" if all_checked else "Select All"
        g.fill_rect(lx + 158, by, 80, 34, sa_col if items else (56, 68, 86), 235)
        g.draw_text(sa_lbl, lx + 198, by + 17, g.f_sbold, (255, 255, 255), align="center_both")
        if items:
            self.hits.append((lx + 158, by, lx + 238, by + 34, "select_all", None))

        g.fill_rect(lx + 244, by, 72, 34, (27, 138, 198), 235)
        g.draw_text("Clean [X]", lx + 280, by + 17, g.f_sbold, (255, 255, 255), align="center_both")
        self.hits.append((lx + 244, by, lx + 316, by + 34, "clean", None))

        g.fill_rect(lx + 322, by, 52, 34, (64, 80, 104), 235)
        g.draw_text("Log", lx + 348, by + 17, g.f_sbold, (255, 255, 255), align="center_both")
        self.hits.append((lx + 322, by, lx + 374, by + 34, "show_log", None))

    def render(self):
        self._evict_cached_images()
        g = self.gfx
        self.hits = []
        g.clear(10, 44, 72)
        g.fill_vgrad(0, 0, SCREEN_W, SCREEN_H, (10, 48, 86), (14, 78, 122), steps=18)

        # Windows 8 Metro Header
        g.draw_circle(28, 30, 14, (255, 255, 255), 220)
        g.draw_circle(28, 30, 13, (255, 255, 255), 180)
        g.draw_text("<", 27, 30, g.f_h2, (255, 255, 255), align="center_both")
        self.hits.append((10, 12, 46, 48, "back", None))
        g.draw_text("Boxart Scraper", 54, 14, g.f_title, (255, 255, 255))
        g.draw_text("Libretro Thumbnails  •  muOS Name Cleaner", 56, 46, g.f_micro, (185, 228, 255))

        # System Filter Pill (top-right)
        flt = self.sys_filters[self.filter_idx]
        g.fill_rect(SCREEN_W - 216, 18, 26, 28, (255, 255, 255), 32)
        g.draw_text("<", SCREEN_W - 203, 32, g.f_sbold, (255, 255, 255), align="center_both")
        self.hits.append((SCREEN_W - 216, 18, SCREEN_W - 190, 46, "filter_prev", None))

        g.fill_rect(SCREEN_W - 188, 18, 140, 28, (0, 0, 0), 100)
        g.draw_text(flt, SCREEN_W - 118, 32, g.f_sbold, (255, 255, 255), align="center_both", max_w=132)

        g.fill_rect(SCREEN_W - 46, 18, 26, 28, (255, 255, 255), 32)
        g.draw_text(">", SCREEN_W - 33, 32, g.f_sbold, (255, 255, 255), align="center_both")
        self.hits.append((SCREEN_W - 46, 18, SCREEN_W - 20, 46, "filter_next", None))

        # ---- TOP 4 CLICKABLE LIVE KPI TILES ----
        filtered = self._filtered_roms()
        snap = self.engine.snapshot()
        self._render_kpi_cards(g, filtered, snap)

        # ---- LEFT PANEL: LIVE LOG OR CLICKABLE GAME LIST ----
        lx, ly, lw, lh = 20, 144, 386, 298
        g.fill_rect(lx, ly, lw, lh, (0, 0, 0), 95)

        list_items = []
        selected_rom = None
        if self.view_mode == "log":
            self._render_log_panel(g, lx, ly, lw, lh, snap)
        else:
            list_items = self._list_roms_for_mode(self.view_mode, snap)
            self._render_game_list_panel(g, lx, ly, lw, lh, list_items, snap)
            if list_items:
                selected_rom = list_items[self.list_sel]

        # ---- RIGHT PANEL: SELECTED GAME OR LATEST BOXART PREVIEW ----
        px, py, pw, ph = 418, 144, 202, 298
        g.fill_rect(px, py, pw, ph, (0, 0, 0), 95)
        ax, ay, aw, ah = px + 14, py + 30, pw - 28, 182
        g.fill_rect(ax, ay, aw, ah, (12, 24, 40), 230)

        if selected_rom is not None:
            g.draw_text("SELECTED GAME", px + 12, py + 10, g.f_micro, (185, 225, 250))
            if selected_rom["has_box"] and os.path.isfile(selected_rom["box_path"]):
                g.set_clip((ax, ay, aw, ah))
                g.blit_image_cover(selected_rom["box_path"], ax, ay, aw, ah)
                g.set_clip(None)
            else:
                g.draw_metro_icon("games", ax + aw // 2, ay + ah // 2 - 12, 46, self.anim_t)
                g.draw_text("Missing Boxart", ax + aw // 2, ay + ah // 2 + 34, g.f_small, (248, 188, 72), align="center")
            g.draw_rect(ax, ay, aw, ah, (255, 255, 255), 110)

            for li, ln in enumerate(g.wrap_text(selected_rom["clean_name"], g.f_sbold, pw - 24, max_lines=2)):
                g.draw_text(ln, px + 12, py + 220 + li * 15, g.f_sbold, (255, 255, 255))
            g.draw_text(f"System: {selected_rom['folder']} ({selected_rom['catalogue']})",
                        px + 12, py + 254, g.f_micro, (175, 218, 248), max_w=pw - 24)
            g.draw_text(f"ROM: {selected_rom['stem']}",
                        px + 12, py + 270, g.f_micro, (145, 182, 212), max_w=pw - 24)
        else:
            g.draw_text("LATEST BOXART", px + 12, py + 10, g.f_micro, (185, 225, 250))
            preview_p = snap["last_image_path"]
            preview_t = snap["last_image_title"]
            if not preview_p:
                for r in filtered:
                    if r["has_box"]:
                        preview_p, preview_t = r["box_path"], r["clean_name"]
                        break
            if preview_p and os.path.isfile(preview_p):
                g.set_clip((ax, ay, aw, ah))
                g.blit_image_cover(preview_p, ax, ay, aw, ah)
                g.set_clip(None)
            else:
                g.draw_metro_icon("games", ax + aw // 2, ay + ah // 2, 54, self.anim_t)
            g.draw_rect(ax, ay, aw, ah, (255, 255, 255), 110)

            if preview_t:
                for li, ln in enumerate(g.wrap_text(preview_t, g.f_sbold, pw - 24, max_lines=3)):
                    g.draw_text(ln, px + 12, py + 224 + li * 16, g.f_sbold, (255, 255, 255))
            else:
                g.draw_text("Waiting for scrape...", px + pw // 2, py + 244, g.f_small, (175, 205, 230), align="center")

        footer = (
            "[A] Scrape Selected   [Y] Check/Uncheck   [D-Pad] Browse/Tabs   [X] Clean   [B] Log"
            if self.view_mode != "log"
            else "[A] Scrape All   [Click Top Cards / D-Pad] View Lists   [X] Clean   [L1/R1] System   [B] Exit"
        )
        g.draw_text(footer, SCREEN_W // 2, SCREEN_H - 14, g.f_micro, (210, 235, 252), align="center_both")

        if time.time() < self.toast_until and self.toast:
            tw, _ = g.measure_text(self.toast, g.f_sbold)
            pw2 = min(SCREEN_W - 30, tw + 26)
            g.fill_rect(SCREEN_W - pw2 - 16, 14, pw2, 28, (16, 20, 28), 240)
            g.fill_rect(SCREEN_W - pw2 - 16, 14, 4, 28, (27, 161, 226))
            g.draw_text(self.toast, SCREEN_W - pw2 - 4, 21, g.f_sbold, (255, 255, 255))

        if self.mouse_active:
            g.draw_cursor(int(self.mx), int(self.my))
        g.present()

    def run(self):
        def _sig(_s, _f):
            self.engine.stop()
            self.running = False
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
                self.render()
                el = time.time() - now
                if el < 0.033:  # Smooth & cool ~30 FPS!
                    time.sleep(0.033 - el)
        finally:
            self.engine.stop()
            if self.joy:
                sdl.SDL_JoystickClose(self.joy)
            self.gfx.shutdown_sdl()


def main():
    MetroBoxartScraperApp().run()


if __name__ == "__main__":
    main()
