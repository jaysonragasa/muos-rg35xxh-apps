#!/usr/bin/env python3
"""Start Screen tile factory, JSON state persistence, 2D bin-packing layout, and pin/resize/unpin."""

import json
import os

from metro_gfx import SCREEN_W, WIN8_THEMES
from shell.constants import (
    GAP,
    GRID_LEFT,
    GRID_ROWS,
    GRID_TOP,
    GROUP_GAP,
    SIZE_DIMS,
    STATE_PATH,
    UNIT,
    tile_px_size,
)


class TileManagerMixin:
    """Single-responsibility manager for Windows 8 Start Screen tiles, groups, and saved state."""

    def _make_tile(self, app_id: str, name: str, size: str, color: tuple, icon: str,
                   live: bool = True, live_style: str = "slide_up", subtitle: str = "",
                   idx_seed: int = 0, group: str = "") -> dict:
        w, h = tile_px_size(size)
        if not group:
            group = "Anbernic Apps" if app_id.startswith("muos::") else "Essentials"
        return {
            "app_id": app_id,
            "name": name,
            "size": size,
            "color": list(color),
            "icon": icon,
            "live": live,
            "live_style": live_style,  # "slide_up" | "flip_v"
            "subtitle": subtitle,
            "group": group,
            # Animated geometry & live-tile state (runtime)
            "tx": 0.0, "ty": 0.0, "tw": float(w), "th": float(h),
            "ax": 0.0, "ay": 0.0, "aw": float(w), "ah": float(h),
            "col": 0,
            "press": 0.0,
            "face": 0,
            "next_face": 1,
            "l_anim": 0.0,      # >0 during 0.68s live transition
            "l_wait": 2.2 + (idx_seed * 1.15) % 4.5,
            "l_period": 4.2 + (idx_seed * 0.73) % 2.8,
        }

    def reset_default_tiles(self, save: bool = True):
        self.refresh_anbernic_apps()
        tiles = [
            self._make_tile("weather",  "Weather",  "wide",   (27, 161, 226), "weather", True,  "slide_up", "Open-Meteo", 0, "Essentials"),
            self._make_tile("news",     "News",     "wide",   (162, 0, 37),   "news",    True,  "slide_up", "Live RSS",   1, "Essentials"),
            self._make_tile("photos",   "Photos",   "wide",   (0, 171, 169),  "photos",  True,  "slide_up", "Gallery",    2, "Essentials"),
            self._make_tile("games",    "MuBox Games", "medium", (16, 124, 16),  "games",   True,  "flip_v",   "ROM Library",3, "Essentials"),
            self._make_tile("clock",    "Clock",    "medium", (106, 0, 255),  "clock",   True,  "flip_v",   "World Time", 4, "Essentials"),
            self._make_tile("monitor",  "System",   "medium", (0, 80, 239),   "monitor", True,  "flip_v",   "RG35XX H",   5, "Essentials"),
            self._make_tile("taskmgr",  "Task Mgr", "medium", (43, 87, 151),  "taskmgr", True,  "flip_v",   "Processes",  6, "Essentials"),
            self._make_tile("calc",     "Calculator","small", (0, 138, 0),    "calc",    False, "flip_v",   "Metro Calc", 7, "Essentials"),
            self._make_tile("settings", "Settings", "small",  (128, 42, 148), "settings",False, "flip_v",   "Themes",     8, "Essentials"),
            self._make_tile("muos_action::config", "muOS Cfg", "small", (0, 114, 198), "muos", False, "flip_v", "muOS Settings", 9, "Essentials"),
            self._make_tile("allapps",  "All Apps", "small",  (240, 163, 10), "allapps", False, "flip_v",   "Directory",  10, "Essentials"),
        ]
        # Auto-pin discovered Anbernic muOS Applications in their own "Anbernic Apps" group!
        for i, a in enumerate(self.anbernic_apps[:10]):
            sz = "wide" if i in (0, 3) else "medium"
            tiles.append(self._make_tile(
                a["id"], a["name"], sz, a["color"], a["icon_hint"],
                live=True, live_style="flip_v", subtitle=a["help"], idx_seed=8 + i,
                group="Anbernic Apps",
            ))
        self.tiles = tiles
        self.sel_idx = 0
        self.layout_tiles(snap=False)
        if save:
            self.save_state()

    def load_state(self):
        if not os.path.exists(STATE_PATH):
            return
        try:
            with open(STATE_PATH, "r", encoding="utf-8") as f:
                s = json.load(f)
            self.theme_idx = int(s.get("theme_idx", 0)) % len(WIN8_THEMES)
            bgp = s.get("bg_image_path", "")
            self.bg_image_path = bgp if isinstance(bgp, str) and os.path.isfile(bgp) else ""
            ssc = s.get("screensaver")
            if isinstance(ssc, dict):
                self.ss_cfg.update(ssc)
            wc = s.get("weather_city")
            if isinstance(wc, dict) and wc.get("city"):
                self.weather.city = wc["city"]
                self.weather.lat = float(wc.get("lat", 14.5995))
                self.weather.lon = float(wc.get("lon", 120.9842))
                self.weather.country = wc.get("country", "")
                self.weather.auto_located = True
            saved_tiles = s.get("tiles")
            if isinstance(saved_tiles, list) and saved_tiles:
                loaded = []
                for idx, td in enumerate(saved_tiles):
                    loaded.append(self._make_tile(
                        td["app_id"], td["name"], td.get("size", "medium"),
                        tuple(td.get("color", [0, 120, 212])), td.get("icon", "app"),
                        bool(td.get("live", True)), td.get("live_style", "flip_v"),
                        td.get("subtitle", ""), idx, td.get("group", ""),
                    ))
                self.tiles = loaded
                # Auto-upgrade old muos_action::explore / Games / Xbox Games tile to MuBox Games!
                for t in self.tiles:
                    if t["app_id"] == "muos_action::explore":
                        t["app_id"] = "games"
                        t["live"] = True
                        t["subtitle"] = "ROM Library"
                    if t["app_id"] == "games" and t.get("name") in ("Games", "Xbox Games", "XBOX Games"):
                        t["name"] = "MuBox Games"
                if not s.get("has_muos_tiles"):
                    ids = {t["app_id"] for t in self.tiles}
                    if "games" not in ids:
                        self.tiles.insert(3, self._make_tile(
                            "games", "MuBox Games", "medium", (16, 124, 16), "games",
                            True, "flip_v", "ROM Library", 3, "Essentials",
                        ))
                    if "muos_action::config" not in ids:
                        self.tiles.insert(4, self._make_tile(
                            "muos_action::config", "muOS Cfg", "small", (0, 114, 198), "muos",
                            False, "flip_v", "muOS Settings", 4, "Essentials",
                        ))
                if not s.get("has_taskmgr_tile"):
                    ids = {t["app_id"] for t in self.tiles}
                    if "taskmgr" not in ids:
                        self.tiles.insert(min(6, len(self.tiles)), self._make_tile(
                            "taskmgr", "Task Mgr", "medium", (43, 87, 151), "taskmgr",
                            True, "flip_v", "Processes", 6, "Essentials",
                        ))
        except Exception:
            pass

    def save_state(self):
        try:
            tmp = STATE_PATH + ".tmp"
            data = {
                "theme_idx": self.theme_idx,
                "bg_image_path": self.bg_image_path,
                "screensaver": self.ss_cfg,
                "has_muos_tiles": True,
                "has_taskmgr_tile": True,
                "weather_city": {
                    "city": self.weather.city, "lat": self.weather.lat,
                    "lon": self.weather.lon, "country": self.weather.country,
                },
                "tiles": [
                    {
                        "app_id": t["app_id"], "name": t["name"], "size": t["size"],
                        "color": t["color"], "icon": t["icon"],
                        "live": t["live"], "live_style": t["live_style"], "subtitle": t["subtitle"],
                        "group": t.get("group", "Essentials"),
                    }
                    for t in self.tiles
                ],
            }
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            os.replace(tmp, STATE_PATH)
        except Exception:
            pass

    def layout_tiles(self, snap: bool = False):
        """Pack variable-size tiles into distinct named Windows 8 Tile Groups separated by a gutter."""
        group_order = []
        grouped = {}
        for t in self.tiles:
            gn = t.get("group") or ("Anbernic Apps" if t["app_id"].startswith("muos::") else "Essentials")
            t["group"] = gn
            if gn not in grouped:
                group_order.append(gn)
                grouped[gn] = []
            grouped[gn].append(t)

        self.group_headers = []
        cur_x = GRID_LEFT
        col_offset = 0
        max_x = SCREEN_W

        for gn in group_order:
            occ = set()
            g_start_x = cur_x
            g_max_right = cur_x
            g_max_col = 0
            for t in grouped[gn]:
                gw, gh = SIZE_DIMS.get(t["size"], (2, 2))
                placed = False
                c = 0
                while not placed:
                    for r in range(GRID_ROWS - gh + 1):
                        if all((c + dc, r + dr) not in occ for dc in range(gw) for dr in range(gh)):
                            for dc in range(gw):
                                for dr in range(gh):
                                    occ.add((c + dc, r + dr))
                            tx = g_start_x + c * (UNIT + GAP)
                            ty = GRID_TOP + r * (UNIT + GAP)
                            tw, th = tile_px_size(t["size"])
                            t["tx"], t["ty"], t["tw"], t["th"] = float(tx), float(ty), float(tw), float(th)
                            t["col"] = col_offset + c
                            if snap:
                                t["ax"], t["ay"], t["aw"], t["ah"] = t["tx"], t["ty"], t["tw"], t["th"]
                            g_max_right = max(g_max_right, tx + tw)
                            g_max_col = max(g_max_col, c + gw)
                            placed = True
                            break
                    c += 1
            self.group_headers.append((gn, g_start_x, g_max_right - g_start_x, col_offset, len(grouped[gn])))
            cur_x = g_max_right + GROUP_GAP
            col_offset += g_max_col + 1
            max_x = max(max_x, g_max_right + 48)

        self.max_scroll_x = max(0.0, float(max_x - SCREEN_W))
        self.target_scroll_x = max(0.0, min(self.max_scroll_x, self.target_scroll_x))

    def trigger_entrance(self):
        self.entrance_t = 0.0001

    def pin_entry_to_start(self, entry: dict):
        if any(t["app_id"] == entry["id"] for t in self.tiles):
            self.show_toast(f"{entry['name']} is already pinned")
            return
        help_s = entry.get("app_info", {}).get("help", "") if not entry.get("builtin") else ""
        grp = "Essentials" if entry.get("builtin") else "Anbernic Apps"
        nt = self._make_tile(
            entry["id"], entry["name"], "medium", entry["color"], entry["icon"],
            live=True, live_style="flip_v", subtitle=help_s, idx_seed=len(self.tiles),
            group=grp,
        )
        self.tiles.append(nt)
        self.layout_tiles(snap=False)
        self.save_state()
        self.show_toast(f"Pinned {entry['name']} to {grp}")

    def resize_tile(self, idx: int, new_size: str):
        if 0 <= idx < len(self.tiles) and new_size in SIZE_DIMS:
            self.tiles[idx]["size"] = new_size
            self.layout_tiles(snap=False)  # Smooth morph-animation!
            self.save_state()
            self.show_toast(f"Resized {self.tiles[idx]['name']} -> {new_size.title()}")

    def unpin_tile(self, idx: int):
        if 0 <= idx < len(self.tiles) and len(self.tiles) > 1:
            nm = self.tiles[idx]["name"]
            del self.tiles[idx]
            self.sel_idx = max(0, min(self.sel_idx, len(self.tiles) - 1))
            self.appbar_open = False
            self.layout_tiles(snap=False)
            self.save_state()
            self.show_toast(f"Unpinned {nm}")

    def _tile_face_count(self, t: dict) -> int:
        aid = t["app_id"]
        if aid == "weather":
            return 3
        if aid == "news":
            return min(5, max(2, len(self.news.snapshot("All"))))
        if aid == "photos":
            return min(6, max(1, len(self.photo_paths)))
        if aid == "monitor":
            return 3
        if aid in ("clock", "taskmgr", "games") or aid.startswith("muos::"):
            return 2
        return 1

    def _tile_at(self, mx: float, my: float) -> int:
        for i in range(len(self.tiles) - 1, -1, -1):
            t = self.tiles[i]
            x = t["ax"] - self.scroll_x
            y = t["ay"]
            if x <= mx < x + t["aw"] and y <= my < y + t["ah"]:
                return i
        return -1

    def _ensure_sel_visible(self):
        if not (0 <= self.sel_idx < len(self.tiles)):
            return
        t = self.tiles[self.sel_idx]
        if t["tx"] - self.target_scroll_x < 24:
            self.target_scroll_x = max(0.0, t["tx"] - 34)
        elif t["tx"] + t["tw"] - self.target_scroll_x > SCREEN_W - 24:
            self.target_scroll_x = min(self.max_scroll_x, t["tx"] + t["tw"] - SCREEN_W + 40)
