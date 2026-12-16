#!/usr/bin/env python3
"""
Async Data Feeds for Windows 8 Metro Clone:
  1. Open-Meteo Live Weather API (Current + Hourly + 5-Day Forecast + City Search + IP Auto-Location)
  2. Live News RSS Fetcher (World, Tech, Science, Gaming — zero API keys)
  3. Anbernic muOS Applications Scanner (/mnt/mmc/MUOS/application/*)
Pure Python stdlib (urllib + json + xml.etree.ElementTree + threading).
"""

import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

MUOS_APP_DIR = "/mnt/mmc/MUOS/application"

# WMO Weather Interpretation Codes (Open-Meteo standard)
WMO_CODES = {
    0:  ("Clear Sky", "sun"),
    1:  ("Mainly Clear", "sun"),
    2:  ("Partly Cloudy", "partly"),
    3:  ("Overcast", "cloud"),
    45: ("Fog", "cloud"),
    48: ("Rime Fog", "cloud"),
    51: ("Light Drizzle", "rain"),
    53: ("Drizzle", "rain"),
    55: ("Heavy Drizzle", "rain"),
    61: ("Light Rain", "rain"),
    63: ("Rain", "rain"),
    65: ("Heavy Rain", "rain"),
    71: ("Light Snow", "snow"),
    73: ("Snow", "snow"),
    75: ("Heavy Snow", "snow"),
    80: ("Rain Showers", "rain"),
    81: ("Heavy Showers", "rain"),
    82: ("Violent Showers", "storm"),
    95: ("Thunderstorm", "storm"),
    96: ("Storm + Hail", "storm"),
    99: ("Severe Storm", "storm"),
}

PRESET_CITIES = [
    ("Manila", 14.5995, 120.9842, "Philippines"),
    ("Cebu City", 10.3157, 123.8854, "Philippines"),
    ("Tokyo", 35.6762, 139.6503, "Japan"),
    ("Singapore", 1.3521, 103.8198, "Singapore"),
    ("Seoul", 37.5665, 126.9780, "South Korea"),
    ("New York", 40.7128, -74.0060, "USA"),
    ("London", 51.5074, -0.1278, "UK"),
    ("Sydney", -33.8688, 151.2093, "Australia"),
]

NEWS_FEEDS = [
    ("Top Stories", "https://feeds.bbci.co.uk/news/world/rss.xml"),
    ("Tech",        "https://feeds.bbci.co.uk/news/technology/rss.xml"),
    ("Science",     "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml"),
    ("Gaming",      "https://www.ign.com/rss/articles/feed"),
]

FALLBACK_NEWS = [
    {
        "category": "Top Stories",
        "title": "Welcome to MuOS Live Tiles News",
        "summary": "Connect to Wi-Fi and press Refresh to pull live breaking headlines from BBC World, Tech, Science, and Gaming feeds.",
        "source": "Live Tiles News",
        "pub": "Live",
    },
    {
        "category": "Tech",
        "title": "Open-Meteo Weather & Live Tiles Active",
        "summary": "Your Start Screen tiles flip and slide automatically with live weather forecasts, headlines, system stats, and photos.",
        "source": "MuOS Live Tiles",
        "pub": "Today",
    },
    {
        "category": "Gaming",
        "title": "Launch Anbernic Apps Directly from Start",
        "summary": "All apps in /mnt/mmc/MUOS/application appear as colorful resizable Metro tiles. Drag to reorder or press X to resize!",
        "source": "muOS",
        "pub": "Today",
    },
]


def _http_get(url: str, timeout: float = 8.0) -> bytes:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "AnbernicWin8Metro/1.0 (OpenMeteo+RSS)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def wmo_info(code: int) -> tuple[str, str]:
    return WMO_CODES.get(int(code), ("Cloudy", "cloud"))


