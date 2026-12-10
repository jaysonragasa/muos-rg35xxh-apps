#!/usr/bin/env python3
"""Asynchronous Station & Podcast Artwork Cache (WebP/PNG/JPG -> SDL_Texture)."""

import collections
import ctypes
import hashlib
import os
import queue
import re
import threading
import urllib.request

from radio_core.constants import *  # noqa: F401,F403
from radio_core.sdl_gfx import sdl, img

class LogoManager:
    def __init__(self, renderer):
        self.rend = renderer
        os.makedirs(LOGO_CACHE_DIR, exist_ok=True)
        self.textures = collections.OrderedDict()  # station_id -> (tex, w, h)
        self.failed = set()
        self.pending = set()
        self.download_q = queue.Queue()
        self.ready_q = queue.Queue()
        self.running = True
        self.max_textures = 72

        for _ in range(3):
            t = threading.Thread(target=self._worker, daemon=True)
            t.start()

    def _cache_key(self, station: dict) -> str:
        url = station.get("logo", "")
        if url:
            return hashlib.md5(url.encode("utf-8", "ignore")).hexdigest()[:12]
        return str(station.get("id", "none"))

    def _cache_path(self, station: dict) -> str:
        key = self._cache_key(station)
        url = station.get("logo", "")
        ext = ".webp"
        m = re.search(r"\.(webp|png|jpg|jpeg)(?:\?|$)", url, re.I)
        if m:
            ext = "." + m.group(1).lower()
        return os.path.join(LOGO_CACHE_DIR, f"img_{key}{ext}")

    def get_texture(self, station: dict):
        key = self._cache_key(station)
        if key in self.textures:
            self.textures.move_to_end(key)
            return self.textures[key]
        if key in self.failed:
            return None

        path = self._cache_path(station)
        if os.path.exists(path) and os.path.getsize(path) > 100:
            if key not in self.pending:
                self.pending.add(key)
                self.ready_q.put((key, path))
            return None

        url = station.get("logo", "")
        if url and key not in self.pending:
            self.pending.add(key)
            self.download_q.put((key, url, path))
        return None

    def _worker(self):
        while self.running:
            try:
                sid, url, path = self.download_q.get(timeout=0.3)
            except queue.Empty:
                continue
            try:
                req = urllib.request.Request(
                    url, headers={"User-Agent": "Mozilla/5.0"}
                )
                with urllib.request.urlopen(req, timeout=8) as resp:
                    data = resp.read()
                if len(data) > 100:
                    tmp = path + ".tmp"
                    with open(tmp, "wb") as f:
                        f.write(data)
                    os.replace(tmp, path)
                    self.ready_q.put((sid, path))
                else:
                    self.failed.add(sid)
            except Exception:
                self.failed.add(sid)
            finally:
                self.download_q.task_done()

    def pump_gpu_uploads(self, max_per_frame: int = 2):
        """Must be called on main SDL thread."""
        loaded = 0
        while loaded < max_per_frame:
            try:
                sid, path = self.ready_q.get_nowait()
            except queue.Empty:
                break
            self.pending.discard(sid)
            if sid in self.textures:
                continue
            tex = img.IMG_LoadTexture(self.rend, path.encode("utf-8"))
            if tex:
                sdl.SDL_SetTextureBlendMode(tex, 1)  # SDL_BLENDMODE_BLEND for alpha reflections
                w = ctypes.c_int(0)
                h = ctypes.c_int(0)
                sdl.SDL_QueryTexture(tex, None, None, ctypes.byref(w), ctypes.byref(h))
                self.textures[sid] = (tex, w.value, h.value)
                while len(self.textures) > self.max_textures:
                    _, (old_tex, _, _) = self.textures.popitem(last=False)
                    sdl.SDL_DestroyTexture(old_tex)
            else:
                self.failed.add(sid)
            loaded += 1

    def shutdown(self):
        self.running = False
        for _, (tex, _, _) in list(self.textures.items()):
            sdl.SDL_DestroyTexture(tex)
        self.textures.clear()


