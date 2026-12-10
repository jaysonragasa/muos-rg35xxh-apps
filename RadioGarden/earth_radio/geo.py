#!/usr/bin/env python3
"""Spherical Coordinates, Radio Garden API Station Lookup, Spatial Grid & World Tour."""

import json
import math
import os
import random
import threading
import time
import urllib.request

from earth_radio.constants import *  # noqa: F401,F403
from earth_radio.gl_bindings import get_saved_brightness, set_screen_backlight

def latlon_to_xyz(lat_deg: float, lon_deg: float) -> tuple[float, float, float]:
    lat = math.radians(lat_deg)
    lon = math.radians(lon_deg)
    cl = math.cos(lat)
    return (cl * math.sin(lon), math.sin(lat), cl * math.cos(lon))


def local_time_at_lon(lon_deg: float) -> str:
    # Approximate solar/zone local time from UTC + round(lon / 15)
    offset_hrs = round(lon_deg / 15.0)
    t = time.gmtime(time.time() + offset_hrs * 3600)
    return f"{t.tm_hour:02d}:{t.tm_min:02d}"


def fmt_coords(lat: float, lon: float) -> str:
    ns = "N" if lat >= 0 else "S"
    ew = "E" if lon >= 0 else "W"
    return f"{abs(lat):.1f}°{ns}  {abs(lon):.1f}°{ew}"


# ---------------------------------------------------------------------------
# Radio Garden Live API Client
# ---------------------------------------------------------------------------
def fetch_place_channels(place_id: str) -> list[dict]:
    url = f"{RG_API}/page/{place_id}/channels"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=12) as resp:
        data = json.loads(resp.read().decode("utf-8", "ignore"))
    channels = []
    seen = set()
    for block in data.get("data", {}).get("content", []):
        for item in block.get("items", []):
            page = item.get("page") or item
            purl = page.get("url") or item.get("href") or ""
            if not purl or "/listen/" not in purl:
                continue
            cid = purl.rstrip("/").split("/")[-1]
            if not cid or cid in seen:
                continue
            seen.add(cid)
            title = page.get("title") or item.get("title") or "Radio Station"
            place_obj = page.get("place") or {}
            country_obj = page.get("country") or {}
            channels.append({
                "id": cid,
                "title": title.strip(),
                "place_id": place_obj.get("id") or place_id,
                "city": place_obj.get("title") or "",
                "country": country_obj.get("title") or "",
                "stream_url": f"{RG_API}/listen/{cid}/channel.mp3",
            })
    return channels




