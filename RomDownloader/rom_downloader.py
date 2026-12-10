#!/usr/bin/env python3
"""
ROM Downloader — Modular Windows 8 Live Metro ROM Store & Extractor for Anbernic RG35XX H.

SOLID Architecture:
  - core/models.py        : Dataclasses & muOS /mnt/union/ROMS folder mapping
  - core/extractor.py     : Native .zip / .7z / .rar / .tar extractor
  - core/downloader.py    : Async streaming downloader + live progress & auto-extract
  - providers/base.py     : BaseRomProvider ABC & @RomProviderRegistry.register (Open/Closed!)
  - providers/*.py        : Pluggable sites (Internet Archive, Homebrew Hub, Custom HTTP Sites)
  - ui/views.py           : Windows 8 Metro UI & compact OSK Search
  - ui/input_ctrl.py      : Gamepad D-Pad, Stick/Mouse & OSK controls
"""

import os
import signal
import sys
import threading
import time

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from core.downloader import RomDownloadManager
from core.models import ConsoleOption, RomEntry
from metro_gfx import MetroGFX, SCREEN_W, SCREEN_H, sdl
from providers import RomProviderRegistry
from ui.input_ctrl import RomDownloaderInputMixin
from ui.thumb_loader import AsyncThumbCache
from ui.views import RomDownloaderViewsMixin, VISIBLE_ROWS


class RomDownloaderApp(RomDownloaderViewsMixin, RomDownloaderInputMixin):
    def __init__(self):
        self.running = True
        self.gfx = MetroGFX()
        self.joy = sdl.SDL_JoystickOpen(0) if sdl.SDL_NumJoysticks() > 0 else None
        self.joy_axes = sdl.SDL_JoystickNumAxes(self.joy) if self.joy else 0

        self.providers = RomProviderRegistry.create_all()
        self.prov_idx = 0
        self.cons_idx = 0
        self.search_query = ""
        self.page = 1
        self.has_more = False
        self.entries: list[RomEntry] = []
        self.loading_catalog = False
        self.catalog_error = ""
        self._fetch_seq = 0
        self._fetch_lock = threading.Lock()

        self.view_mode = "browse"  # "browse" | "downloads"
        self.sel_idx = 0
        self.scroll_idx = 0
        self.dl_sel = 0
        self.auto_extract = True
        self.delete_archive = True

        self.downloader = RomDownloadManager()
        self.thumbs = AsyncThumbCache()

        # OSK state
        self.osk_open = False
        self.osk_buf = ""
        self.osk_r = 1
        self.osk_c = 0

        # Pointer & input state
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

        self._fetch_catalog_async()

    def current_provider(self):
        return self.providers[self.prov_idx]

    def current_console(self) -> ConsoleOption:
        consoles = self.current_provider().list_consoles()
        self.cons_idx = min(self.cons_idx, max(0, len(consoles) - 1))
        return consoles[self.cons_idx]

    def _clamp_cursor(self, count: int):
        if count <= 0:
            self.sel_idx = 0
            self.scroll_idx = 0
            return
        self.sel_idx = max(0, min(self.sel_idx, count - 1))
        if self.sel_idx < self.scroll_idx:
            self.scroll_idx = self.sel_idx
        elif self.sel_idx >= self.scroll_idx + VISIBLE_ROWS:
            self.scroll_idx = self.sel_idx - VISIBLE_ROWS + 1
        max_sc = max(0, count - VISIBLE_ROWS)
        self.scroll_idx = max(0, min(self.scroll_idx, max_sc))

    def _show_toast(self, msg: str, dur: float = 2.5):
        self.toast = msg
        self.toast_until = time.time() + dur

    def _switch_provider(self, delta: int):
        self.prov_idx = (self.prov_idx + delta) % len(self.providers)
        self.cons_idx = 0
        self.page = 1
        self.view_mode = "browse"
        self._show_toast(f"Site: {self.current_provider().display_name}", dur=1.8)
        self._fetch_catalog_async()

    def _switch_console(self, delta: int):
        consoles = self.current_provider().list_consoles()
        self.cons_idx = (self.cons_idx + delta) % len(consoles)
        self.page = 1
        self.view_mode = "browse"
        self._fetch_catalog_async()

    def _fetch_catalog_async(self):
        prov = self.current_provider()
        cons = self.current_console()
        q = self.search_query
        pg = self.page
        with self._fetch_lock:
            self._fetch_seq += 1
            seq = self._fetch_seq
        self.loading_catalog = True
        self.catalog_error = ""
        self.sel_idx = 0
        self.scroll_idx = 0

        def _worker():
            try:
                items, more = prov.browse(cons.code, query=q, page=pg)
                with self._fetch_lock:
                    if seq != self._fetch_seq:
                        return
                    self.entries = items
                    self.has_more = more
                    self.catalog_error = ""
                    self.loading_catalog = False
            except Exception as exc:
                with self._fetch_lock:
                    if seq != self._fetch_seq:
                        return
                    self.entries = []
                    self.has_more = False
                    self.catalog_error = f"Fetch error: {str(exc)[:68]}"
                    self.loading_catalog = False

        threading.Thread(target=_worker, daemon=True).start()

    def _start_download(self, entry: RomEntry):
        if self.downloader.busy:
            self._show_toast("Download in progress — press [B] to cancel")
            return
        self._show_toast(f"Downloading {entry.title}...", dur=2.2)

        def _done(ok, msg, _rec):
            self._show_toast(msg if ok else f"Error: {msg[:60]}", dur=3.2)

        self.downloader.download_async(
            entry,
            self.current_provider(),
            auto_extract=self.auto_extract,
            delete_archive=self.delete_archive,
            on_done=_done,
        )

    def _extract_record(self, rec):
        if self.downloader.busy:
            self._show_toast("Busy — please wait")
            return
        self._show_toast(f"Extracting {rec.title}...", dur=2.2)

        def _done(ok, msg, _r):
            self._show_toast(msg if ok else f"Error: {msg[:60]}", dur=3.0)

        self.downloader.extract_existing_async(rec, delete_archive=self.delete_archive, on_done=_done)

    def run(self):
        def _sig(_s, _f):
            self.downloader.cancel()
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
                if el < 0.033:
                    time.sleep(0.033 - el)
        finally:
            self.downloader.cancel()
            if self.joy:
                sdl.SDL_JoystickClose(self.joy)
            self.gfx.shutdown_sdl()


def main():
    RomDownloaderApp().run()


if __name__ == "__main__":
    main()
