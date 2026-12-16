#!/usr/bin/env python3
"""Windows 8 Task Manager (Processes Heat-Map, Performance, Services, Kernel NT)."""

import os
import signal
import socket
import time

from apps.base import BaseMetroApp, MetroAppRegistry, draw_metro_header
from metro_gfx import SCREEN_W, SCREEN_H, shade

TM_TABS = ["Processes", "Performance", "Services", "Kernel (NT)"]
TM_PROTECTED = {
    "init", "systemd", "kthreadd", "sshd", "pipewire", "wireplumber",
    "wpa_supplicant", "dhcpcd", "dbus-daemon", "udevd", "frontend.sh",
    "hotkey.sh", "muhotkey", "win8.py", "python3",
}
TM_SERVICES = [
    ("pipewire",       "PipeWire Audio Server"),
    ("wireplumber",    "Audio Session Manager"),
    ("sshd",           "OpenSSH Remote Server"),
    ("wpa_supplicant", "Wi-Fi Authentication"),
    ("dhcpcd",         "DHCP Network Client"),
    ("frontend.sh",    "muOS Frontend Loop"),
    ("hotkey.sh",      "Anbernic Hotkey Daemon"),
    ("muhotkey",       "Hardware Key Listener"),
]


def _tm_heat_color(pct: float) -> tuple:
    """Authentic Windows 8 Task Manager heat-map cell colors (low=pale yellow -> high=coral orange)."""
    if pct >= 45.0:
        return (230, 92, 56)
    if pct >= 20.0:
        return (235, 148, 42)
    if pct >= 6.0:
        return (220, 186, 56)
    if pct >= 1.0:
        return (72, 92, 118)
    return (36, 48, 68)


