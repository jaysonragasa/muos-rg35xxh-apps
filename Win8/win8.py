#!/usr/bin/env python3
"""
Windows 8 Metro / Modern UI Clone for Anbernic RG35XX H (640x480 @ 60 FPS).
Features:
  - Silky-smooth 60 FPS Metro animations: staggered Start cascade, 3D cosine flip &
    vertical peek-slide Live Tiles, tile press spring, Zoom-Flip App Launch transitions,
    kinetic horizontal panning, sliding Bottom App Bar, and sliding Right Charms Bar
  - Live Open-Meteo Weather (Live Tile + Full Metro Weather App)
  - Live RSS News (Live Tile + Full Metro News App — no Mail!)
  - Drag-and-Drop tile rearrangement with real-time elastic reflow
  - Live Tile Resizing (Small 1x1, Medium 2x2, Wide 4x2, Large 4x4) with animated morph
  - Built-in Metro apps + all Anbernic muOS apps (/mnt/mmc/MUOS/application/*) launchable directly!
"""

import ctypes
import json
import math
import os
import shutil
import signal
import subprocess
import sys
import time

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from feeds import WeatherService, NewsService, discover_anbernic_apps
from nt_kernel import NTKernel
from screensavers import ScreenSaverHost
from metro_gfx import (
    MetroGFX, SDL_Event, sdl, SCREEN_W, SCREEN_H, WIN8_THEMES,
    ease_out_cubic, ease_out_quint, ease_in_out_cubic, clamp01, lerp, shade,
)
from apps import create_builtin_apps

STATE_PATH = os.path.join(APP_DIR, "win8_state.json")
BOOT_FLAG_PATH = os.path.join(APP_DIR, "boot_manager.enabled")
WIN8_NEXT_ACT_PATH = "/tmp/win8_next_act"
WIN8_RETURN_FLAG = "/tmp/win8_return_on_launcher"
WIN8_FROM_BOOT_FLAG = "/tmp/win8_from_boot"
BATTERY_PATH = "/sys/class/power_supply/axp2202-battery/capacity"

# RG35XX H muOS-Keys button indices
BTN_VOL_DOWN = 1
BTN_VOL_UP   = 2
BTN_A        = 3
BTN_B        = 4
BTN_Y        = 5
BTN_X        = 6
BTN_L1       = 7
BTN_R1       = 8
BTN_SELECT   = 9
BTN_START    = 10
BTN_F        = 11
BTN_L3       = 12
BTN_L2       = 13
BTN_R2       = 14
BTN_R3       = 15

UNIT = 46
GAP  = 6
GROUP_GAP = 42
GRID_ROWS = 6
GRID_TOP  = 98
GRID_LEFT = 34

SIZE_DIMS = {
    "small":  (1, 1),
    "medium": (2, 2),
    "wide":   (4, 2),
    "large":  (4, 4),
}


def tile_px_size(sz: str) -> tuple[int, int]:
    gw, gh = SIZE_DIMS.get(sz, (2, 2))
    return gw * UNIT + (gw - 1) * GAP, gh * UNIT + (gh - 1) * GAP


