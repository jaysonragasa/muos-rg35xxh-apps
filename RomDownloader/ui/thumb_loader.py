#!/usr/bin/env python3
"""Async Thumbnail Downloader & Disk Cache for ROM Downloader."""

import hashlib
import os
import threading
import urllib.request

from core.models import CACHE_DIR

HDR = {"User-Agent": "Anbernic-RomDownloader/1.0"}


class AsyncThumbCache:
    """Downloads remote cover images asynchronously onto SD cache without blocking UI."""

    def __init__(self):
        self.thumb_dir = os.path.join(CACHE_DIR, "thumbs")
        os.makedirs(self.thumb_dir, exist_ok=True)
        self._lock = threading.Lock()
        self._inflight: set[str] = set()
        self._failed: set[str] = set()

    def get_local_path(self, url: str) -> str:
        if not url:
            return ""
        h = hashlib.md5(url.encode("utf-8", "ignore")).hexdigest()
        ext = ".png" if url.lower().endswith(".png") else ".jpg"
        p = os.path.join(self.thumb_dir, h + ext)
        if os.path.isfile(p) and os.path.getsize(p) > 64:
            return p
        with self._lock:
            if url in self._inflight or url in self._failed:
                return ""
            self._inflight.add(url)
        threading.Thread(target=self._fetch, args=(url, p), daemon=True).start()
        return ""

    def _fetch(self, url: str, dest: str):
        try:
            req = urllib.request.Request(url, headers=HDR)
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = resp.read(512 * 1024)
            if data and len(data) > 64:
                tmp = dest + ".tmp"
                with open(tmp, "wb") as f:
                    f.write(data)
                os.replace(tmp, dest)
            else:
                with self._lock:
                    self._failed.add(url)
        except Exception:
            with self._lock:
                self._failed.add(url)
        finally:
            with self._lock:
                self._inflight.discard(url)