@MetroAppRegistry.register
class MetroTaskManagerApp(BaseMetroApp):
    app_id = "taskmgr"

    """Authentic Windows 8 Task Manager with live /proc telemetry & safe End Task."""

    def __init__(self, shell):
        self.shell = shell
        self.tab = 0              # 0=Processes, 1=Performance, 2=Services, 3=Kernel (NT)
        self.k_sel = 0
        self.sort_by = "cpu"      # "cpu" | "mem" | "name"
        self.procs = []
        self.total_procs = 0
        self.total_threads = 0
        self.sel = 0
        self.scroll = 0
        self.hits = []
        self._prev_proc_ticks = {}
        self._prev_total_ticks = 0
        self._last_scan = 0.0
        self._end_confirm_pid = -1
        self._end_confirm_until = 0.0
        self._local_ip = "Not connected"
        self._kernel_ver = ""
        self._uptime_s = ""

    def on_open(self):
        self._end_confirm_pid = -1
        self.shell._poll_sys_stats()
        self._scan_procs(force=True)

    def _read_total_cpu_ticks(self) -> int:
        try:
            with open("/proc/stat", "r") as f:
                p = f.readline().split()
                if p and p[0] == "cpu":
                    return sum(int(x) for x in p[1:9])
        except Exception:
            pass
        return 0

    def _refresh_sys_info(self):
        try:
            with open("/proc/uptime", "r") as f:
                up = int(float(f.read().split()[0]))
            hrs, rem = divmod(up, 3600)
            mins, secs = divmod(rem, 60)
            self._uptime_s = f"{hrs:02d}:{mins:02d}:{secs:02d}"
        except Exception:
            self._uptime_s = "--:--:--"
        if not self._kernel_ver:
            try:
                with open("/proc/sys/kernel/osrelease", "r") as f:
                    self._kernel_ver = f.read().strip()
            except Exception:
                self._kernel_ver = "Linux aarch64"
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(0.1)
            s.connect(("8.8.8.8", 80))
            self._local_ip = s.getsockname()[0]
            s.close()
        except Exception:
            self._local_ip = "Offline"

    def _scan_procs(self, force: bool = False):
        now = time.time()
        if not force and (now - self._last_scan) < 1.0:
            return
        self._last_scan = now
        self._refresh_sys_info()

        cur_tot = self._read_total_cpu_ticks()
        d_tot = max(1, cur_tot - self._prev_total_ticks) if self._prev_total_ticks > 0 else 0
        self._prev_total_ticks = cur_tot

        new_ticks = {}
        rows = []
        tot_threads = 0
        my_pid = os.getpid()

        try:
            entries = os.listdir("/proc")
        except OSError:
            entries = []

        for dn in entries:
            if not dn.isdigit():
                continue
            pid = int(dn)
            pdir = "/proc/" + dn
            try:
                with open(pdir + "/stat", "r") as f:
                    raw = f.read()
                rp = raw.rfind(")")
                lp = raw.find("(")
                if lp < 0 or rp < 0:
                    continue
                comm = raw[lp + 1:rp]
                rest = raw[rp + 2:].split()
                if len(rest) < 20:
                    continue
                state = rest[0]
                utime = int(rest[11])
                stime = int(rest[12])
                n_thr = int(rest[17])
                tot_threads += max(1, n_thr)
                pticks = utime + stime
                new_ticks[pid] = pticks

                # Friendly name from cmdline if python/sh script
                disp = comm
                try:
                    with open(pdir + "/cmdline", "rb") as cf:
                        cparts = [x.decode("utf-8", "ignore") for x in cf.read().split(b"\x00") if x]
                    if cparts:
                        b0 = os.path.basename(cparts[0])
                        if b0 in ("python3", "python", "sh", "bash") and len(cparts) > 1 and not cparts[1].startswith("-"):
                            disp = os.path.basename(cparts[1])
                        elif b0:
                            disp = b0
                except Exception:
                    pass

                # Resident memory (VmRSS in KB -> MB)
                rss_kb = 0
                try:
                    with open(pdir + "/status", "r") as sf:
                        for ln in sf:
                            if ln.startswith("VmRSS:"):
                                rss_kb = int(ln.split()[1])
                                break
                except Exception:
                    pass
                # Skip pure kernel threads with 0 RSS so the list looks clean like Windows Task Manager!
                if rss_kb == 0 and pid != my_pid:
                    continue

                prev_t = self._prev_proc_ticks.get(pid)
                if d_tot > 0 and prev_t is not None:
                    cpu_pct = max(0.0, min(100.0, 100.0 * (pticks - prev_t) / float(d_tot)))
                else:
                    cpu_pct = 0.0

                prot = (pid <= 2 or pid == my_pid or comm in TM_PROTECTED or disp in TM_PROTECTED)
                rows.append({
                    "pid": pid,
                    "name": disp,
                    "comm": comm,
                    "state": state,
                    "cpu": cpu_pct,
                    "mem_mb": rss_kb / 1024.0,
                    "threads": n_thr,
                    "protected": prot,
                })
            except Exception:
                continue

        self._prev_proc_ticks = new_ticks
        self.total_procs = len(rows)
        self.total_threads = tot_threads

        if self.sort_by == "cpu":
            rows.sort(key=lambda r: (-r["cpu"], -r["mem_mb"], r["name"].lower()))
        elif self.sort_by == "mem":
            rows.sort(key=lambda r: (-r["mem_mb"], -r["cpu"], r["name"].lower()))
        else:
            rows.sort(key=lambda r: (r["name"].lower(), r["pid"]))

        self.procs = rows
        if self.procs:
            self.sel = max(0, min(self.sel, len(self.procs) - 1))
        else:
            self.sel = 0

        # Share live process summary with Start Screen Live Tile!
        self.shell.sys_stats["proc_count"] = self.total_procs
        if self.procs:
            top = max(self.procs, key=lambda r: (r["cpu"], r["mem_mb"]))
            self.shell.sys_stats["top_proc"] = top["name"]
            self.shell.sys_stats["top_proc_cpu"] = top["cpu"]

    def _cycle_sort(self):
        nxt = {"cpu": "mem", "mem": "name", "name": "cpu"}[self.sort_by]
        self.sort_by = nxt
        self._scan_procs(force=True)
        self.shell.show_toast(f"Sorted by: {nxt.upper()}")

    def _try_end_selected(self):
        if self.tab != 0 or not (0 <= self.sel < len(self.procs)):
            return
        p = self.procs[self.sel]
        if p["protected"]:
            self.shell.show_toast(f"Protected system process: {p['name']}")
            return
        now = time.time()
        if self._end_confirm_pid == p["pid"] and now < self._end_confirm_until:
            self._end_confirm_pid = -1
            try:
                os.kill(p["pid"], signal.SIGTERM)
                self.shell.show_toast(f"Ended task: {p['name']} (PID {p['pid']})")
                self._scan_procs(force=True)
            except Exception as ex:
                self.shell.show_toast(f"Could not end task: {ex}")
        else:
            self._end_confirm_pid = p["pid"]
            self._end_confirm_until = now + 2.5
            self.shell.show_toast(f"Press [Y] again to end {p['name']} (PID {p['pid']})", 2.5)

    def on_dpad(self, dx, dy):
        if dx != 0:
            self.tab = (self.tab + dx) % len(TM_TABS)
            self._end_confirm_pid = -1
        elif dy != 0 and self.tab == 0 and self.procs:
            self.sel = (self.sel + dy) % len(self.procs)
        elif dy != 0 and self.tab == 3:
            kp = self.shell.kernel.snapshot_procs()
            if kp:
                self.k_sel = (self.k_sel + dy) % len(kp)

    def on_button(self, btn):
        if btn == "B":
            self.shell.close_app()
        elif btn == "L1":
            self.tab = (self.tab - 1) % len(TM_TABS)
        elif btn == "R1":
            self.tab = (self.tab + 1) % len(TM_TABS)
        elif btn == "X":
            if self.tab == 0:
                self._cycle_sort()
            else:
                self._scan_procs(force=True)
                self.shell._poll_sys_stats()
        elif btn == "Y":
            if self.tab == 3:
                kp = self.shell.kernel.snapshot_procs()
                if 0 <= self.k_sel < len(kp):
                    p = kp[self.k_sel]
                    if p["is_system"] or p["app_id"] == "taskmgr":
                        self.shell.show_toast(f"Protected NT Kernel process: {p['name']}")
                    elif self.shell.kernel.terminate_pid(p["pid"]):
                        self.shell.show_toast(f"Terminated NT PID {p['pid']} ({p['name']})")
            else:
                self._try_end_selected()
        elif btn == "A":
            if self.tab == 3:
                kp = self.shell.kernel.snapshot_procs()
                if 0 <= self.k_sel < len(kp):
                    aid = kp[self.k_sel]["app_id"]
                    if aid in self.shell.apps and aid != "taskmgr":
                        self.shell.launch_entry_id(aid)
            elif self.tab == 0:
                self._scan_procs(force=True)

    def on_click(self, mx, my):
        for x1, y1, x2, y2, kind, val in reversed(self.hits):
            if x1 <= mx < x2 and y1 <= my < y2:
                if kind == "back":
                    self.shell.close_app()
                elif kind == "tab":
                    self.tab = val
                elif kind == "sort":
                    self.sort_by = val
                    self._scan_procs(force=True)
                elif kind == "row":
                    self.sel = val
                elif kind == "krow":
                    self.k_sel = val
                elif kind == "kswitch":
                    kp = self.shell.kernel.snapshot_procs()
                    if 0 <= self.k_sel < len(kp):
                        aid = kp[self.k_sel]["app_id"]
                        if aid in self.shell.apps and aid != "taskmgr":
                            self.shell.launch_entry_id(aid)
                elif kind == "kend":
                    self.on_button("Y")
                elif kind == "end_task":
                    self._try_end_selected()
                elif kind == "refresh":
                    self.shell._poll_sys_stats()
                    self._scan_procs(force=True)
                return

    def _render_processes_tab(self, g, st: dict):
        # Column Headers (clickable to sort!)
        hx, hy, hw = 20, 96, SCREEN_W - 40
        g.fill_rect(hx, hy, hw, 26, (18, 28, 46), 235)
        cols = [
            ("Name",   hx + 8,   230, "name", "left"),
            ("PID",    hx + 244, 58,  None,   "right"),
            ("State",  hx + 312, 54,  None,   "center"),
            (f"CPU ({int(round(st.get('cpu', 0)))}%)", hx + 372, 108, "cpu", "right"),
            (f"Memory ({int(100 * st['ram_used'] / max(1, st['ram_tot']))}%)", hx + 484, 112, "mem", "right"),
        ]
        for lbl, cx, cw, skey, align in cols:
            if skey and self.sort_by == skey:
                g.fill_rect(cx - 2, hy, cw + 4, 26, (27, 161, 226), 95)
                lbl = lbl + " v"
            tx = cx if align == "left" else (cx + cw // 2 if align == "center" else cx + cw - 4)
            g.draw_text(lbl, tx, hy + 13, g.f_sbold, (220, 238, 255), align=("center_both" if align == "center" else align))
            if skey:
                self.hits.append((cx - 2, hy, cx + cw + 2, hy + 26, "sort", skey))

        # Scrollable Heat-Map Process Rows
        vis = 11
        row_h = 26
        if self.sel < self.scroll:
            self.scroll = self.sel
        elif self.sel >= self.scroll + vis:
            self.scroll = self.sel - vis + 1

        ram_tot = max(1, st["ram_tot"])
        for r in range(vis):
            idx = self.scroll + r
            if idx >= len(self.procs):
                break
            p = self.procs[idx]
            ry = hy + 28 + r * row_h
            sel = (idx == self.sel)
            base_bg = (36, 72, 120) if sel else ((24, 34, 52) if r % 2 == 0 else (20, 29, 45))
            g.fill_rect(hx, ry, hw, row_h - 1, base_bg, 225)

            # Heat-map shaded CPU cell & Memory cell (iconic Windows 8 Task Manager look!)
            cpu_c = _tm_heat_color(p["cpu"])
            mem_pct = 100.0 * p["mem_mb"] / ram_tot
            mem_c = _tm_heat_color(mem_pct * 2.2)
            g.fill_rect(hx + 372, ry + 1, 108, row_h - 3, cpu_c, 210)
            g.fill_rect(hx + 484, ry + 1, 114, row_h - 3, mem_c, 210)

            if sel:
                g.draw_rect(hx, ry, hw, row_h - 1, (255, 255, 255), 220, thick=1)

            # Process Name (+ subtle lock badge if protected)
            nm_col = (255, 255, 255) if not p["protected"] else (195, 222, 248)
            g.draw_text(p["name"], hx + 8, ry + 6, g.f_small, nm_col, max_w=228)
            g.draw_text(str(p["pid"]), hx + 300, ry + 6, g.f_micro, (185, 208, 232), align="right")
            st_lbl = {"R": "Run", "S": "Sleep", "D": "Disk", "Z": "Zomb"}.get(p["state"], p["state"])
            g.draw_text(st_lbl, hx + 339, ry + 13, g.f_micro, (195, 215, 235), align="center_both")
            g.draw_text(f"{p['cpu']:.1f}%", hx + 474, ry + 6, g.f_sbold, (255, 255, 255), align="right")
            g.draw_text(f"{p['mem_mb']:.1f} MB", hx + 592, ry + 6, g.f_sbold, (255, 255, 255), align="right")
            self.hits.append((hx, ry, hx + hw, ry + row_h - 1, "row", idx))

        # Bottom Action Strip: Summary + End Task Button
        by = 418
        sel_p = self.procs[self.sel] if 0 <= self.sel < len(self.procs) else None
        g.draw_text(f"Processes: {self.total_procs}   •   Threads: {self.total_threads}   •   Sort: {self.sort_by.upper()}",
                    24, by + 12, g.f_small, (195, 218, 245))
        can_end = bool(sel_p and not sel_p["protected"])
        g.fill_rect(SCREEN_W - 148, by + 2, 128, 28, (186, 42, 52) if can_end else (64, 72, 86), 235)
        g.draw_text("End Task [Y]", SCREEN_W - 84, by + 16, g.f_sbold, (255, 255, 255), align="center_both")
        if can_end:
            self.hits.append((SCREEN_W - 148, by + 2, SCREEN_W - 20, by + 30, "end_task", None))

    def _render_performance_tab(self, g, st: dict):
        cpu_pct = st.get("cpu", 0.0)
        cores = st.get("cores", [0.0, 0.0, 0.0, 0.0])
        hist = st.get("cpu_hist", [0.0] * 40)
        mhz = st.get("cpu_mhz", 0)
        freq_s = f"{mhz / 1000.0:.2f} GHz" if mhz >= 1000 else (f"{mhz} MHz" if mhz > 0 else "ARM64")
        ram_pct = st["ram_used"] / max(1, st["ram_tot"])

        # Left Sidebar Mini-Cards (Classic Windows 8 Task Manager Performance sidebar!)
        sx, sw = 20, 152
        side_cards = [
            ("CPU",     f"{int(round(cpu_pct))}%", f"{freq_s} • {st['temp']}°C", (27, 161, 226)),
            ("Memory",  f"{st['ram_used']} MB",    f"of {st['ram_tot']} MB ({int(ram_pct*100)}%)", (142, 68, 173)),
            ("Storage", f"{st['sd_free']:.1f} GB", f"free of {st['sd_tot']:.1f} GB", (240, 163, 10)),
            ("Battery", f"{st['batt']}%",          f"Up {self._uptime_s}", (0, 168, 84)),
        ]
        for i, (lbl, v1, v2, col) in enumerate(side_cards):
            cy = 98 + i * 86
            g.fill_rect(sx, cy, sw, 78, (0, 0, 0), 95 if i > 0 else 135)
            g.fill_rect(sx, cy, 5, 78, col)
            g.draw_text(lbl, sx + 12, cy + 8, g.f_sbold, (195, 220, 245))
            g.draw_text(v1, sx + 12, cy + 26, g.f_h1, (255, 255, 255))
            g.draw_text(v2, sx + 12, cy + 54, g.f_micro, (185, 210, 235), max_w=sw - 18)

        # Right Main Pane: Live CPU Graph + Per-Core Bars + Counters
        rx, ry, rw, rh = 184, 98, SCREEN_W - 204, 336
        g.fill_rect(rx, ry, rw, rh, (0, 0, 0), 95)
        g.draw_text("CPU — Allwinner H700 Quad-Core", rx + 14, ry + 10, g.f_h2, (255, 255, 255))
        g.draw_text(f"{int(round(cpu_pct))}%  @  {freq_s}", rx + rw - 14, ry + 12, g.f_sbold, (110, 215, 255), align="right")

        # Live Area Graph
        gx, gy, gw, gh = rx + 14, ry + 36, rw - 28, 134
        cpu_col = (27, 161, 226)
        g.fill_rect(gx, gy, gw, gh, (8, 18, 34), 185)
        for frac in (0.25, 0.5, 0.75):
            ly = gy + int(gh * frac)
            g.draw_line(gx, ly, gx + gw, ly, cpu_col, 45)
        for vi in range(1, 7):
            lx = gx + int(gw * vi / 7.0)
            g.draw_line(lx, gy, lx, gy + gh, cpu_col, 35)
        if len(hist) >= 2:
            step = gw / float(len(hist) - 1)
            pts = [(gx + int(i * step), gy + gh - 2 - int((gh - 4) * max(0.0, min(1.0, v / 100.0))))
                   for i, v in enumerate(hist)]
            for i in range(len(pts) - 1):
                mid_y = (pts[i][1] + pts[i + 1][1]) // 2
                g.fill_rect(pts[i][0], mid_y, max(1, pts[i + 1][0] - pts[i][0]), gy + gh - mid_y, cpu_col, 65)
            for i in range(len(pts) - 1):
                g.draw_line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], (90, 215, 255), 255, thick=2)
        g.draw_rect(gx, gy, gw, gh, cpu_col, 150)

        # 4 Per-Core Bars (2x2 grid)
        for ci in range(min(4, len(cores))):
            r, c = ci // 2, ci % 2
            bx = rx + 14 + c * 206
            by = ry + 184 + r * 30
            cp = cores[ci]
            g.draw_text(f"Core {ci}", bx, by + 2, g.f_micro, (195, 220, 245))
            g.fill_rect(bx + 46, by + 3, 114, 11, (255, 255, 255), 32)
            bcol = (232, 80, 60) if cp >= 80 else ((240, 163, 10) if cp >= 55 else cpu_col)
            g.fill_rect(bx + 46, by + 3, max(2, int(114 * min(1.0, cp / 100.0))), 11, bcol)
            g.draw_text(f"{int(round(cp))}%", bx + 194, by + 2, g.f_micro, (255, 255, 255), align="right")

        # Bottom Counters (Windows 8 Task Manager style stats!)
        stats = [
            ("Utilization", f"{int(round(cpu_pct))}%"),
            ("Processes",   str(self.total_procs)),
            ("Threads",     str(self.total_threads)),
            ("Load Avg",    f"{st.get('load1', 0.0):.2f}"),
            ("Up time",     self._uptime_s),
            ("CPU Temp",    f"{st['temp']}°C"),
        ]
        for i, (k, v) in enumerate(stats):
            r, c = i // 3, i % 3
            kx = rx + 14 + c * 140
            ky = ry + 250 + r * 42
            g.draw_text(k, kx, ky, g.f_micro, (175, 200, 230))
            g.draw_text(v, kx, ky + 14, g.f_h2, (255, 255, 255))

    def _render_services_tab(self, g, st: dict):
        running_names = {p["comm"] for p in self.procs} | {p["name"] for p in self.procs}

        # Left Panel: Key System Services
        lx, ly, lw = 20, 98, 366
        g.fill_rect(lx, ly, lw, 336, (0, 0, 0), 95)
        g.draw_text("SYSTEM SERVICES & DAEMONS", lx + 14, ly + 12, g.f_sbold, (190, 220, 248))
        for i, (sname, sdesc) in enumerate(TM_SERVICES):
            ry = ly + 38 + i * 36
            is_up = sname in running_names
            g.fill_rect(lx + 10, ry, lw - 20, 31, (255, 255, 255), 16)
            g.draw_text(sname, lx + 18, ry + 4, g.f_sbold, (255, 255, 255))
            g.draw_text(sdesc, lx + 18, ry + 18, g.f_micro, (180, 205, 232))
            bcol = (0, 168, 84) if is_up else (140, 56, 62)
            g.fill_rect(lx + lw - 86, ry + 6, 66, 18, bcol, 230)
            g.draw_text("Running" if is_up else "Stopped", lx + lw - 53, ry + 15, g.f_micro,
                        (255, 255, 255), align="center_both")

        # Right Panel: Network & Device Info
        rx, ry, rw = 398, 98, SCREEN_W - 418
        g.fill_rect(rx, ry, rw, 336, (0, 0, 0), 95)
        g.draw_text("NETWORK & SYSTEM", rx + 14, ry + 12, g.f_sbold, (190, 220, 248))
        infos = [
            ("IP Address", self._local_ip),
            ("Device",     "Anbernic RG35XX H"),
            ("OS Shell",   "Windows 8 + muOS"),
            ("Kernel",     self._kernel_ver),
            ("Uptime",     self._uptime_s),
            ("RAM Free",   f"{max(0, st['ram_tot'] - st['ram_used'])} MB"),
            ("CPU Temp",   f"{st['temp']}°C"),
        ]
        for i, (k, v) in enumerate(infos):
            iy = ry + 42 + i * 40
            g.draw_text(k, rx + 14, iy, g.f_micro, (175, 205, 235))
            g.draw_text(v, rx + 14, iy + 14, g.f_sbold, (255, 255, 255), max_w=rw - 24)

    def _render_kernel_tab(self, g):
        k = self.shell.kernel
        kp = k.snapshot_procs()
        if kp:
            self.k_sel = max(0, min(self.k_sel, len(kp) - 1))

        # Kernel Telemetry Header Strip
        hx, hy, hw = 20, 96, SCREEN_W - 40
        g.fill_rect(hx, hy, hw, 34, (0, 0, 0), 105)
        g.fill_rect(hx, hy, 5, 34, (142, 68, 173))
        g.draw_text(
            f"NTOSKRNL 6.2  •  DWM Windows: {len(k.windows)}  •  Context Switches: {k.context_switches}  •  Ticks: {k.total_ticks}",
            hx + 14, hy + 10, g.f_sbold, (215, 232, 255), max_w=hw - 24,
        )

        # Table Header
        ty = hy + 40
        g.fill_rect(hx, ty, hw, 24, (18, 28, 46), 235)
        g.draw_text("NT Process / Window", hx + 8, ty + 5, g.f_sbold, (210, 232, 255))
        g.draw_text("PID", hx + 276, ty + 5, g.f_sbold, (210, 232, 255), align="right")
        g.draw_text("HWND", hx + 344, ty + 5, g.f_sbold, (210, 232, 255), align="right")
        g.draw_text("State", hx + 412, ty + 5, g.f_sbold, (210, 232, 255), align="center")
        g.draw_text("Mode", hx + 506, ty + 5, g.f_sbold, (210, 232, 255), align="center")
        g.draw_text("CPU ms", hx + 592, ty + 5, g.f_sbold, (210, 232, 255), align="right")

        row_h = 26
        for i, p in enumerate(kp[:10]):
            ry = ty + 26 + i * row_h
            sel = (i == self.k_sel)
            g.fill_rect(hx, ry, hw, row_h - 1, (48, 72, 126) if sel else ((24, 34, 52) if i % 2 == 0 else (20, 29, 45)), 230)
            if sel:
                g.draw_rect(hx, ry, hw, row_h - 1, (255, 255, 255), 210)
            st_col = (115, 240, 160) if p["state"] == "Running" else ((155, 210, 255) if p["state"] == "System" else (245, 200, 110))
            g.draw_text(p["name"], hx + 8, ry + 6, g.f_small, (255, 255, 255), max_w=230)
            g.draw_text(str(p["pid"]), hx + 276, ry + 6, g.f_micro, (190, 215, 240), align="right")
            g.draw_text(p["hwnd"], hx + 344, ry + 6, g.f_micro, (190, 215, 240), align="right")
            g.draw_text(p["state"], hx + 412, ry + 13, g.f_micro, st_col, align="center_both")
            g.draw_text(p["mode"], hx + 506, ry + 13, g.f_micro, (205, 222, 245), align="center_both")
            g.draw_text(f"{p['cpu_ms']:.0f}", hx + 592, ry + 6, g.f_micro, (230, 242, 255), align="right")
            self.hits.append((hx, ry, hx + hw, ry + row_h - 1, "krow", i))

        by = 418
        sel_p = kp[self.k_sel] if 0 <= self.k_sel < len(kp) else None
        can_sw = bool(sel_p and sel_p["app_id"] in self.shell.apps and sel_p["app_id"] != "taskmgr")
        can_end = bool(sel_p and not sel_p["is_system"] and sel_p["app_id"] != "taskmgr")
        g.fill_rect(24, by + 2, 138, 28, (27, 138, 206) if can_sw else (58, 66, 80), 235)
        g.draw_text("Switch To [A]", 93, by + 16, g.f_sbold, (255, 255, 255), align="center_both")
        if can_sw:
            self.hits.append((24, by + 2, 162, by + 30, "kswitch", None))

        g.fill_rect(SCREEN_W - 148, by + 2, 128, 28, (186, 42, 52) if can_end else (58, 66, 80), 235)
        g.draw_text("End Task [Y]", SCREEN_W - 84, by + 16, g.f_sbold, (255, 255, 255), align="center_both")
        if can_end:
            self.hits.append((SCREEN_W - 148, by + 2, SCREEN_W - 20, by + 30, "kend", None))

    def render(self, g, anim_t: float):
        self.hits = []
        self._scan_procs(force=False)
        g.fill_vgrad(0, 0, SCREEN_W, SCREEN_H, (18, 28, 48), (28, 44, 74), steps=16)
        draw_metro_header(g, "Task Manager", (43, 87, 151), self.hits, right_btns=[("refresh", "Refresh")])

        # Windows 8 Task Manager Tab Strip
        tx = 20
        for i, tname in enumerate(TM_TABS):
            tw = max(92, g.measure_text(tname, g.f_sbold)[0] + 28)
            act = (i == self.tab)
            g.fill_rect(tx, 62, tw, 26, (27, 161, 226) if act else (255, 255, 255), 220 if act else 22)
            g.draw_text(tname, tx + tw // 2, 75, g.f_sbold, (255, 255, 255), align="center_both")
            self.hits.append((tx, 62, tx + tw, 88, "tab", i))
            tx += tw + 6

        st = self.shell.sys_stats
        if self.tab == 0:
            self._render_processes_tab(g, st)
        elif self.tab == 1:
            self._render_performance_tab(g, st)
        elif self.tab == 2:
            self._render_services_tab(g, st)
        else:
            self._render_kernel_tab(g)

        hint = ("[L1/R1] Tabs   [X] Sort   [Y] End Task   [B] Back" if self.tab == 0
                else ("[L1/R1] Tabs   [A] Switch App   [Y] Terminate NT Task   [B] Back" if self.tab == 3
                      else "[L1/R1] Switch Tabs   [X] Refresh   [B] Back to Start"))
        g.draw_text(hint, SCREEN_W // 2, SCREEN_H - 14, g.f_small, (205, 224, 245), align="center_both")


# ---------------------------------------------------------------------------
# 10. WINDOWS 8 MUBOX GAMES APP (Native ROM Browser + Direct muOS launch.sh!)
# ---------------------------------------------------------------------------
ROM_SKIP_EXTS = {
    ".cfg", ".srm", ".sav", ".state", ".txt", ".nfo", ".xml", ".db",
    ".png", ".jpg", ".jpeg", ".bmp", ".webp", ".gif", ".mp4", ".ini",
    ".log", ".bak", ".tmp", ".rtc", ".oops", ".opt", ".remap", ".cht",
}
CORE_INFO_ROOT = "/opt/muos/share/info/core"
ASSIGN_ROOT    = "/opt/muos/share/info/assign"
CATALOGUE_ROOT = "/mnt/mmc/MUOS/info/catalogue"
NAME_GLOBAL    = "/mnt/mmc/MUOS/info/name/global.json"
TAG_TXT_PATH   = "/mnt/mmc/MUOS/info/name/tag.txt"

TAG_COLORS = {
    "Completed":    (0, 168, 84),
    "In Progress":  (27, 161, 226),
    "Backlog":      (240, 163, 10),
    "Cursed":       (196, 40, 56),
    "Homebrew":     (142, 68, 173),
    "Romhack":      (218, 92, 40),
    "Translated":   (0, 171, 169),
    "Replay":       (80, 180, 48),
    "Abandoned":    (110, 118, 130),
}