class GeoNavMixin:
    """Spatial 8-deg city grid, nearest-place lock, smooth fly-to & World Tour."""

    def _load_places(self):
        if not os.path.exists(PLACES_PATH):
            return
        with open(PLACES_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.places = data.get("places", [])
        for p in self.places:
            x, y, z = latlon_to_xyz(p["lat"], p["lon"])
            p["x"], p["y"], p["z"] = x, y, z
            p["_search"] = f"{p['title']} {p['country']}".lower()
            self.places_by_id[p["id"]] = p
            blat = int(math.floor(p["lat"] / 8.0))
            blon = int(math.floor(p["lon"] / 8.0))
            self.grid[(blat, blon)].append(p)
        self.major_places = [p for p in self.places if p["size"] >= 5] or self.places[:600]

    def _find_nearest_place(self, lat: float, lon: float, max_deg: float, size_bias: bool = True):
        cx, cy, cz = latlon_to_xyz(lat, lon)
        cos_thresh = math.cos(math.radians(max_deg))
        blat = int(math.floor(lat / 8.0))
        blon = int(math.floor(lon / 8.0))
        best = None
        best_score = -2.0
        for dlat in (-1, 0, 1):
            for dlon in (-1, 0, 1):
                nb_lon = blon + dlon
                if nb_lon < -23:
                    nb_lon += 45
                elif nb_lon > 22:
                    nb_lon -= 45
                for p in self.grid.get((blat + dlat, nb_lon), ()):
                    dot = p["x"] * cx + p["y"] * cy + p["z"] * cz
                    if dot >= cos_thresh:
                        # Only bias toward larger cities when zoomed out; up close pick exact closest dot!
                        bonus = min(0.00014, p["size"] * 0.0000015) if size_bias else 0.0
                        score = dot + bonus
                        if score > best_score:
                            best_score = score
                            best = p
        return best

    def _project_point(self, p: dict, cam_pos, cam_r, cam_u, cam_f):
        cdir = (-cam_f[0], -cam_f[1], -cam_f[2])
        horizon = 1.0 / self.cam_dist
        margin = (1.0 - horizon) * 0.04
        if p["x"] * cdir[0] + p["y"] * cdir[1] + p["z"] * cdir[2] <= horizon + margin:
            return None
        vx_w = p["x"] - cam_pos[0]
        vy_w = p["y"] - cam_pos[1]
        vz_w = p["z"] - cam_pos[2]
        vx = vx_w * cam_r[0] + vy_w * cam_r[1] + vz_w * cam_r[2]
        vy = vx_w * cam_u[0] + vy_w * cam_u[1] + vz_w * cam_u[2]
        vz = vx_w * cam_f[0] + vy_w * cam_f[1] + vz_w * cam_f[2]
        if vz <= 1e-5:
            return None
        aspect = SCREEN_W / float(SCREEN_H)
        tan_fov = 0.48
        ndc_x = vx / (vz * aspect * tan_fov)
        ndc_y = vy / (vz * tan_fov)
        if abs(ndc_x) > 0.96 or abs(ndc_y) > 0.88:
            return None
        sx = int((ndc_x * 0.5 + 0.5) * SCREEN_W)
        sy = int((0.5 - ndc_y * 0.5) * SCREEN_H)
        return (sx, sy)


    def fly_to(self, lat: float, lon: float, dist: float = 1.78, place=None, channel=None, dur: float = 1.25):
        # Shortest longitude arc across the 180° dateline
        dlon = ((lon - self.cam_lon + 180.0) % 360.0) - 180.0
        target_lon = self.cam_lon + dlon
        ang_dist = math.hypot(lat - self.cam_lat, dlon)
        peak = min(3.35, max(self.cam_dist, dist) + min(1.05, ang_dist * 0.012))

        self.fly_active = True
        self.fly_t = 0.0
        self.fly_dur = max(0.55, min(1.5, dur))
        self.fly_start = (self.cam_lat, self.cam_lon, self.cam_dist)
        self.fly_end = (lat, target_lon, dist)
        self.fly_peak_dist = peak
        self.fly_on_arrive_place = place
        self.fly_on_arrive_channel = channel
        self.vel_lat = self.vel_lon = self.vel_dist = 0.0

    def tune_place(self, place: dict, preferred_channel: dict = None, silent: bool = False, random_channel: bool = False):
        if not place:
            return
        pid = place["id"]
        self.last_place_id = pid
        self.auto_tuned_place_id = pid
        self._save_state()

        if preferred_channel:
            self.playing_place = place
            self.engine.play(preferred_channel)
            if not silent:
                self.show_toast(f"Tuning {preferred_channel['title']} ({place['title']})", 1.8)

        with self.channels_lock:
            cached = self.channels_cache.get(pid)
            loading = pid in self.channels_loading

        if cached is not None:
            self.playing_place = place
            self.playing_place_channels = cached
            if not preferred_channel and cached:
                self.playing_ch_idx = random.randrange(len(cached)) if random_channel else 0
                self.engine.play(cached[self.playing_ch_idx])
            elif preferred_channel:
                for i, c in enumerate(cached):
                    if c["id"] == preferred_channel["id"]:
                        self.playing_ch_idx = i
                        break
            return

        if loading:
            return

        with self.channels_lock:
            self.channels_loading.add(pid)

        def _worker():
            try:
                chs = fetch_place_channels(pid)
                for c in chs:
                    c["lat"] = place["lat"]
                    c["lon"] = place["lon"]
                    if not c["city"]:
                        c["city"] = place["title"]
                    if not c["country"]:
                        c["country"] = place["country"]
                with self.channels_lock:
                    self.channels_cache[pid] = chs
                if chs and not preferred_channel and self.auto_tuned_place_id == pid:
                    ch_i = random.randrange(len(chs)) if random_channel else 0
                    self._pending_tune_channel = (place, chs, ch_i)
                elif chs and preferred_channel:
                    self.playing_place_channels = chs
            except Exception:
                pass
            finally:
                with self.channels_lock:
                    self.channels_loading.discard(pid)

        threading.Thread(target=_worker, daemon=True).start()

    def next_station_in_city(self, delta: int = 1):
        place = self.locked_place or self.playing_place
        if not place:
            return
        with self.channels_lock:
            chs = self.channels_cache.get(place["id"])
        if not chs:
            self.tune_place(place)
            return
        self.playing_place = place
        self.playing_place_channels = chs
        self.playing_ch_idx = (self.playing_ch_idx + delta) % len(chs)
        ch = chs[self.playing_ch_idx]
        self.engine.play(ch)
        self.show_toast(f"{self.playing_ch_idx + 1}/{len(chs)}  {ch['title']}", 1.6)

    def teleport_random(self, is_tour: bool = False):
        if not self.major_places:
            return
        pool = [p for p in self.major_places if p["id"] not in self.tour_recent_ids]
        if not pool:
            self.tour_recent_ids.clear()
            pool = self.major_places
        p = random.choice(pool)
        self.tour_recent_ids.append(p["id"])
        self.mode = "globe"
        prefix = "World Tour" if is_tour else "Teleporting"
        self.show_toast(f"{prefix}: {p['title']}, {p['country']}", 2.0)
        # Shorter, snappy arc when tour interval is fast (5s)
        sec = TOUR_PRESETS[self.tour_idx][0]
        dur = 0.85 if (is_tour and sec <= 10) else 1.25
        self.fly_to(p["lat"], p["lon"], 1.55, place=p, dur=dur)
        if sec > 0:
            self.tour_next_at = time.time() + dur + sec

    def cycle_world_tour(self, delta: int = 1):
        self.tour_idx = (self.tour_idx + delta) % len(TOUR_PRESETS)
        sec, lbl = TOUR_PRESETS[self.tour_idx]
        self._save_state()
        if sec == 0:
            self.tour_next_at = 0.0
            self.show_toast("World Tour: OFF", 1.6)
        else:
            self.tour_next_at = time.time() + sec
            self.show_toast(f"World Tour: Jump every {lbl}", 1.8)

    def is_fav(self, ch: dict) -> bool:
        if not ch:
            return False
        cid = ch["id"]
        return any(f["id"] == cid for f in self.favorites)

    def toggle_favorite(self, ch: dict):
        if not ch:
            return
        cid = ch["id"]
        for i, f in enumerate(self.favorites):
            if f["id"] == cid:
                self.favorites.pop(i)
                self._save_state()
                self.show_toast("Removed from Favorites", 1.5)
                return
        entry = dict(ch)
        if "lat" not in entry and self.playing_place:
            entry["lat"] = self.playing_place["lat"]
            entry["lon"] = self.playing_place["lon"]
        self.favorites.insert(0, entry)
        self._save_state()
        self.show_toast(f"Saved: {ch['title']}", 1.6)

    def set_screen_off(self, off: bool):
        if off and not self.screen_off:
            self.saved_brightness = get_saved_brightness()
            self.screen_off = True
            set_screen_backlight(False, self.saved_brightness)
        elif not off and self.screen_off:
            self.screen_off = False
            set_screen_backlight(True, self.saved_brightness)

    def cycle_sleep_timer(self):
        self.sleep_preset_idx = (self.sleep_preset_idx + 1) % len(SLEEP_PRESETS)
        mins = SLEEP_PRESETS[self.sleep_preset_idx]
        if mins == 0:
            self.sleep_deadline = 0.0
            self.show_toast("Sleep Timer: OFF")
        else:
            self.sleep_deadline = time.time() + mins * 60
            self.show_toast(f"Sleep Timer: {mins} min")

