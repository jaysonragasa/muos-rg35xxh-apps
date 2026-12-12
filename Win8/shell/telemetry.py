#!/usr/bin/env python3
"""Hardware telemetry polling (/proc/stat, memory, disk, battery, thermal) & photo scanning."""

import os
import shutil

from shell.constants import BATTERY_PATH


class SystemTelemetryMixin:
    """Single-responsibility system telemetry and SD card photo discovery mixin."""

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