class Win8Shell:
    """Windows 8 Start Screen + Live Tile Animation Engine + Metro App Host."""

    def __init__(self):
        self.running = True
        self.gfx = MetroGFX()
        self.joy = sdl.SDL_JoystickOpen(0) if sdl.SDL_NumJoysticks() > 0 else None
        self.joy_axes = sdl.SDL_JoystickNumAxes(self.joy) if self.joy else 0

        self.theme_idx = 0
        self.bg_image_path = ""
        self.ss_cfg = {
            "kind": "maze3d",
            "timeout": 120,
            "speed": 1.0,
            "maze_style": "brick_swirl",
            "text3d": "Windows 8",
            "text3d_style": "Spin",
            "text3d_color": "rainbow",
        }
        self.kernel = NTKernel()
        self.screensaver = ScreenSaverHost(self)
        self.last_user_activity = time.time()
        self._last_render_ms = 0.0
        self.tiles = []
        self.group_headers = []  # [(name, start_x, width)]
        self.anbernic_apps = discover_anbernic_apps()
        self.photo_paths = []
        self.scan_photos()

        # Smooth Animation & Camera State (initialized before layout_tiles)
        self.anim_t = 0.0
        self.entrance_t = 0.0
        self.scroll_x = 0.0
        self.target_scroll_x = 0.0
        self.max_scroll_x = 0.0
        self.sel_idx = 0

        # Live Async Services (Open-Meteo Weather + Live News RSS)
        self.weather = WeatherService()
        self.news = NewsService()
        self.load_state()
        if not self.tiles:
            self.reset_default_tiles(save=False)

        self.weather.refresh_async()
        self.news.refresh_async()

        # Built-in Metro App Instances (Open/Closed via MetroAppRegistry)
        self.apps = create_builtin_apps(self)
        self.active_app_id = None  # None = Start Screen

        # App Launch / Close Zoom-Flip Transition
        self.trans = None  # {"mode":"launch"|"close", "t":0, "dur":0.36, "rect":..., "color":..., "icon":..., "name":..., "app_id":...}

        # Bottom App Bar (Resize / Live / Unpin) & Right Charms Bar Animations
        self.appbar_open = False
        self.appbar_anim = 0.0
        self.appbar_tile_idx = -1
        self.appbar_hits = []

        self.charms_open = False
        self.charms_anim = 0.0
        self.charms_hits = []

        # Drag-and-Drop Tile State
        self.drag_arm = None   # {"idx", "sx", "sy"}
        self.drag_idx = -1
        self.drag_off = (0.0, 0.0)
        self.drag_pos = (0.0, 0.0)

        # Mouse & Left Stick Pointer (with B + Stick Slow Precision Mode!)
        self.mx = float(SCREEN_W // 2)
        self.my = float(SCREEN_H // 2)
        self.mouse_active = False
        self.mouse_slow = False
        self.btn_held = {}
        self.b_used_as_mod = False
        self.dpad_dir = (0, 0)
        self.dpad_next_rep = 0.0
        self.last_frame_t = time.time()

        # System Telemetry (for Live System Monitor Tile & Charms)
        self.sys_stats = {
            "batt": 100, "ram_used": 120, "ram_tot": 973,
            "sd_free": 40.0, "sd_tot": 50.0, "temp": 42,
            "cpu": 0.0, "cores": [0.0, 0.0, 0.0, 0.0],
            "cpu_hist": [0.0] * 40, "cpu_mhz": 0, "load1": 0.0,
        }
        self._prev_cpu_ticks = {}
        self.last_sys_poll = 0.0
        self._poll_sys_stats()

        self.toast_msg = ""
        self.toast_until = 0.0
        self.exit_confirm_until = 0.0
        self.header_hits = []
        self.dirty = True
        self.last_render_t = 0.0
        self._last_feed_sig = None

        # Layout tiles and trigger staggered Windows 8 Start entrance cascade!
        self.layout_tiles(snap=True)
        self.trigger_entrance()

    # -----------------------------------------------------------------------
    # Persistence & Default Tiles (Built-In + Anbernic muOS Apps!)
    # -----------------------------------------------------------------------
    def refresh_anbernic_apps(self):
        self.anbernic_apps = discover_anbernic_apps()

    def scan_photos(self):
        found = []
        roots = [
            "/mnt/mmc/Wallpaper",
            "/mnt/mmc/MUOS/screenshot",
            "/mnt/mmc/MUOS/application/Earth Radio",
            "/opt/muos/share/theme/active/glyph/muxapp",
        ]
        for rd in roots:
            if not os.path.isdir(rd):
                continue
            try:
                for fn in sorted(os.listdir(rd)):
                    if os.path.splitext(fn)[1].lower() in (".png", ".jpg", ".jpeg", ".webp"):
                        found.append(os.path.join(rd, fn))
                        if len(found) >= 24:
                            break
            except OSError:
                pass
        self.photo_paths = found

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
            self._make_tile("games",    "Games",    "medium", (16, 124, 16),  "games",   True,  "flip_v",   "ROM Library",3, "Essentials"),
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
                # Auto-upgrade old muos_action::explore tile to native built-in Games app!
                for t in self.tiles:
                    if t["app_id"] == "muos_action::explore":
                        t["app_id"] = "games"
                        t["live"] = True
                        t["subtitle"] = "ROM Library"
                # Auto-add Games & muOS Config shortcuts once if upgrading from earlier state
                if not s.get("has_muos_tiles"):
                    ids = {t["app_id"] for t in self.tiles}
                    if "games" not in ids:
                        self.tiles.insert(3, self._make_tile(
                            "games", "Games", "medium", (16, 124, 16), "games",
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

    def show_toast(self, msg: str, dur: float = 2.0):
        self.toast_msg = msg
        self.toast_until = time.time() + dur

    def _poll_sys_stats(self):
        # Real-time CPU usage (overall + per-core) from /proc/stat
        try:
            new_ticks = {}
            core_pcts = []
            with open("/proc/stat", "r") as f:
                for ln in f:
                    if not ln.startswith("cpu"):
                        break
                    p = ln.split()
                    if len(p) < 5:
                        continue
                    key = p[0]
                    vals = [int(v) for v in p[1:9]]
                    idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
                    total = sum(vals)
                    new_ticks[key] = (idle, total)
                    prev = self._prev_cpu_ticks.get(key)
                    if prev is not None:
                        d_tot = max(1, total - prev[1])
                        d_idle = max(0, idle - prev[0])
                        pct = max(0.0, min(100.0, 100.0 * (1.0 - d_idle / d_tot)))
                    else:
                        pct = 0.0
                    if key == "cpu":
                        self.sys_stats["cpu"] = pct
                        hist = self.sys_stats["cpu_hist"]
                        hist.append(pct)
                        if len(hist) > 40:
                            del hist[:-40]
                    elif key[3:].isdigit():
                        core_pcts.append(pct)
            self._prev_cpu_ticks = new_ticks
            if core_pcts:
                self.sys_stats["cores"] = core_pcts
        except Exception:
            pass
        try:
            with open("/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq", "r") as f:
                self.sys_stats["cpu_mhz"] = int(f.read().strip()) // 1000
        except Exception:
            pass
        try:
            with open("/proc/loadavg", "r") as f:
                self.sys_stats["load1"] = float(f.read().split()[0])
        except Exception:
            pass
        try:
            with open(BATTERY_PATH, "r") as f:
                self.sys_stats["batt"] = max(0, min(100, int(f.read().strip())))
        except Exception:
            pass
        try:
            mi = {}
            with open("/proc/meminfo", "r") as f:
                for ln in f:
                    p = ln.split()
                    if len(p) >= 2:
                        mi[p[0].rstrip(":")] = int(p[1])
            tot = mi.get("MemTotal", 996000) // 1024
            avail = mi.get("MemAvailable", mi.get("MemFree", 500000)) // 1024
            self.sys_stats["ram_tot"] = max(1, tot)
            self.sys_stats["ram_used"] = max(1, tot - avail)
        except Exception:
            pass
        try:
            u = shutil.disk_usage("/mnt/mmc" if os.path.isdir("/mnt/mmc") else "/")
            self.sys_stats["sd_free"] = u.free / (1024 ** 3)
            self.sys_stats["sd_tot"] = u.total / (1024 ** 3)
        except Exception:
            pass
        try:
            with open("/sys/class/thermal/thermal_zone0/temp", "r") as f:
                t_raw = int(f.read().strip())
                self.sys_stats["temp"] = t_raw // 1000 if t_raw > 200 else t_raw
        except Exception:
            pass

    # -----------------------------------------------------------------------
    # 2D Grouped Metro Bin-Packing Grid Layout + Elastic Animation
    # -----------------------------------------------------------------------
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
            self.group_headers.append((gn, g_start_x, g_max_right - g_start_x, col_offset))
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

    # -----------------------------------------------------------------------
    # App Launching (Zoom-Flip Splash + Seamless External muOS App Handoff!)
    # -----------------------------------------------------------------------
    def launch_tile(self, idx: int):
        if not (0 <= idx < len(self.tiles)):
            return
        t = self.tiles[idx]
        t["press"] = 1.0
        self.appbar_open = False
        self.charms_open = False
        rect = (t["ax"] - self.scroll_x, t["ay"], t["aw"], t["ah"])
        self.trans = {
            "mode": "launch", "t": 0.0, "dur": 0.36,
            "rect": rect, "color": tuple(t["color"]),
            "icon": t["icon"], "name": t["name"], "app_id": t["app_id"],
        }

    def launch_entry_id(self, app_id: str):
        # Launch from All Apps or Charms
        col, icon, name = (27, 161, 226), "app", app_id.title()
        for t in self.tiles:
            if t["app_id"] == app_id:
                col, icon, name = tuple(t["color"]), t["icon"], t["name"]
                break
        if app_id.startswith("muos::"):
            for a in self.anbernic_apps:
                if a["id"] == app_id:
                    col, icon, name = a["color"], a["icon_hint"], a["name"]
                    break
        self.trans = {
            "mode": "launch", "t": 0.0, "dur": 0.32,
            "rect": (SCREEN_W // 2 - 60, SCREEN_H // 2 - 60, 120, 120),
            "color": col, "icon": icon, "name": name, "app_id": app_id,
        }

    def is_boot_manager_enabled(self) -> bool:
        return os.path.exists(BOOT_FLAG_PATH)

    def toggle_boot_manager(self):
        try:
            if os.path.exists(BOOT_FLAG_PATH):
                os.remove(BOOT_FLAG_PATH)
                self.show_toast("Dual-Boot Manager: OFF (Stock muOS on boot)")
            else:
                with open(BOOT_FLAG_PATH, "w", encoding="utf-8") as f:
                    f.write("1\n")
                self.show_toast("Dual-Boot Manager: ON (Choose OS on boot)")
        except Exception:
            self.show_toast("Could not update boot setting")

    def request_muos_action(self, action: str):
        """Hand off cleanly to a native muOS frontend module.
        Games (explore) and muOS Settings (config) automatically return right back to Windows 8 on B!
        """
        act = action.strip()
        try:
            if act in ("explore", "config"):
                with open(WIN8_RETURN_FLAG, "w", encoding="utf-8") as f:
                    f.write("1\n")
            elif os.path.exists(WIN8_RETURN_FLAG):
                os.remove(WIN8_RETURN_FLAG)
            with open(WIN8_NEXT_ACT_PATH, "w", encoding="utf-8") as f:
                f.write(act + "\n")
        except Exception:
            pass
        self.running = False

    def _complete_launch(self, app_id: str):
        if app_id.startswith("muos_action::"):
            self.request_muos_action(app_id.split("::", 1)[1])
            return
        if app_id in self.apps:
            self.active_app_id = app_id
            title = next((t["name"] for t in self.tiles if t["app_id"] == app_id), app_id.title())
            self.kernel.launch_or_focus(app_id, title)
            self.apps[app_id].on_open()
        elif app_id.startswith("muos::"):
            target = next((a for a in self.anbernic_apps if a["id"] == app_id), None)
            if target and os.path.isfile(target["launcher"]):
                self._launch_external_muos_app(target)
            else:
                self.show_toast("Anbernic app launcher not found")

    def _launch_external_muos_app(self, app_info: dict):
        """Hand off exclusive SDL framebuffer to external Anbernic muOS app and return smoothly!"""
        self.save_state()
        if self.joy:
            sdl.SDL_JoystickClose(self.joy)
            self.joy = None
        self.gfx.shutdown_sdl()

        env = os.environ.copy()
        env["XDG_RUNTIME_DIR"] = "/var/run"
        env["PIPEWIRE_RUNTIME_DIR"] = "/var/run"
        try:
            subprocess.run(["sh", app_info["launcher"]], cwd=app_info["folder"], env=env)
        except Exception:
            pass

        # Seamlessly re-acquire SDL2 and cascade right back into Windows 8 Start!
        self.gfx.init_sdl()
        self.joy = sdl.SDL_JoystickOpen(0) if sdl.SDL_NumJoysticks() > 0 else None
        self.joy_axes = sdl.SDL_JoystickNumAxes(self.joy) if self.joy else 0
        self.active_app_id = None
        self.trigger_entrance()
        self.show_toast(f"Returned from {app_info['name']}")

    def launch_rom(self, game: dict):
        """Hand off SDL2 cleanly to muOS launch.sh (RetroArch / PortMaster) and return straight to Win8 Games!"""
        self.save_state()
        if self.joy:
            sdl.SDL_JoystickClose(self.joy)
            self.joy = None
        self.gfx.shutdown_sdl()

        rom_lines = [
            game["name"],
            game["core"],
            game["assign"],
            game["catalogue"],
            str(game.get("cache", "0")),
            game["launch"],
            game["mount"],
            game["subdir"],
            game["filename"],
        ]
        try:
            with open("/tmp/rom_go", "w", encoding="utf-8") as f:
                f.write("\n".join(rom_lines) + "\n")
            with open("/tmp/gov_go", "w", encoding="utf-8") as f:
                f.write((game.get("gov") or "ondemand") + "\n")
            with open("/tmp/con_go", "w", encoding="utf-8") as f:
                f.write((game.get("con") or "system") + "\n")
            env = os.environ.copy()
            env["XDG_RUNTIME_DIR"] = "/var/run"
            env["PIPEWIRE_RUNTIME_DIR"] = "/var/run"
            subprocess.run(["sh", "/opt/muos/script/mux/launch.sh"], env=env)
        except Exception:
            pass

        # Seamlessly re-acquire SDL2 right back inside the Windows 8 Games App!
        self.gfx.init_sdl()
        self.joy = sdl.SDL_JoystickOpen(0) if sdl.SDL_NumJoysticks() > 0 else None
        self.joy_axes = sdl.SDL_JoystickNumAxes(self.joy) if self.joy else 0
        self.active_app_id = "games"
        self.dirty = True
        self.show_toast(f"Returned from {game['name']}")

    def close_app(self):
        if self.active_app_id is None:
            return
        aid = self.active_app_id
        self.kernel.suspend_app(aid)
        self.active_app_id = None
        col = (27, 161, 226)
        icon = "app"
        for t in self.tiles:
            if t["app_id"] == aid:
                col, icon = tuple(t["color"]), t["icon"]
                break
        self.trans = {
            "mode": "close", "t": 0.0, "dur": 0.24,
            "rect": (0, 0, SCREEN_W, SCREEN_H), "color": col, "icon": icon, "name": "", "app_id": aid,
        }
        self.trigger_entrance()

    # -----------------------------------------------------------------------
    # 60 FPS Animation Update Loop
    # -----------------------------------------------------------------------
    def update(self, dt: float):
        self.anim_t += dt
        if self.entrance_t > 0.0:
            self.entrance_t += dt
            if self.entrance_t > 1.8:
                self.entrance_t = 0.0

        # Poll system stats faster (0.75s) when System Monitor / Task Manager is open, every 2.5s on Start
        now = time.time()
        poll_int = 0.75 if self.active_app_id in ("monitor", "taskmgr") else 2.5
        if now - self.last_sys_poll > poll_int:
            self._poll_sys_stats()
            self.last_sys_poll = now
            self.dirty = True

        # Cooperative NTKernel tick + Screensaver idle timer & update!
        self.kernel.tick(dt, self.active_app_id, self._last_render_ms)
        if self.screensaver.active:
            self.screensaver.update(dt)
            self.dirty = True
            return
        else:
            ss_to = int(self.ss_cfg.get("timeout", 120))
            if ss_to > 0 and self.ss_cfg.get("kind", "maze3d") != "off" and self.trans is None:
                if (now - self.last_user_activity) >= ss_to:
                    self.screensaver.start()
                    self.dirty = True
                    return

        # Mark dirty if async Weather/News finished updating
        fsig = (getattr(self.weather, "last_updated", 0.0), getattr(self.news, "last_updated", 0.0))
        if fsig != self._last_feed_sig:
            self._last_feed_sig = fsig
            self.dirty = True

        # Smooth kinetic horizontal scroll
        scroll_k = 1.0 - math.exp(-13.0 * dt)
        self.scroll_x += (self.target_scroll_x - self.scroll_x) * scroll_k

        # Smooth App Bar & Charms Bar slide animations
        bar_k = 1.0 - math.exp(-16.0 * dt)
        self.appbar_anim += ((1.0 if self.appbar_open else 0.0) - self.appbar_anim) * bar_k
        self.charms_anim += ((1.0 if self.charms_open else 0.0) - self.charms_anim) * bar_k

        # App Launch / Close Zoom-Flip transition
        if self.trans:
            self.trans["t"] += dt
            if self.trans["t"] >= self.trans["dur"]:
                tr = self.trans
                self.trans = None
                if tr["mode"] == "launch":
                    self._complete_launch(tr["app_id"])

        # Per-Tile Elastic Geometry Morph + Press Spring + Independent Live Tile Flip/Slide!
        pos_k = 1.0 - math.exp(-15.0 * dt)
        for idx, t in enumerate(self.tiles):
            if idx != self.drag_idx:
                t["ax"] += (t["tx"] - t["ax"]) * pos_k
                t["ay"] += (t["ty"] - t["ay"]) * pos_k
            t["aw"] += (t["tw"] - t["aw"]) * pos_k
            t["ah"] += (t["th"] - t["ah"]) * pos_k
            if t["press"] > 0.0:
                t["press"] = max(0.0, t["press"] - dt * 5.0)

            # Live Tile independent animation state machine
            if t["live"] and t["size"] != "small" and self.active_app_id is None:
                if t["l_anim"] > 0.0:
                    t["l_anim"] += dt / 0.68  # 680ms smooth Metro flip/slide!
                    if t["l_anim"] >= 1.0:
                        t["l_anim"] = 0.0
                        t["face"] = t["next_face"]
                        t["l_wait"] = t["l_period"]
                else:
                    t["l_wait"] -= dt
                    if t["l_wait"] <= 0.0:
                        n_faces = self._tile_face_count(t)
                        if n_faces > 1:
                            t["next_face"] = (t["face"] + 1) % n_faces
                            t["l_anim"] = 0.001
                        else:
                            t["l_wait"] = t["l_period"]

        # Edge auto-pan while dragging a tile!
        if self.drag_idx != -1:
            if self.mx > SCREEN_W - 56:
                self.target_scroll_x = min(self.max_scroll_x, self.target_scroll_x + 320.0 * dt)
            elif self.mx < 56:
                self.target_scroll_x = max(0.0, self.target_scroll_x - 320.0 * dt)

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

    # -----------------------------------------------------------------------
    # Input Handling (Mouse + Left Stick + B+Stick Slow + Drag/Resize + D-Pad)
    # -----------------------------------------------------------------------
    def _tile_at(self, mx: float, my: float) -> int:
        for i in range(len(self.tiles) - 1, -1, -1):
            t = self.tiles[i]
            x = t["ax"] - self.scroll_x
            y = t["ay"]
            if x <= mx < x + t["aw"] and y <= my < y + t["ah"]:
                return i
        return -1

    def _on_mouse_move(self, x: float, y: float):
        self.mx = max(0.0, min(SCREEN_W - 1.0, float(x)))
        self.my = max(0.0, min(SCREEN_H - 1.0, float(y)))
        self.mouse_active = True

        # Windows 8 Right-Edge Hot Corner slides out the Charms Bar!
        if self.drag_idx == -1 and self.trans is None:
            if self.mx >= SCREEN_W - 6 and not self.charms_open:
                self.charms_open = True
            elif self.charms_open and self.mx < SCREEN_W - 110:
                self.charms_open = False

        # Drag-and-Drop Tile Rearrangement with Live Elastic Reflow!
        if self.active_app_id is None and (self.drag_arm is not None or self.drag_idx != -1):
            if self.drag_idx == -1 and self.drag_arm is not None:
                dx = self.mx - self.drag_arm["sx"]
                dy = self.my - self.drag_arm["sy"]
                if dx * dx + dy * dy >= 64.0:  # 8px drag threshold
                    idx = self.drag_arm["idx"]
                    if 0 <= idx < len(self.tiles):
                        self.drag_idx = idx
                        t = self.tiles[idx]
                        self.drag_off = (self.mx - (t["ax"] - self.scroll_x), self.my - t["ay"])
                        self.appbar_open = False
            if self.drag_idx != -1 and 0 <= self.drag_idx < len(self.tiles):
                t = self.tiles[self.drag_idx]
                t["ax"] = self.mx - self.drag_off[0] + self.scroll_x
                t["ay"] = self.my - self.drag_off[1]
                # Swap live whenever pointer enters another tile slot!
                px = self.mx + self.scroll_x
                py = self.my
                for oi, ot in enumerate(self.tiles):
                    if oi == self.drag_idx:
                        continue
                    if ot["tx"] <= px < ot["tx"] + ot["tw"] and ot["ty"] <= py < ot["ty"] + ot["th"]:
                        # Allow dragging within a group OR across groups!
                        t["group"] = ot.get("group", t.get("group", "Essentials"))
                        self.tiles[self.drag_idx], self.tiles[oi] = self.tiles[oi], self.tiles[self.drag_idx]
                        self.drag_idx = oi
                        self.sel_idx = oi
                        self.layout_tiles(snap=False)
                        break

    def _on_mouse_down(self, mbtn: int, mx: int, my: int):
        if self.trans is not None:
            return

        # 1. Charms Bar hits (highest priority when visible)
        if self.charms_anim > 0.35:
            for x1, y1, x2, y2, cid in self.charms_hits:
                if x1 <= mx < x2 and y1 <= my < y2:
                    self.charms_open = False
                    if cid == "start":
                        self.close_app()
                    elif cid == "games":
                        self.launch_entry_id("games")
                    elif cid == "muos":
                        self.request_muos_action("launcher")
                    elif cid == "muos_cfg":
                        self.request_muos_action("config")
                    elif cid == "reboot":
                        self.request_muos_action("reboot")
                    elif cid == "shutdown":
                        self.request_muos_action("shutdown")
                    return

        # 2. Active full-screen Metro App
        if self.active_app_id is not None:
            if mbtn == 1:
                self.apps[self.active_app_id].on_click(mx, my)
            elif mbtn == 3:
                self.close_app()
            return

        # 3. Bottom App Bar hits (Resize / Live / Unpin / Theme)
        if self.appbar_anim > 0.35 and my >= SCREEN_H - 72:
            for x1, y1, x2, y2, act in self.appbar_hits:
                if x1 <= mx < x2 and y1 <= my < y2:
                    ti = self.appbar_tile_idx
                    if act in ("small", "medium", "wide", "large"):
                        self.resize_tile(ti, act)
                    elif act == "toggle_live" and 0 <= ti < len(self.tiles):
                        self.tiles[ti]["live"] = not self.tiles[ti]["live"]
                        self.save_state()
                        self.show_toast(f"Live Tile: {'ON' if self.tiles[ti]['live'] else 'OFF'}")
                    elif act == "unpin":
                        self.unpin_tile(ti)
                    elif act == "allapps":
                        self.appbar_open = False
                        self.launch_entry_id("allapps")
                    elif act == "theme":
                        self.theme_idx = (self.theme_idx + 1) % len(WIN8_THEMES)
                        self.save_state()
                        self.show_toast(f"Theme: {WIN8_THEMES[self.theme_idx][0]}")
                    return
            return

        # 4. Header hits (All Apps pill, Charms pill)
        for x1, y1, x2, y2, hact in self.header_hits:
            if x1 <= mx < x2 and y1 <= my < y2 and mbtn == 1:
                if hact == "allapps":
                    self.launch_entry_id("allapps")
                elif hact == "charms":
                    self.charms_open = not self.charms_open
                return

        # 5. Start Screen Tiles
        idx = self._tile_at(mx, my)
        if idx != -1:
            self.sel_idx = idx
            if mbtn == 3:
                # Right click -> open Bottom App Bar to Resize / Unpin / Toggle Live!
                self.appbar_tile_idx = idx
                self.appbar_open = True
                return
            if mbtn == 1:
                self.tiles[idx]["press"] = 1.0
                self.drag_arm = {"idx": idx, "sx": mx, "sy": my}
        else:
            self.appbar_open = False
            self.charms_open = False

    def _on_mouse_up(self, mbtn: int, mx: int, my: int):
        if mbtn != 1:
            return
        if self.drag_idx != -1:
            self.drag_idx = -1
            self.drag_arm = None
            self.layout_tiles(snap=False)
            self.save_state()
            self.show_toast("Tile position saved", 1.2)
            return
        if self.drag_arm is not None:
            idx = self.drag_arm["idx"]
            self.drag_arm = None
            if self.active_app_id is None and 0 <= idx < len(self.tiles):
                self.launch_tile(idx)

    def _ensure_sel_visible(self):
        if not (0 <= self.sel_idx < len(self.tiles)):
            return
        t = self.tiles[self.sel_idx]
        if t["tx"] - self.target_scroll_x < 24:
            self.target_scroll_x = max(0.0, t["tx"] - 34)
        elif t["tx"] + t["tw"] - self.target_scroll_x > SCREEN_W - 24:
            self.target_scroll_x = min(self.max_scroll_x, t["tx"] + t["tw"] - SCREEN_W + 40)

    def _on_dpad(self, dx: int, dy: int):
        if self.trans is not None:
            return
        if self.active_app_id is not None:
            self.apps[self.active_app_id].on_dpad(dx, dy)
            return
        if not self.tiles:
            return
        cur = self.tiles[self.sel_idx]
        cx, cy = cur["tx"] + cur["tw"] * 0.5, cur["ty"] + cur["th"] * 0.5
        best_i, best_score = -1, 1e12
        for i, t in enumerate(self.tiles):
            if i == self.sel_idx:
                continue
            tx, ty = t["tx"] + t["tw"] * 0.5, t["ty"] + t["th"] * 0.5
            vx, vy = tx - cx, ty - cy
            if dx > 0 and vx <= 12: continue
            if dx < 0 and vx >= -12: continue
            if dy > 0 and vy <= 12: continue
            if dy < 0 and vy >= -12: continue
            primary = abs(vx) if dx != 0 else abs(vy)
            ortho = abs(vy) if dx != 0 else abs(vx)
            sc = primary + ortho * 2.2
            if sc < best_score:
                best_score = sc
                best_i = i
        if best_i != -1:
            self.sel_idx = best_i
            self._ensure_sel_visible()
        elif dx != 0:
            self.target_scroll_x = max(0.0, min(self.max_scroll_x, self.target_scroll_x + dx * 160))

    def poll_inputs(self) -> float:
        now = time.time()
        dt = max(0.001, min(0.05, now - self.last_frame_t))
        self.last_frame_t = now

        ev = SDL_Event()
        while sdl.SDL_PollEvent(ctypes.byref(ev)):
            self.dirty = True
            etype = int.from_bytes(ev.raw[0:4], "little")
            # Wake cleanly from active Screensaver on any button press / click (after 0.45s grace)
            if self.screensaver.active:
                if etype in (0x100, 0x401, 0x603) and self.screensaver.fade_t >= 0.45:
                    self.screensaver.stop()
                    self.last_user_activity = now
                continue
            if etype in (0x400, 0x401, 0x403, 0x603):
                self.last_user_activity = now
            if etype == 0x100:
                self.running = False
            elif etype == 0x400:
                self._on_mouse_move(
                    int.from_bytes(ev.raw[20:24], "little", signed=True),
                    int.from_bytes(ev.raw[24:28], "little", signed=True),
                )
            elif etype == 0x401:
                mbtn = int(ev.raw[16])
                mx = int.from_bytes(ev.raw[20:24], "little", signed=True)
                my = int.from_bytes(ev.raw[24:28], "little", signed=True)
                self._on_mouse_move(mx, my)
                self._on_mouse_down(mbtn, mx, my)
            elif etype == 0x402:
                mbtn = int(ev.raw[16])
                mx = int.from_bytes(ev.raw[20:24], "little", signed=True)
                my = int.from_bytes(ev.raw[24:28], "little", signed=True)
                self._on_mouse_up(mbtn, mx, my)
            elif etype == 0x403:
                wy = int.from_bytes(ev.raw[20:24], "little", signed=True)
                if self.active_app_id is None and wy != 0:
                    self.target_scroll_x = max(0.0, min(self.max_scroll_x, self.target_scroll_x - wy * 95))
            elif etype == 0x603:  # JOYBUTTONDOWN
                btn = int(ev.raw[12])
                self.btn_held[btn] = True
                if (self.btn_held.get(BTN_F) and btn == BTN_START) or (self.btn_held.get(BTN_START) and btn == BTN_F):
                    self.running = False
                    continue
                if btn == BTN_B:
                    self.b_used_as_mod = False
                elif btn in (BTN_A, BTN_L3):
                    if self.btn_held.get(BTN_B):
                        self.b_used_as_mod = True
                    if self.mouse_active:
                        self._on_mouse_down(1, int(self.mx), int(self.my))
                    elif self.active_app_id is not None:
                        self.apps[self.active_app_id].on_button("A")
                    else:
                        self.launch_tile(self.sel_idx)
                elif btn == BTN_X:
                    if self.active_app_id is not None:
                        self.apps[self.active_app_id].on_button("X")
                    elif self.mouse_active:
                        self._on_mouse_down(3, int(self.mx), int(self.my))
                    else:
                        self.appbar_tile_idx = self.sel_idx
                        self.appbar_open = not self.appbar_open
                elif btn == BTN_Y:
                    if self.active_app_id is not None:
                        self.apps[self.active_app_id].on_button("Y")
                    else:
                        # Quick cycle selected tile size right on Start Screen!
                        if 0 <= self.sel_idx < len(self.tiles):
                            order = ["small", "medium", "wide", "large"]
                            cur_s = self.tiles[self.sel_idx]["size"]
                            self.resize_tile(self.sel_idx, order[(order.index(cur_s) + 1) % len(order)])
                elif btn == BTN_L1:
                    if self.active_app_id is not None:
                        self.apps[self.active_app_id].on_button("L1")
                    else:
                        self.target_scroll_x = max(0.0, self.target_scroll_x - 220)
                elif btn == BTN_R1:
                    if self.active_app_id is not None:
                        self.apps[self.active_app_id].on_button("R1")
                    else:
                        self.charms_open = not self.charms_open
                elif btn == BTN_L2:
                    self.target_scroll_x = max(0.0, self.target_scroll_x - 260)
                elif btn == BTN_R2:
                    self.target_scroll_x = min(self.max_scroll_x, self.target_scroll_x + 260)
                elif btn == BTN_SELECT:
                    if self.active_app_id is None:
                        self.launch_entry_id("allapps")
                elif btn == BTN_START:
                    if self.active_app_id is not None:
                        self.close_app()
                    else:
                        self.charms_open = not self.charms_open
            elif etype == 0x604:  # JOYBUTTONUP
                btn = int(ev.raw[12])
                self.btn_held[btn] = False
                if btn == BTN_B:
                    was_mod = self.b_used_as_mod
                    self.b_used_as_mod = False
                    self.mouse_slow = False
                    if not was_mod:
                        if self.active_app_id is not None:
                            self.apps[self.active_app_id].on_button("B")
                        elif self.appbar_open:
                            self.appbar_open = False
                        elif self.charms_open:
                            self.charms_open = False
                        elif os.path.exists(WIN8_FROM_BOOT_FLAG):
                            # Running as booted OS shell: don't accidentally quit on B!
                            self.show_toast("Use Charms [R1] -> muOS or Power", 2.0)
                        elif now < self.exit_confirm_until:
                            self.running = False
                        else:
                            self.exit_confirm_until = now + 2.2
                            self.show_toast("Press B again to Exit Windows 8 (or F+START)", 2.2)
                elif btn in (BTN_A, BTN_L3):
                    if self.drag_arm is not None or self.drag_idx != -1:
                        self._on_mouse_up(1, int(self.mx), int(self.my))

        # D-Pad & Left/Right Analog Sticks
        dx, dy = 0, 0
        b_held = bool(self.btn_held.get(BTN_B))
        if self.joy:
            hat = sdl.SDL_JoystickGetHat(self.joy, 0)
            if hat & 1: dy = -1
            elif hat & 4: dy = 1
            elif hat & 8: dx = -1
            elif hat & 2: dx = 1

            if self.joy_axes >= 2:
                ax0 = sdl.SDL_JoystickGetAxis(self.joy, 0)
                ax1 = sdl.SDL_JoystickGetAxis(self.joy, 1)
                dz = 4500.0
                mag = (ax0 * ax0 + ax1 * ax1) ** 0.5
                if mag > dz:
                    self.last_user_activity = now
                    if self.screensaver.active and self.screensaver.fade_t >= 0.45:
                        self.screensaver.stop()
                        return dt
                    norm = min(1.0, (mag - dz) / (32767.0 - dz))
                    ux, uy = ax0 / mag, ax1 / mag
                    if b_held:
                        self.b_used_as_mod = True
                        self.mouse_slow = True
                        spd = 82.0 * (norm ** 1.15)
                    else:
                        self.mouse_slow = False
                        spd = 380.0 * (norm ** 1.4)
                    self._on_mouse_move(self.mx + ux * spd * dt, self.my + uy * spd * dt)
                    self.dirty = True
                else:
                    self.mouse_slow = bool(b_held and self.b_used_as_mod)

            if self.joy_axes >= 4 and self.active_app_id is None:
                rx = sdl.SDL_JoystickGetAxis(self.joy, 2)
                if abs(rx) > 9000:
                    self.target_scroll_x = max(0.0, min(self.max_scroll_x, self.target_scroll_x + (rx / 32767.0) * 440.0 * dt))
                    self.dirty = True

        cur = (dx, dy)
        if cur != (0, 0):
            self.last_user_activity = now
            if self.screensaver.active:
                if self.screensaver.fade_t >= 0.45:
                    self.screensaver.stop()
                return dt
            self.mouse_active = False
            if cur != self.dpad_dir:
                self.dpad_dir = cur
                self.dpad_next_rep = now + 0.25
                self._on_dpad(dx, dy)
                self.dirty = True
            elif now >= self.dpad_next_rep:
                self.dpad_next_rep = now + 0.095
                self._on_dpad(dx, dy)
                self.dirty = True
        else:
            self.dpad_dir = (0, 0)

        return dt

    # -----------------------------------------------------------------------
    # Live Tile Face Painters (Slide-Up & 3D Cosine Flip!)
    # -----------------------------------------------------------------------
    def _draw_tile_face(self, g, t: dict, face: int, x: int, y: int, w: int, h: int, alpha: int = 255):
        aid = t["app_id"]
        sz = t["size"]
        col = tuple(t["color"])
        # Subtle Metro diagonal tone inside tile
        g.fill_rect(x, y, w, h, col, alpha)
        g.fill_rect(x, y, w, 2, shade(col, 1.24), alpha)

        if sz == "small":
            g.draw_metro_icon(t["icon"], x + w // 2, y + h // 2, 22, self.anim_t, alpha)
            return

        # ---- LIVE WEATHER TILE (Open-Meteo!) ----
        if aid == "weather":
            wd = self.weather.snapshot()
            if face == 0:
                if w >= 160:
                    g.draw_weather_icon(wd["icon"], x + 44, y + h // 2 - 4, 46 if h < 140 else 64, self.anim_t, alpha)
                    g.draw_text(f"{wd['temp']}°", x + 86, y + (10 if h < 140 else 36), g.f_hero, (255, 255, 255), alpha=alpha)
                    g.draw_text(wd["cond"], x + 88, y + (58 if h < 140 else 92), g.f_bold, (235, 246, 255), max_w=w - 96, alpha=alpha)
                    g.draw_text(wd["city"], x + 10, y + h - 20, g.f_sbold, (255, 255, 255), max_w=w - 20, alpha=alpha)
                else:
                    g.draw_weather_icon(wd["icon"], x + w // 2, y + 32, 34, self.anim_t, alpha)
                    g.draw_text(f"{wd['temp']}° {wd['city']}", x + w // 2, y + h - 24, g.f_sbold, (255, 255, 255), align="center", max_w=w - 10, alpha=alpha)
            elif face == 1:
                g.draw_text(f"{wd['city']}  •  LIVE", x + 10, y + 8, g.f_micro, (215, 240, 255), alpha=alpha)
                g.draw_text(f"Feels Like: {wd['feels']}°C", x + 10, y + 26, g.f_bold, (255, 255, 255), alpha=alpha)
                g.draw_text(f"Humidity: {wd['humidity']}%", x + 10, y + 46, g.f_body, (230, 245, 255), alpha=alpha)
                g.draw_text(f"Wind: {wd['wind']} km/h", x + 10, y + 66, g.f_body, (230, 245, 255), alpha=alpha)
            else:
                g.draw_text("3-DAY FORECAST", x + 10, y + 8, g.f_micro, (215, 240, 255), alpha=alpha)
                daily = wd.get("daily") or []
                for di, (dlbl, tmax, tmin, dic, rp, _) in enumerate(daily[:3]):
                    ry = y + 25 + di * 22
                    g.draw_text(dlbl, x + 10, ry, g.f_sbold, (255, 255, 255), alpha=alpha)
                    g.draw_text(f"{tmax}° / {tmin}°", x + w - 10, ry, g.f_sbold, (230, 248, 255), align="right", alpha=alpha)
            return

        # ---- LIVE NEWS TILE (RSS Headlines!) ----
        if aid == "news":
            arts = self.news.snapshot("All")
            if arts:
                a = arts[face % len(arts)]
                g.draw_text(f"NEWS  •  {a['category'].upper()}", x + 10, y + 8, g.f_micro, (255, 196, 204), alpha=alpha)
                max_ln = 5 if h >= 140 else 3
                for li, ln in enumerate(g.wrap_text(a["title"], g.f_bold, w - 20, max_lines=max_ln)):
                    g.draw_text(ln, x + 10, y + 24 + li * 17, g.f_bold, (255, 255, 255), alpha=alpha)
                g.draw_text(a["source"], x + 10, y + h - 18, g.f_micro, (255, 215, 220), max_w=w - 20, alpha=alpha)
                return

        # ---- LIVE PHOTOS TILE (Real SD Card Slideshow!) ----
        if aid == "photos" and self.photo_paths:
            p = self.photo_paths[face % len(self.photo_paths)]
            if g.blit_image_cover(p, x, y, w, h, alpha=alpha):
                g.fill_rect(x, y + h - 24, w, 24, (0, 0, 0), int(125 * alpha / 255))
                g.draw_text("Photos", x + 10, y + h - 18, g.f_sbold, (255, 255, 255), alpha=alpha)
                return

        # ---- LIVE CLOCK TILE ----
        if aid == "clock":
            now = time.localtime()
            if face == 0:
                g.draw_text(time.strftime("%H:%M", now), x + w // 2, y + h // 2 - 12, g.f_title, (255, 255, 255), align="center_both", alpha=alpha)
                g.draw_text(time.strftime("%a %b %d", now), x + w // 2, y + h // 2 + 16, g.f_small, (235, 225, 255), align="center_both", alpha=alpha)
            else:
                ox, oy = x + w // 2, y + h // 2 - 6
                rad = min(w, h) // 3
                g.draw_circle(ox, oy, rad, (255, 255, 255), alpha)
                hr = (now.tm_hour % 12) + now.tm_min / 60.0
                mn = now.tm_min + now.tm_sec / 60.0
                for deg, fr, th in ((hr * 30, 0.55, 2), (mn * 6, 0.78, 2), (now.tm_sec * 6, 0.85, 1)):
                    ang = math.radians(deg - 90)
                    g.draw_line(ox, oy, ox + math.cos(ang) * rad * fr, oy + math.sin(ang) * rad * fr, (255, 255, 255), alpha, thick=th)
                g.draw_text("Clock", x + 8, y + h - 18, g.f_sbold, (255, 255, 255), alpha=alpha)
            return

        # ---- LIVE XBOX GAMES TILE ----
        if aid == "games":
            st = self.sys_stats
            if face == 0:
                g.draw_metro_icon("games", x + w // 2, y + h // 2 - 10, 38 if min(w, h) >= 90 else 28, self.anim_t, alpha)
                g.draw_text("Games", x + 10, y + h - 20, g.f_sbold, (255, 255, 255), alpha=alpha)
            else:
                g.draw_text("XBOX GAMES", x + 10, y + 10, g.f_micro, (195, 245, 205), alpha=alpha)
                gc = st.get("games_count")
                sc = st.get("systems_count")
                if gc:
                    g.draw_text(f"{gc}", x + 10, y + 24, g.f_title, (255, 255, 255), alpha=alpha)
                    g.draw_text(f"{sc} Systems", x + 10, y + h - 20, g.f_sbold, (215, 250, 220), alpha=alpha)
                else:
                    g.draw_text("ROMs", x + 10, y + 26, g.f_h1, (255, 255, 255), alpha=alpha)
                    g.draw_text("Play & Return", x + 10, y + h - 20, g.f_micro, (215, 250, 220), alpha=alpha)
            return

        # ---- LIVE TASK MANAGER TILE ----
        if aid == "taskmgr":
            st = self.sys_stats
            if face == 0:
                g.draw_metro_icon("taskmgr", x + w // 2, y + h // 2 - 10, 36 if min(w, h) >= 90 else 26, self.anim_t, alpha)
                g.draw_text("Task Mgr", x + 10, y + h - 20, g.f_sbold, (255, 255, 255), alpha=alpha)
            else:
                g.draw_text("TASK MANAGER", x + 10, y + 10, g.f_micro, (190, 225, 255), alpha=alpha)
                pc = st.get("proc_count") or len([d for d in os.listdir("/proc") if d.isdigit()])
                g.draw_text(f"{pc}", x + 10, y + 24, g.f_title, (255, 255, 255), alpha=alpha)
                g.draw_text(f"CPU {int(round(st['cpu']))}% • RAM {st['ram_used']}M", x + 10, y + h - 20, g.f_micro, (220, 240, 255), max_w=w - 16, alpha=alpha)
            return

        # ---- LIVE SYSTEM MONITOR TILE ----
        if aid == "monitor":
            st = self.sys_stats
            if face == 0:
                g.draw_text("CPU USAGE", x + 10, y + 10, g.f_micro, (190, 225, 255), alpha=alpha)
                g.draw_text(f"{int(round(st['cpu']))}%", x + 10, y + 24, g.f_title, (255, 255, 255), alpha=alpha)
                g.draw_text(f"TEMP {st['temp']}°C", x + 10, y + h - 20, g.f_sbold, (220, 240, 255), alpha=alpha)
            elif face == 1:
                g.draw_text("BATTERY", x + 10, y + 10, g.f_micro, (190, 225, 255), alpha=alpha)
                g.draw_text(f"{st['batt']}%", x + 10, y + 24, g.f_title, (255, 255, 255), alpha=alpha)
                g.draw_text(f"RAM {st['ram_used']}MB", x + 10, y + h - 20, g.f_sbold, (220, 240, 255), alpha=alpha)
            else:
                g.draw_text("STORAGE", x + 10, y + 10, g.f_micro, (190, 225, 255), alpha=alpha)
                g.draw_text(f"{st['sd_free']:.1f}G", x + 10, y + 24, g.f_title, (255, 255, 255), alpha=alpha)
                g.draw_text(f"CPU {int(round(st['cpu']))}%", x + 10, y + h - 20, g.f_sbold, (220, 240, 255), alpha=alpha)
            return

        # ---- ANBERNIC APPS & STANDARD METRO TILES (Live Flip Face 0 = Icon, Face 1 = Description!) ----
        if face == 1 and t.get("subtitle"):
            g.draw_text(t["name"], x + 10, y + 10, g.f_bold, (255, 255, 255), max_w=w - 20, alpha=alpha)
            for li, ln in enumerate(g.wrap_text(t["subtitle"], g.f_small, w - 20, max_lines=3 if h < 140 else 6)):
                g.draw_text(ln, x + 10, y + 30 + li * 15, g.f_small, (235, 245, 255), alpha=alpha)
            g.draw_text("Anbernic App", x + 10, y + h - 18, g.f_micro, (220, 235, 255), alpha=alpha)
        else:
            g.draw_metro_icon(t["icon"], x + w // 2, y + h // 2 - 8, 38 if min(w, h) >= 90 else 28, self.anim_t, alpha)
            g.draw_text(t["name"], x + 10, y + h - 20, g.f_sbold, (255, 255, 255), max_w=w - 18, alpha=alpha)

    def _draw_single_tile(self, g, idx: int, t: dict, is_dragged: bool = False):
        # Entrance cascade offset & alpha
        ex_off = 0.0
        alpha = 255
        if self.entrance_t > 0.0:
            delay = min(0.45, t["col"] * 0.038)
            p = clamp01((self.entrance_t - delay) / 0.42)
            ep = ease_out_quint(p)
            ex_off = (1.0 - ep) * 180.0
            alpha = int(255 * clamp01(p * 1.4))

        sc = 1.07 if is_dragged else (1.0 - t["press"] * 0.045)
        w = int(t["aw"] * sc)
        h = int(t["ah"] * sc)
        x = int(t["ax"] - self.scroll_x + ex_off + (t["aw"] - w) * 0.5)
        y = int(t["ay"] + (t["ah"] - h) * 0.5)

        if x + w < -20 or x > SCREEN_W + 20:
            return

        if is_dragged:
            g.fill_rect(x + 6, y + 8, w, h, (0, 0, 0), 130)

        # ---- RENDER LIVE TILE TRANSITION (SLIDE-UP OR 3D VERTICAL FLIP!) ----
        if t["l_anim"] > 0.0 and t["size"] != "small":
            ep = ease_in_out_cubic(t["l_anim"])
            if t["live_style"] == "slide_up":
                g.set_clip((x, y, w, h))
                off = int(ep * h)
                self._draw_tile_face(g, t, t["face"], x, y - off, w, h, alpha)
                self._draw_tile_face(g, t, t["next_face"], x, y + h - off, w, h, alpha)
                g.set_clip(None)
            else:
                # 3D Cosine Flip! First half closes old face -> 0, second half opens new face!
                c = math.cos(ep * math.pi)
                fh = max(2, int(abs(c) * h))
                fy = y + (h - fh) // 2
                face_show = t["face"] if ep < 0.5 else t["next_face"]
                g.set_clip((x, fy, w, fh))
                self._draw_tile_face(g, t, face_show, x, y, w, h, alpha)
                # Subtle 3D shading darkens tile near 90-degree edge!
                dark_a = int((1.0 - abs(c)) * 115)
                if dark_a > 4:
                    g.fill_rect(x, fy, w, fh, (0, 0, 0), dark_a)
                g.set_clip(None)
        else:
            g.set_clip((x, y, w, h))
            self._draw_tile_face(g, t, t["face"], x, y, w, h, alpha)
            g.set_clip(None)

        # Crisp Windows 8 Hover / Selected / Dragged White Halo Border
        hov = (self.mouse_active and self.drag_idx == -1 and x <= self.mx < x + w and y <= self.my < y + h and not self.appbar_open and not self.charms_open)
        if is_dragged or idx == self.sel_idx or (self.appbar_open and idx == self.appbar_tile_idx):
            g.draw_rect(x - 2, y - 2, w + 4, h + 4, (255, 255, 255), alpha, thick=2)
        elif hov:
            g.draw_rect(x - 1, y - 1, w + 2, h + 2, (255, 255, 255), int(185 * alpha / 255), thick=2)

    # -----------------------------------------------------------------------
    # Start Screen, Bottom App Bar, Right Charms Bar, & Zoom-Flip Transitions
    # -----------------------------------------------------------------------
    def draw_start_screen(self, g):
        g.draw_start_bg(self.theme_idx, self.scroll_x, self.anim_t, self.bg_image_path)
        self.header_hits = []

        # Iconic Windows 8 "Start" Header + User / Live Clock / All Apps Button
        g.draw_text("Start", 34, 24, g.f_title, (255, 255, 255))

        # Top-right Anbernic User Tile + Time + Battery
        now_s = time.strftime("%H:%M")
        g.draw_text("Anbernic", SCREEN_W - 64, 24, g.f_body, (255, 255, 255), align="right")
        g.draw_text(f"{now_s}  •  {self.sys_stats['batt']}%", SCREEN_W - 64, 42, g.f_small, (210, 232, 255), align="right")
        g.fill_rect(SCREEN_W - 54, 24, 34, 34, (255, 255, 255), 38)
        g.draw_metro_icon("settings", SCREEN_W - 37, 41, 20, self.anim_t)
        self.header_hits.append((SCREEN_W - 150, 18, SCREEN_W - 14, 62, "charms"))

        # Circular Windows 8.1-style Down Arrow "All Apps" pill near Start header
        g.draw_circle(124, 42, 12, (255, 255, 255), 185)
        g.draw_text("v", 124, 42, g.f_sbold, (255, 255, 255), align="center_both")
        g.draw_text("All Apps", 142, 35, g.f_small, (220, 235, 255))
        self.header_hits.append((108, 26, 204, 58, "allapps"))

        # Draw Windows 8 Tile Group Headers (e.g. "Essentials", "Anbernic Apps")
        for gn, gx, gw, gcol in self.group_headers:
            ex_off = 0.0
            ga = 220
            if self.entrance_t > 0.0:
                delay = min(0.45, gcol * 0.038)
                p = clamp01((self.entrance_t - delay) / 0.42)
                ex_off = (1.0 - ease_out_quint(p)) * 180.0
                ga = int(220 * clamp01(p * 1.4))
            hx = int(gx - self.scroll_x + ex_off)
            if hx + gw >= -20 and hx <= SCREEN_W + 20:
                g.draw_text(gn, hx, 74, g.f_body, (230, 240, 255), alpha=ga)

        # Draw all non-dragged tiles first, then dragged tile on top!
        for idx, t in enumerate(self.tiles):
            if idx != self.drag_idx:
                self._draw_single_tile(g, idx, t, is_dragged=False)
        if 0 <= self.drag_idx < len(self.tiles):
            self._draw_single_tile(g, self.drag_idx, self.tiles[self.drag_idx], is_dragged=True)

        # Horizontal Scroll Indicator Bar
        if self.max_scroll_x > 1.0:
            tr_w = SCREEN_W - 68
            g.fill_rect(34, 418, tr_w, 4, (255, 255, 255), 40)
            thumb_w = max(48, int(tr_w * SCREEN_W / (SCREEN_W + self.max_scroll_x)))
            thumb_x = 34 + int((tr_w - thumb_w) * (self.scroll_x / self.max_scroll_x))
            g.fill_rect(thumb_x, 418, thumb_w, 4, (255, 255, 255), 185)

        # Subtle bottom hint strip (hidden when App Bar slides up)
        if self.appbar_anim < 0.15:
            g.draw_text("[A] Open  [A+Stick] Drag Tile  [Y/X] Resize  [R1] Charms  [SEL] All Apps  [B+Stick] Slow",
                        SCREEN_W // 2, SCREEN_H - 16, g.f_small, (225, 235, 255), align="center_both", alpha=210)

        # ---- SLIDING BOTTOM APP BAR (Resize / Live / Unpin / Theme) ----
        if self.appbar_anim > 0.02:
            bh = 70
            by = int(SCREEN_H - bh * self.appbar_anim)
            g.fill_rect(0, by, SCREEN_W, bh, (18, 18, 24), 242)
            g.fill_rect(0, by, SCREEN_W, 2, (255, 255, 255), 90)
            self.appbar_hits = []
            cur_t = self.tiles[self.appbar_tile_idx] if 0 <= self.appbar_tile_idx < len(self.tiles) else None
            cur_sz = cur_t["size"] if cur_t else ""
            acts = [
                ("small", "Small", cur_sz == "small"),
                ("medium", "Medium", cur_sz == "medium"),
                ("wide", "Wide", cur_sz == "wide"),
                ("large", "Large", cur_sz == "large"),
                ("toggle_live", f"Live {'ON' if (cur_t and cur_t['live']) else 'OFF'}", bool(cur_t and cur_t["live"])),
                ("unpin", "Unpin", False),
                ("allapps", "All Apps", False),
                ("theme", "Theme", False),
            ]
            bw = 72
            bx = (SCREEN_W - len(acts) * (bw + 4)) // 2
            for act, lbl, hi in acts:
                cx = bx + bw // 2
                g.draw_circle(cx, by + 24, 15, (27, 161, 226) if hi else (255, 255, 255), 240)
                if hi:
                    g.fill_circle(cx, by + 24, 13, (27, 161, 226), 170)
                glyph = {"small": "1x1", "medium": "2x2", "wide": "4x2", "large": "4x4",
                         "toggle_live": "LV", "unpin": "×", "allapps": "+", "theme": "★"}[act]
                g.draw_text(glyph, cx, by + 24, g.f_micro, (255, 255, 255), align="center_both")
                g.draw_text(lbl, cx, by + 52, g.f_micro, (235, 240, 250), align="center_both")
                self.appbar_hits.append((bx, by + 4, bx + bw, by + bh - 4, act))
                bx += bw + 4

    def draw_charms_bar(self, g):
        if self.charms_anim <= 0.02:
            return
        cw = 86
        cx = int(SCREEN_W - cw * self.charms_anim)
        g.fill_rect(cx, 0, cw, SCREEN_H, (14, 14, 18), 242)
        g.fill_rect(cx, 0, 1, SCREEN_H, (255, 255, 255), 55)
        self.charms_hits = []
        items = [
            ("start",    "Start",    "allapps"),
            ("games",    "Games",    "games"),
            ("muos",     "muOS",     "muos"),
            ("muos_cfg", "muOS Cfg", "settings"),
            ("reboot",   "Reboot",   "reboot"),
            ("shutdown", "Power",    "power"),
        ]
        sy = 46
        for cid, lbl, ic in items:
            hov = (cx <= self.mx < cx + cw and sy <= self.my < sy + 64)
            if hov:
                g.fill_rect(cx + 2, sy, cw - 4, 62, (255, 255, 255), 34)
            g.draw_metro_icon(ic, cx + cw // 2, sy + 22, 24, self.anim_t)
            g.draw_text(lbl, cx + cw // 2, sy + 48, g.f_small, (255, 255, 255), align="center_both")
            self.charms_hits.append((cx, sy, cx + cw, sy + 64, cid))
            sy += 66

        # Iconic Windows 8 Bottom-Left Translucent Charms Clock & Date Card!
        a = int(235 * self.charms_anim)
        g.fill_rect(22, SCREEN_H - 118, 224, 92, (12, 12, 16), a)
        now = time.localtime()
        g.draw_text(time.strftime("%H:%M", now), 36, SCREEN_H - 110, g.f_hero, (255, 255, 255), alpha=a)
        g.draw_text(time.strftime("%A, %b %d", now), 38, SCREEN_H - 54, g.f_body, (220, 232, 250), alpha=a)
        g.draw_text(f"{self.sys_stats['batt']}%", 232, SCREEN_H - 102, g.f_bold, (120, 235, 165), align="right", alpha=a)

    def draw_transition(self, g):
        if not self.trans:
            return
        tr = self.trans
        p = clamp01(tr["t"] / tr["dur"])
        ep = ease_out_quint(p)
        if tr["mode"] == "launch":
            rx, ry, rw, rh = tr["rect"]
            x = int(lerp(rx, 0, ep))
            y = int(lerp(ry, 0, ep))
            w = int(lerp(rw, SCREEN_W, ep))
            h = int(lerp(rh, SCREEN_H, ep))
            g.fill_rect(x, y, w, h, tr["color"], 255)
            isz = int(lerp(36, 92, ep))
            g.draw_metro_icon(tr["icon"], x + w // 2, y + h // 2 - 14, isz, self.anim_t)
            if p > 0.35:
                g.draw_text(tr["name"], x + w // 2, y + h // 2 + 54, g.f_h1, (255, 255, 255),
                            align="center", alpha=int(255 * clamp01((p - 0.35) / 0.4)))
        else:
            # Zoom-out fade back to Start Screen
            a = int(255 * (1.0 - ep))
            g.fill_rect(0, 0, SCREEN_W, SCREEN_H, tr["color"], a)

    def _needs_full_fps(self) -> bool:
        """True while screensaver, transition, Live Tile flip/slide, scroll, drag, or stopwatch is active."""
        if self.screensaver.active:
            return True
        if self.entrance_t > 0.0 or self.trans is not None or self.drag_idx != -1:
            return True
        if abs(self.target_scroll_x - self.scroll_x) > 0.35:
            return True
        if 0.004 < self.appbar_anim < 0.996 or 0.004 < self.charms_anim < 0.996:
            return True
        if self.active_app_id == "clock" and self.apps["clock"].sw_running:
            return True
        if self.active_app_id is None:
            for t in self.tiles:
                if (t["l_anim"] > 0.0 or t["press"] > 0.0 or
                        abs(t["tx"] - t["ax"]) > 0.35 or abs(t["ty"] - t["ay"]) > 0.35 or
                        abs(t["tw"] - t["aw"]) > 0.35 or abs(t["th"] - t["ah"]) > 0.35):
                    return True
        return False

    def render(self):
        rt0 = time.perf_counter()
        g = self.gfx
        if self.screensaver.active:
            self.screensaver.render(g, draw_backdrop_fn=self.draw_start_screen)
            g.present()
            self._last_render_ms = (time.perf_counter() - rt0) * 1000.0
            self.dirty = False
            self.last_render_t = time.time()
            return
        g.clear(0, 0, 0)
        if self.active_app_id is not None:
            self.apps[self.active_app_id].render(g, self.anim_t)
        else:
            self.draw_start_screen(g)

        self.draw_charms_bar(g)
        self.draw_transition(g)

        if time.time() < self.toast_until and self.toast_msg:
            tw, _ = g.measure_text(self.toast_msg, g.f_bold)
            pw = min(SCREEN_W - 30, tw + 26)
            px = SCREEN_W - pw - 16
            py = 14
            g.fill_rect(px, py, pw, 30, (20, 20, 26), 238)
            g.fill_rect(px, py, 5, 30, (27, 161, 226))
            g.draw_text(self.toast_msg, px + 14, py + 8, g.f_sbold, (255, 255, 255))

        if self.mouse_active or self.drag_idx != -1:
            g.draw_cursor(int(self.mx), int(self.my), slow=self.mouse_slow)
        g.present()
        self._last_render_ms = (time.perf_counter() - rt0) * 1000.0
        self.dirty = False
        self.last_render_t = time.time()

    def run(self):
        def _sig(_s, _f):
            self.running = False
        signal.signal(signal.SIGTERM, _sig)
        signal.signal(signal.SIGINT, _sig)
        try:
            while self.running:
                t0 = time.time()
                dt = self.poll_inputs()
                self.update(dt)
                full_fps = self._needs_full_fps()
                # Also refresh toast expiry cleanly
                if self.toast_until > 0.0 and t0 >= self.toast_until:
                    self.toast_until = 0.0
                    self.dirty = True
                if full_fps or self.dirty or (t0 - self.last_render_t >= 0.5):
                    self.render()
                    # VSync paces full_fps cleanly; safety sleep only if VSync isn't blocking
                    el = time.time() - t0
                    if full_fps and el < 0.008:
                        time.sleep(0.016 - el)
                    elif not full_fps:
                        time.sleep(0.016)
                else:
                    # Cool idle polling: zero GPU redraws, <16ms input wake-up!
                    time.sleep(0.016)
        finally:
            self.cleanup()

    def cleanup(self):
        self.screensaver.stop()
        self.save_state()
        if self.joy:
            sdl.SDL_JoystickClose(self.joy)
            self.joy = None
        self.gfx.shutdown_sdl()


def main():
    Win8Shell().run()


if __name__ == "__main__":
    main()