class WeatherService:
    """Async Open-Meteo weather client (never blocks the 60 FPS UI thread)."""

    def __init__(self, city: str = "", lat: float = 14.5995, lon: float = 120.9842, country: str = "Philippines"):
        self.lock = threading.Lock()
        self.city = city or "Manila"
        self.country = country
        self.lat = lat
        self.lon = lon
        self.auto_located = bool(city)
        self.loading = False
        self.error = ""
        self.last_updated = 0.0
        self.data = {
            "temp": 29,
            "feels": 32,
            "humidity": 72,
            "wind": 12,
            "code": 2,
            "cond": "Partly Cloudy",
            "icon": "partly",
            "is_day": 1,
            "hourly": [],   # list of (hour_str, temp_int, icon)
            "daily": [],    # list of (day_str, tmax, tmin, icon, rain_pct, cond)
            "live": False,
        }

    def snapshot(self) -> dict:
        with self.lock:
            d = dict(self.data)
            d["city"] = self.city
            d["country"] = self.country
            d["loading"] = self.loading
            d["error"] = self.error
            d["last_updated"] = self.last_updated
            return d

    def set_city(self, city: str, lat: float, lon: float, country: str = ""):
        with self.lock:
            self.city = city
            self.lat = lat
            self.lon = lon
            self.country = country
            self.auto_located = True
        self.refresh_async()

    def search_and_set_city_async(self, query: str, on_done=None):
        def _work():
            try:
                q = urllib.parse.quote(query.strip())
                url = f"https://geocoding-api.open-meteo.com/v1/search?name={q}&count=1&language=en&format=json"
                raw = json.loads(_http_get(url, timeout=8.0).decode("utf-8", "ignore"))
                res = raw.get("results") or []
                if res:
                    r0 = res[0]
                    self.set_city(
                        r0.get("name", query),
                        float(r0["latitude"]),
                        float(r0["longitude"]),
                        r0.get("country", ""),
                    )
                    if on_done:
                        on_done(True, f"Weather set to {r0.get('name', query)}")
                else:
                    if on_done:
                        on_done(False, f"City '{query}' not found")
            except Exception as exc:
                if on_done:
                    on_done(False, f"Search failed: {exc}")
        threading.Thread(target=_work, daemon=True).start()

    def refresh_async(self):
        with self.lock:
            if self.loading:
                return
            self.loading = True
            self.error = ""
        threading.Thread(target=self._fetch_worker, daemon=True).start()

    def _fetch_worker(self):
        try:
            # First run: auto-locate approximate city via IP if not manually set
            if not self.auto_located:
                try:
                    geo = json.loads(_http_get("http://ip-api.com/json/?fields=status,city,country,lat,lon", timeout=4.0).decode("utf-8", "ignore"))
                    if geo.get("status") == "success" and geo.get("city"):
                        with self.lock:
                            self.city = geo["city"]
                            self.country = geo.get("country", "")
                            self.lat = float(geo["lat"])
                            self.lon = float(geo["lon"])
                            self.auto_located = True
                except Exception:
                    with self.lock:
                        self.auto_located = True

            with self.lock:
                lat, lon = self.lat, self.lon

            url = (
                f"https://api.open-meteo.com/v1/forecast?"
                f"latitude={lat:.4f}&longitude={lon:.4f}"
                f"&current=temperature_2m,relative_humidity_2m,apparent_temperature,is_day,weather_code,wind_speed_10m"
                f"&hourly=temperature_2m,weather_code"
                f"&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"
                f"&timezone=auto&forecast_days=6"
            )
            raw = json.loads(_http_get(url, timeout=9.0).decode("utf-8", "ignore"))
            cur = raw.get("current", {})
            code = int(cur.get("weather_code", 0))
            cond, icon = wmo_info(code)

            # Next 8 hourly slots from current hour
            hourly_out = []
            hr = raw.get("hourly", {})
            h_times = hr.get("time", [])
            h_temps = hr.get("temperature_2m", [])
            h_codes = hr.get("weather_code", [])
            cur_iso = cur.get("time", "")[:13]
            start_i = 0
            for idx, ts in enumerate(h_times):
                if ts[:13] >= cur_iso:
                    start_i = idx
                    break
            for idx in range(start_i, min(len(h_times), start_i + 16), 2):
                hh = h_times[idx][11:16] if len(h_times[idx]) >= 16 else ""
                _, h_ic = wmo_info(h_codes[idx] if idx < len(h_codes) else 0)
                hourly_out.append((hh, int(round(h_temps[idx])), h_ic))

            # 5-day daily forecast
            daily_out = []
            dy = raw.get("daily", {})
            d_times = dy.get("time", [])
            d_max = dy.get("temperature_2m_max", [])
            d_min = dy.get("temperature_2m_min", [])
            d_codes = dy.get("weather_code", [])
            d_rain = dy.get("precipitation_probability_max", [])
            for idx in range(min(5, len(d_times))):
                try:
                    t_st = time.strptime(d_times[idx], "%Y-%m-%d")
                    dlbl = "Today" if idx == 0 else time.strftime("%a", t_st)
                except Exception:
                    dlbl = d_times[idx][-5:]
                dc, dic = wmo_info(d_codes[idx] if idx < len(d_codes) else 0)
                rp = int(d_rain[idx] or 0) if idx < len(d_rain) else 0
                daily_out.append((dlbl, int(round(d_max[idx])), int(round(d_min[idx])), dic, rp, dc))

            with self.lock:
                self.data = {
                    "temp": int(round(cur.get("temperature_2m", 28))),
                    "feels": int(round(cur.get("apparent_temperature", 30))),
                    "humidity": int(round(cur.get("relative_humidity_2m", 70))),
                    "wind": int(round(cur.get("wind_speed_10m", 10))),
                    "code": code,
                    "cond": cond,
                    "icon": icon,
                    "is_day": int(cur.get("is_day", 1)),
                    "hourly": hourly_out,
                    "daily": daily_out,
                    "live": True,
                }
                self.last_updated = time.time()
                self.loading = False
                self.error = ""
        except Exception as exc:
            with self.lock:
                self.loading = False
                self.error = str(exc)[:60]


