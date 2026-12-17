#!/usr/bin/env python3
"""Async Album / CD Cover Art fetcher (iTunes Search + Deezer fallback + local LRU disk cache)."""

import hashlib
import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request

from bt_core.constants import APP_DIR

CACHE_DIR = os.path.join(APP_DIR, "cache", "covers")
MAX_CACHED_COVERS = 120
MISS_RETRY_SEC = 120.0
USER_AGENT = "MuOS-BluetoothSpeaker/1.2"

_CLEAN_PARENS_RE = re.compile(r"\s*[\(\[].*?[\)\]]\s*")
_CLEAN_FEAT_RE = re.compile(r"\s+(?:feat\.?|ft\.?|featuring)\s+.*$", re.IGNORECASE)
_SPACE_RE = re.compile(r"\s+")


def _clean_query(s: str) -> str:
    if not s:
        return ""
    s = _CLEAN_PARENS_RE.sub(" ", s)
    s = _CLEAN_FEAT_RE.sub("", s)
    return _SPACE_RE.sub(" ", s).strip()


def _http_get(url: str, timeout: float = 4.0) -> bytes | None:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status == 200:
                return resp.read(2 * 1024 * 1024)
    except Exception:
        return None
    return None


def _lookup_itunes(title: str, artist: str, album: str) -> str | None:
    """Query Apple iTunes Search API (free, no key) and return a 300x300 cover URL."""
    q_parts = [p for p in (_clean_query(artist), _clean_query(title)) if p]
    if not q_parts and album:
        q_parts = [_clean_query(album)]
    if not q_parts:
        return None

    q = urllib.parse.quote(" ".join(q_parts))
    raw = _http_get(f"https://itunes.apple.com/search?term={q}&media=music&entity=song&limit=6")
    if not raw:
        return None
    try:
        data = json.loads(raw.decode("utf-8", "ignore"))
        results = data.get("results") or []
    except Exception:
        return None
    if not results:
        return None

    a_low = _clean_query(artist).lower()
    al_low = _clean_query(album).lower()
    t_low = _clean_query(title).lower()

    best_url = None
    best_score = -1
    for item in results:
        art = item.get("artworkUrl100") or item.get("artworkUrl60")
        if not art:
            continue
        score = 0
        ia = (item.get("artistName") or "").lower()
        ial = (item.get("collectionName") or "").lower()
        it = (item.get("trackName") or "").lower()
        if a_low and (a_low in ia or ia in a_low):
            score += 4
        if al_low and (al_low in ial or ial in al_low):
            score += 3
        if t_low and (t_low in it or it in t_low):
            score += 3
        if score > best_score:
            best_score = score
            best_url = art

    if not best_url:
        return None
    # Upgrade 100x100 thumbnail to crisp 300x300 cover art
    return re.sub(r"\d+x\d+bb\.", "300x300bb.", best_url)


def _lookup_deezer(title: str, artist: str, album: str) -> str | None:
    """Fallback cover lookup via Deezer public search API (free, no key)."""
    q_parts = [p for p in (_clean_query(artist), _clean_query(title)) if p]
    if not q_parts and album:
        q_parts = [_clean_query(album)]
    if not q_parts:
        return None

    q = urllib.parse.quote(" ".join(q_parts))
    raw = _http_get(f"https://api.deezer.com/search?q={q}&limit=5")
    if not raw:
        return None
    try:
        data = json.loads(raw.decode("utf-8", "ignore"))
        results = data.get("data") or []
    except Exception:
        return None
    for item in results:
        alb = item.get("album") or {}
        url = alb.get("cover_medium") or alb.get("cover_big") or alb.get("cover")
        if url:
            return url
    return None


class CoverArtService:
    """Non-blocking background album cover resolver with local disk caching."""

    def __init__(self, cache_dir: str = CACHE_DIR):
        self.cache_dir = cache_dir
        try:
            os.makedirs(self.cache_dir, exist_ok=True)
        except OSError:
            pass

        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._running = True
        self._pending: tuple[str, str, str, str] | None = None  # (key, title, artist, album)
        self._hits: dict[str, str] = {}        # key -> local file path
        self._misses: dict[str, float] = {}    # key -> timestamp of last failed lookup

        self._thread = threading.Thread(target=self._worker_loop, daemon=True)
        self._thread.start()

    @staticmethod
    def _make_key(title: str, artist: str, album: str) -> str:
        t = _clean_query(title).lower()
        a = _clean_query(artist).lower()
        al = _clean_query(album).lower()
        # Prefer artist + album for consistent cover caching across tracks on the same album
        raw = f"{a}|{al}" if (a and al) else f"{a}|{t}"
        if not raw.strip("|"):
            return ""
        return hashlib.md5(raw.encode("utf-8", "ignore")).hexdigest()

    def _cache_path(self, key: str) -> str:
        return os.path.join(self.cache_dir, f"{key}.jpg")

    def get_cover_path(self, title: str, artist: str, album: str) -> str | None:
        """O(1) non-blocking lookup: returns local image path if cached, else queues async fetch."""
        key = self._make_key(title, artist, album)
        if not key:
            return None

        now = time.time()
        with self._lock:
            hit = self._hits.get(key)
            if hit:
                return hit

            # Check existing disk cache once (supports offline playback of previously played songs!)
            disk_p = self._cache_path(key)
            if os.path.isfile(disk_p) and os.path.getsize(disk_p) > 512:
                self._hits[key] = disk_p
                return disk_p

            miss_ts = self._misses.get(key, 0.0)
            if now - miss_ts < MISS_RETRY_SEC:
                return None

            if not self._pending or self._pending[0] != key:
                self._pending = (key, title, artist, album)
                self._wake.set()
        return None

    def _prune_disk_cache(self):
        try:
            files = [
                os.path.join(self.cache_dir, fn)
                for fn in os.listdir(self.cache_dir)
                if fn.endswith(".jpg")
            ]
            if len(files) <= MAX_CACHED_COVERS:
                return
            files.sort(key=lambda p: os.path.getmtime(p))
            for old_p in files[:-MAX_CACHED_COVERS]:
                try:
                    os.remove(old_p)
                except OSError:
                    pass
        except OSError:
            pass

    def _worker_loop(self):
        while self._running:
            self._wake.wait(timeout=1.0)
            self._wake.clear()
            if not self._running:
                return

            with self._lock:
                job = self._pending
                self._pending = None
            if not job:
                continue

            key, title, artist, album = job
            art_url = _lookup_itunes(title, artist, album)
            if not art_url and self._running:
                art_url = _lookup_deezer(title, artist, album)

            saved_path = None
            if art_url and self._running:
                img_bytes = _http_get(art_url, timeout=5.0)
                if img_bytes and len(img_bytes) > 512:
                    dst = self._cache_path(key)
                    tmp = dst + ".tmp"
                    try:
                        with open(tmp, "wb") as f:
                            f.write(img_bytes)
                        os.replace(tmp, dst)
                        saved_path = dst
                        self._prune_disk_cache()
                    except OSError:
                        try:
                            os.remove(tmp)
                        except OSError:
                            pass

            with self._lock:
                if saved_path:
                    self._hits[key] = saved_path
                    self._misses.pop(key, None)
                else:
                    self._misses[key] = time.time()

    def shutdown(self):
        self._running = False
        self._wake.set()
