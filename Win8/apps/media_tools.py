#!/usr/bin/env python3
"""Windows 8 Metro Media & Utility Apps: Photos, Clock, Calculator, System Monitor."""

import math
import os
import time

from apps.base import BaseMetroApp, MetroAppRegistry, draw_metro_header
from metro_gfx import SCREEN_W, SCREEN_H


@MetroAppRegistry.register
class MetroPhotosApp(BaseMetroApp):
    app_id = "photos"

    def __init__(self, shell):
        self.shell = shell
        self.sel = 0
        self.fullscreen = False
        self.hits = []

    def on_open(self):
        self.fullscreen = False
        self.shell.scan_photos()

    def on_dpad(self, dx, dy):
        n = len(self.shell.photo_paths)
        if not n:
            return
        if self.fullscreen:
            self.sel = (self.sel + (dx or dy)) % n
        else:
            self.sel = (self.sel + dx + dy * 4) % n

    def on_button(self, btn):
        if btn == "B":
            if self.fullscreen:
                self.fullscreen = False
            else:
                self.shell.close_app()
        elif btn == "A" and self.shell.photo_paths:
            self.fullscreen = not self.fullscreen
        elif btn == "Y" and self.shell.photo_paths:
            p = self.shell.photo_paths[self.sel % len(self.shell.photo_paths)]
            self.shell.bg_image_path = p
            self.shell.save_state()
            self.shell.show_toast(f"Start BG: {os.path.basename(p)}")

    def on_click(self, mx, my):
        for x1, y1, x2, y2, kind, val in reversed(self.hits):
            if x1 <= mx < x2 and y1 <= my < y2:
                if kind == "back":
                    if self.fullscreen:
                        self.fullscreen = False
                    else:
                        self.shell.close_app()
                elif kind == "set_bg" and self.shell.photo_paths:
                    p = self.shell.photo_paths[self.sel % len(self.shell.photo_paths)]
                    self.shell.bg_image_path = p
                    self.shell.save_state()
                    self.shell.show_toast(f"Start BG: {os.path.basename(p)}")
                elif kind == "photo":
                    self.sel = val
                    self.fullscreen = True
                return

    def render(self, g, anim_t: float):
        self.hits = []
        g.fill_vgrad(0, 0, SCREEN_W, SCREEN_H, (10, 44, 58), (18, 72, 86), steps=16)
        draw_metro_header(g, "Photos", (0, 130, 153), self.hits)
        ps = self.shell.photo_paths
        if not ps:
            g.draw_text("No screenshots or images found on /mnt/mmc.", SCREEN_W // 2, 230, g.f_h2, (220, 240, 245), align="center")
            return
        # Top-right quick button to set selected photo as Start Background
        g.fill_rect(SCREEN_W - 148, 22, 128, 28, (255, 255, 255), 35)
        g.draw_rect(SCREEN_W - 148, 22, 128, 28, (255, 255, 255), 140)
        g.draw_text("Set Start BG [Y]", SCREEN_W - 84, 36, g.f_micro, (255, 255, 255), align="center_both")
        self.hits.append((SCREEN_W - 148, 22, SCREEN_W - 20, 50, "set_bg", None))
        if self.fullscreen:
            p = ps[self.sel % len(ps)]
            g.fill_rect(20, 62, SCREEN_W - 40, 384, (0, 0, 0), 170)
            g.set_clip((24, 66, SCREEN_W - 48, 376))
            g.blit_image_cover(p, 24, 66, SCREEN_W - 48, 376)
            g.set_clip(None)
            g.draw_text(f"{os.path.basename(p)}  [{self.sel + 1}/{len(ps)}]   •   [Y] Set Start BG",
                        SCREEN_W // 2, 460, g.f_small, (255, 255, 255), align="center_both")
        else:
            cols = 4
            cw, ch = 144, 110
            for i, p in enumerate(ps[:12]):
                r, c = i // cols, i % cols
                x, y = 20 + c * (cw + 8), 72 + r * (ch + 10)
                g.fill_rect(x, y, cw, ch, (18, 28, 36))
                g.set_clip((x + 2, y + 2, cw - 4, ch - 22))
                g.blit_image_cover(p, x + 2, y + 2, cw - 4, ch - 22)
                g.set_clip(None)
                g.draw_text(os.path.basename(p), x + 6, y + ch - 17, g.f_micro, (235, 245, 250), max_w=cw - 12)
                if i == self.sel:
                    g.draw_rect(x, y, cw, ch, (255, 255, 255), 240, thick=2)
                self.hits.append((x, y, x + cw, y + ch, "photo", i))
            g.draw_text("[A] View Photo   [Y] Set as Start Background   [B] Back",
                        SCREEN_W // 2, SCREEN_H - 14, g.f_small, (210, 235, 242), align="center_both")


# ---------------------------------------------------------------------------
# 4. METRO CLOCK & STOPWATCH
# ---------------------------------------------------------------------------
@MetroAppRegistry.register
class MetroClockApp(BaseMetroApp):
    app_id = "clock"

    def __init__(self, shell):
        self.shell = shell
        self.sw_running = False
        self.sw_start = 0.0
        self.sw_acc = 0.0
        self.hits = []

    def on_open(self):
        pass

    def on_dpad(self, dx, dy):
        pass

    def on_button(self, btn):
        if btn == "B":
            self.shell.close_app()
        elif btn == "A":
            self._toggle_sw()
        elif btn == "Y":
            self.sw_running = False
            self.sw_acc = 0.0

    def _toggle_sw(self):
        if self.sw_running:
            self.sw_acc += time.time() - self.sw_start
            self.sw_running = False
        else:
            self.sw_start = time.time()
            self.sw_running = True

    def on_click(self, mx, my):
        for x1, y1, x2, y2, kind, val in reversed(self.hits):
            if x1 <= mx < x2 and y1 <= my < y2:
                if kind == "back":
                    self.shell.close_app()
                elif kind == "sw_toggle":
                    self._toggle_sw()
                elif kind == "sw_reset":
                    self.sw_running = False
                    self.sw_acc = 0.0
                return

    def render(self, g, anim_t: float):
        self.hits = []
        g.fill_vgrad(0, 0, SCREEN_W, SCREEN_H, (42, 16, 84), (78, 28, 134), steps=16)
        draw_metro_header(g, "Clock & Stopwatch", (106, 0, 255), self.hits)

        now = time.localtime()
        # Big Digital Time + Analog Dial
        ox, oy, rad = 162, 224, 92
        g.draw_circle(ox, oy, rad, (255, 255, 255), 220)
        g.draw_circle(ox, oy, rad - 2, (255, 255, 255), 110)
        for h in range(12):
            ang = math.radians(h * 30 - 90)
            g.draw_line(ox + math.cos(ang) * (rad - 10), oy + math.sin(ang) * (rad - 10),
                        ox + math.cos(ang) * (rad - 3), oy + math.sin(ang) * (rad - 3), (255, 255, 255), 200, thick=2)
        hr = (now.tm_hour % 12) + now.tm_min / 60.0
        mn = now.tm_min + now.tm_sec / 60.0
        for val, frac, col, th in (
            (hr * 30, 0.52, (255, 255, 255), 4),
            (mn * 6, 0.76, (255, 255, 255), 3),
            (now.tm_sec * 6, 0.84, (96, 220, 255), 2),
        ):
            ang = math.radians(val - 90)
            g.draw_line(ox, oy, ox + math.cos(ang) * rad * frac, oy + math.sin(ang) * rad * frac, col, 240, thick=th)
        g.fill_circle(ox, oy, 5, (255, 255, 255))

        g.draw_text(time.strftime("%H:%M:%S", now), 312, 118, g.f_hero, (255, 255, 255))
        g.draw_text(time.strftime("%A, %B %d, %Y", now), 314, 174, g.f_h2, (218, 200, 255))

        # Stopwatch Metro Card
        el = self.sw_acc + ((time.time() - self.sw_start) if self.sw_running else 0.0)
        sm, ss = int(el // 60), el % 60.0
        g.fill_rect(312, 224, 296, 138, (0, 0, 0), 74)
        g.draw_text("STOPWATCH", 328, 236, g.f_sbold, (186, 226, 255))
        g.draw_text(f"{sm:02d}:{ss:05.2f}", 328, 258, g.f_title, (255, 255, 255))
        g.fill_rect(328, 312, 120, 34, (0, 148, 72) if not self.sw_running else (210, 120, 16))
        g.draw_text("Pause" if self.sw_running else "Start [A]", 388, 329, g.f_bold, (255, 255, 255), align="center_both")
        self.hits.append((328, 312, 448, 346, "sw_toggle", None))
        g.fill_rect(460, 312, 120, 34, (90, 54, 120))
        g.draw_text("Reset [Y]", 520, 329, g.f_bold, (255, 255, 255), align="center_both")
        self.hits.append((460, 312, 580, 346, "sw_reset", None))


# ---------------------------------------------------------------------------
# 5. METRO CALCULATOR
# ---------------------------------------------------------------------------
MCALC_GRID = [
    ["C", "CE", "Back", "/"],
    ["7", "8", "9", "*"],
    ["4", "5", "6", "-"],
    ["1", "2", "3", "+"],
    ["+/-", "0", ".", "="],
]


@MetroAppRegistry.register
class MetroCalcApp(BaseMetroApp):
    app_id = "calc"

    def __init__(self, shell):
        self.shell = shell
        self.disp = "0"
        self.acc = 0.0
        self.op = ""
        self.new = True
        self.r, self.c = 1, 0
        self.hits = []

    def on_open(self):
        pass

    def _press(self, k: str):
        try:
            cur = float(self.disp)
        except ValueError:
            cur = 0.0
        if k in "0123456789":
            self.disp = k if (self.new or self.disp == "0") else (self.disp + k)[:14]
            self.new = False
        elif k == ".":
            if self.new:
                self.disp, self.new = "0.", False
            elif "." not in self.disp:
                self.disp += "."
        elif k == "C":
            self.disp, self.acc, self.op, self.new = "0", 0.0, "", True
        elif k == "CE":
            self.disp, self.new = "0", True
        elif k == "Back":
            self.disp = self.disp[:-1] if len(self.disp) > 1 else "0"
        elif k == "+/-":
            self.disp = f"{-cur:g}"
        elif k in ("+", "-", "*", "/", "="):
            if self.op and not self.new:
                if self.op == "+": self.acc += cur
                elif self.op == "-": self.acc -= cur
                elif self.op == "*": self.acc *= cur
                elif self.op == "/": self.acc = self.acc / cur if cur else 0.0
                self.disp = f"{self.acc:.10g}"
            else:
                self.acc = cur
            self.op = "" if k == "=" else k
            self.new = True

    def on_dpad(self, dx, dy):
        self.r = (self.r + dy) % 5
        self.c = (self.c + dx) % 4

    def on_button(self, btn):
        if btn == "B":
            self.shell.close_app()
        elif btn == "A":
            self._press(MCALC_GRID[self.r][self.c])

    def on_click(self, mx, my):
        for x1, y1, x2, y2, kind, val in reversed(self.hits):
            if x1 <= mx < x2 and y1 <= my < y2:
                if kind == "back":
                    self.shell.close_app()
                elif kind == "k":
                    self.r, self.c = val
                    self._press(MCALC_GRID[self.r][self.c])
                return

    def render(self, g, anim_t: float):
        self.hits = []
        g.fill_vgrad(0, 0, SCREEN_W, SCREEN_H, (0, 68, 46), (0, 108, 72), steps=16)
        draw_metro_header(g, "Calculator", (0, 138, 0), self.hits)
        # Display
        g.fill_rect(120, 74, 400, 64, (0, 0, 0), 90)
        g.draw_text(self.disp, 506, 106, g.f_hero, (255, 255, 255), align="right")
        # 5x4 Flat Metro Keys
        for ri, row in enumerate(MCALC_GRID):
            for ci, k in enumerate(row):
                x, y = 120 + ci * 102, 148 + ri * 60
                sel = (ri == self.r and ci == self.c)
                col = (0, 168, 106) if k == "=" else ((24, 52, 46) if k in ("C", "CE", "Back", "/", "*", "-", "+") else (18, 36, 32))
                g.fill_rect(x, y, 96, 54, col, 220)
                if sel:
                    g.draw_rect(x, y, 96, 54, (255, 255, 255), 240, thick=2)
                g.draw_text(k, x + 48, y + 27, g.f_h2, (255, 255, 255), align="center_both")
                self.hits.append((x, y, x + 96, y + 54, "k", (ri, ci)))


# ---------------------------------------------------------------------------
# 6. METRO SYSTEM MONITOR (Windows 8 Task Manager Performance Style!)
# ---------------------------------------------------------------------------
@MetroAppRegistry.register
class MetroMonitorApp(BaseMetroApp):
    app_id = "monitor"

    def __init__(self, shell):
        self.shell = shell
        self.hits = []

    def on_open(self):
        self.shell._poll_sys_stats()

    def on_dpad(self, dx, dy):
        pass

    def on_button(self, btn):
        if btn == "B":
            self.shell.close_app()

    def on_click(self, mx, my):
        for x1, y1, x2, y2, kind, val in reversed(self.hits):
            if x1 <= mx < x2 and y1 <= my < y2 and kind == "back":
                self.shell.close_app()
                return

    def render(self, g, anim_t: float):
        self.hits = []
        g.fill_vgrad(0, 0, SCREEN_W, SCREEN_H, (16, 26, 46), (26, 44, 76), steps=16)
        draw_metro_header(g, "System Monitor", (0, 80, 239), self.hits)

        st = self.shell.sys_stats
        cpu_pct = st.get("cpu", 0.0)
        cores = st.get("cores", [0.0, 0.0, 0.0, 0.0])
        hist = st.get("cpu_hist", [0.0] * 40)
        mhz = st.get("cpu_mhz", 0)
        freq_s = f"{mhz / 1000.0:.2f} GHz" if mhz >= 1000 else (f"{mhz} MHz" if mhz > 0 else "ARM64")

        # ---- HERO FULL-WIDTH CPU CARD + LIVE SCROLLING TASK MANAGER GRAPH ----
        cx, cy, cw, ch = 24, 74, 592, 166
        cpu_col = (27, 161, 226)
        g.fill_rect(cx, cy, cw, ch, (0, 0, 0), 85)
        g.fill_rect(cx, cy, 6, ch, cpu_col)

        g.draw_text("CPU USAGE", cx + 18, cy + 12, g.f_sbold, (180, 218, 250))
        g.draw_text(f"{freq_s}  •  TEMP {st['temp']}°C", cx + cw - 16, cy + 12, g.f_sbold,
                    (255, 165, 130) if st["temp"] >= 65 else (180, 218, 250), align="right")

        # Left column: Hero CPU % + Per-Core live bars
        g.draw_text(f"{int(round(cpu_pct))}%", cx + 18, cy + 28, g.f_hero, (255, 255, 255))
        n_cores = min(4, len(cores))
        for ci in range(n_cores):
            cp = cores[ci]
            by = cy + 88 + ci * 17
            g.draw_text(f"C{ci}", cx + 18, by, g.f_micro, (185, 210, 235))
            g.fill_rect(cx + 40, by + 2, 118, 9, (255, 255, 255), 30)
            bar_col = (232, 80, 60) if cp >= 80 else ((240, 163, 10) if cp >= 55 else cpu_col)
            g.fill_rect(cx + 40, by + 2, max(2, int(118 * max(0.0, min(1.0, cp / 100.0)))), 9, bar_col)
            g.draw_text(f"{int(round(cp))}%", cx + 194, by, g.f_micro, (235, 245, 255), align="right")

        # Right column: Live Windows 8 Task Manager Scrolling Area Graph
        gx, gy, gw, gh = cx + 216, cy + 36, cw - 232, ch - 50
        g.fill_rect(gx, gy, gw, gh, (8, 18, 34), 170)
        # Subtle Task Manager gridlines
        for frac in (0.25, 0.5, 0.75):
            ly = gy + int(gh * frac)
            g.draw_line(gx, ly, gx + gw, ly, (27, 161, 226), 45)
        for vi in range(1, 6):
            lx = gx + int(gw * vi / 6.0)
            g.draw_line(lx, gy, lx, gy + gh, (27, 161, 226), 35)
        if len(hist) >= 2:
            step = gw / float(len(hist) - 1)
            pts = []
            for i, v in enumerate(hist):
                px = gx + int(i * step)
                py = gy + gh - 2 - int((gh - 4) * max(0.0, min(1.0, v / 100.0)))
                pts.append((px, py))
            # Translucent area fill columns under curve
            for i in range(len(pts) - 1):
                x1, y1 = pts[i]
                x2, y2 = pts[i + 1]
                mid_y = (y1 + y2) // 2
                g.fill_rect(x1, mid_y, max(1, x2 - x1), gy + gh - mid_y, cpu_col, 65)
            # Crisp bright cyan curve line
            for i in range(len(pts) - 1):
                g.draw_line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], (90, 215, 255), 255, thick=2)
        g.draw_rect(gx, gy, gw, gh, cpu_col, 150, thick=1)
        g.draw_text("100%", gx + 4, gy + 2, g.f_micro, (140, 195, 235))
        g.draw_text("0%", gx + 4, gy + gh - 13, g.f_micro, (140, 195, 235))

        # ---- BOTTOM 3 TELEMETRY CARDS (RAM, BATTERY, SD STORAGE) ----
        ram_pct = st["ram_used"] / max(1, st["ram_tot"])
        sd_used_pct = max(0.0, 1.0 - st["sd_free"] / max(0.1, st["sd_tot"]))
        cards = [
            ("MEMORY (RAM)", f"{st['ram_used']} MB", f"of {st['ram_tot']} MB ({int(ram_pct * 100)}%)", ram_pct, (0, 171, 169)),
            ("BATTERY", f"{st['batt']}%", f"CPU Temp: {st['temp']}°C", st["batt"] / 100.0, (0, 168, 84)),
            ("SD STORAGE", f"{st['sd_free']:.1f} GB", f"free of {st['sd_tot']:.1f} GB", sd_used_pct, (240, 163, 10)),
        ]
        for i, (lbl, big_v, sub_v, pct, col) in enumerate(cards):
            x, y, w, h = 24 + i * 201, 254, 190, 182
            g.fill_rect(x, y, w, h, (0, 0, 0), 80)
            g.fill_rect(x, y, 6, h, col)
            g.draw_text(lbl, x + 16, y + 14, g.f_sbold, (190, 210, 235))
            g.draw_text(big_v, x + 16, y + 44, g.f_title, (255, 255, 255))
            g.draw_text(sub_v, x + 16, y + 86, g.f_small, (195, 215, 238))
            g.fill_rect(x + 16, y + 132, w - 32, 14, (255, 255, 255), 36)
            g.fill_rect(x + 16, y + 132, max(4, int((w - 32) * max(0.0, min(1.0, pct)))), 14, col)

        g.draw_text(
            f"Load: {st.get('load1', 0.0):.2f}   •   Anbernic Apps: {len(self.shell.anbernic_apps)}   •   Live Tiles: {len(self.shell.tiles)}   •   [B] Back",
            SCREEN_W // 2, SCREEN_H - 18, g.f_small, (205, 220, 240), align="center_both",
        )


# ---------------------------------------------------------------------------
# 7. METRO SETTINGS / PERSONALIZE (Themes + Custom Background Path Picker!)
# ---------------------------------------------------------------------------
BG_IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".webp", ".gif")