class NewsService:
    """Async multi-category RSS News fetcher (BBC World/Tech/Science + IGN Gaming)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.loading = False
        self.error = ""
        self.last_updated = 0.0
        self.articles = list(FALLBACK_NEWS)

    def snapshot(self, category: str = "All") -> list[dict]:
        with self.lock:
            if category == "All":
                return list(self.articles)
            sub = [a for a in self.articles if a["category"] == category]
            return sub if sub else list(self.articles)

    def refresh_async(self):
        with self.lock:
            if self.loading:
                return
            self.loading = True
            self.error = ""
        threading.Thread(target=self._fetch_worker, daemon=True).start()

    def _clean_html(self, s: str) -> str:
        s = re.sub(r"<[^>]+>", " ", s or "")
        s = s.replace("&amp;", "&").replace("&quot;", '"').replace("&#39;", "'").replace("&lt;", "<").replace("&gt;", ">")
        return re.sub(r"\s+", " ", s).strip()

    def _fetch_worker(self):
        collected = []
        for cat, url in NEWS_FEEDS:
            try:
                raw = _http_get(url, timeout=7.0)
                root = ET.fromstring(raw)
                items = root.findall(".//item")[:7]
                for it in items:
                    title = self._clean_html(it.findtext("title", ""))
                    desc = self._clean_html(it.findtext("description", ""))
                    pub = (it.findtext("pubDate", "") or "")[:16]
                    if title:
                        collected.append({
                            "category": cat,
                            "title": title,
                            "summary": desc or title,
                            "source": "IGN" if cat == "Gaming" else f"BBC {cat}",
                            "pub": pub,
                        })
            except Exception:
                pass

        with self.lock:
            if collected:
                # Interleave categories so the Live Tile rotates diverse headlines!
                by_cat = {}
                for a in collected:
                    by_cat.setdefault(a["category"], []).append(a)
                mixed = []
                for idx in range(7):
                    for cat, _ in NEWS_FEEDS:
                        lst = by_cat.get(cat, [])
                        if idx < len(lst):
                            mixed.append(lst[idx])
                self.articles = mixed
                self.last_updated = time.time()
                self.error = ""
            else:
                self.error = "Offline (showing cached)"
            self.loading = False


# ---------------------------------------------------------------------------
# Anbernic muOS Applications Discovery (/mnt/mmc/MUOS/application/*)
# ---------------------------------------------------------------------------
APP_TILE_COLORS = [
    (0, 138, 0),     # Metro Emerald
    (27, 161, 226),  # Metro Cyan
    (162, 0, 37),    # Metro Crimson
    (240, 163, 10),  # Metro Amber
    (106, 0, 255),   # Metro Indigo
    (0, 171, 169),   # Metro Teal
    (216, 0, 115),   # Metro Magenta
    (96, 169, 23),   # Metro Lime
    (0, 80, 239),    # Metro Cobalt
    (250, 104, 0),   # Metro Orange
]


def discover_anbernic_apps(base_dir: str = MUOS_APP_DIR) -> list[dict]:
    """Scan /mnt/mmc/MUOS/application/ for all installed muOS apps (excluding MuOS Live Tiles itself)."""
    apps = []
    if not os.path.isdir(base_dir):
        return apps
    try:
        names = sorted(os.listdir(base_dir), key=lambda s: s.lower())
    except OSError:
        return apps

    for idx, name in enumerate(names):
        if name.lower() in ("windows 8", "win8", "muos live tiles", "__pycache__"):
            continue
        folder = os.path.join(base_dir, name)
        launcher = os.path.join(folder, "mux_launch.sh")
        if not os.path.isdir(folder) or not os.path.isfile(launcher):
            continue
        help_txt = ""
        icon_name = "app"
        try:
            with open(launcher, "r", encoding="utf-8", errors="ignore") as f:
                for ln in f.read(1024).splitlines():
                    if ln.startswith("# HELP:"):
                        help_txt = ln.split(":", 1)[1].strip()
                    elif ln.startswith("# ICON:"):
                        icon_name = ln.split(":", 1)[1].strip()
        except OSError:
            pass
        apps.append({
            "id": f"muos::{name}",
            "name": name,
            "launcher": launcher,
            "folder": folder,
            "help": help_txt or f"Anbernic muOS Application",
            "icon_hint": icon_name,
            "color": APP_TILE_COLORS[idx % len(APP_TILE_COLORS)],
        })
    return apps
