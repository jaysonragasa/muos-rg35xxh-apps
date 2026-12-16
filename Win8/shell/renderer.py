#!/usr/bin/env python3
"""Start Screen, Live Tile Faces, Bottom App Bar, Right Charms Bar, and Zoom-Flip Transition Renderer."""

import math
import os
import time

from metro_gfx import (
    SCREEN_H,
    SCREEN_W,
    clamp01,
    ease_in_out_cubic,
    ease_out_quint,
    lerp,
    shade,
)


class ShellRendererMixin:
    """Single-responsibility renderer for Windows 8 Start Screen, Live Tiles, Charms, and transitions."""

    def _draw_tile_face(self, g, t: dict, face: int, x: int, y: int, w: int, h: int, alpha: int = 255):
        aid = t["app_id"]
        sz = t["size"]
        col = tuple(t["color"])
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

        # ---- LIVE MUBOX GAMES TILE ----
        if aid == "games":
            st = self.sys_stats
            if face == 0:
                g.draw_metro_icon("games", x + w // 2, y + h // 2 - 10, 38 if min(w, h) >= 90 else 28, self.anim_t, alpha)
                g.draw_text("MuBox Games", x + 10, y + h - 20, g.f_sbold, (255, 255, 255), alpha=alpha)
            else:
                g.draw_text("MUBOX GAMES", x + 10, y + 10, g.f_micro, (195, 245, 205), alpha=alpha)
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

        # ---- ANBERNIC APPS & STANDARD METRO TILES ----
        if face == 1 and t.get("subtitle"):
            g.draw_text(t["name"], x + 10, y + 10, g.f_bold, (255, 255, 255), max_w=w - 20, alpha=alpha)
            for li, ln in enumerate(g.wrap_text(t["subtitle"], g.f_small, w - 20, max_lines=3 if h < 140 else 6)):
                g.draw_text(ln, x + 10, y + 30 + li * 15, g.f_small, (235, 245, 255), alpha=alpha)
            g.draw_text("Anbernic App", x + 10, y + h - 18, g.f_micro, (220, 235, 255), alpha=alpha)
        else:
            g.draw_metro_icon(t["icon"], x + w // 2, y + h // 2 - 8, 38 if min(w, h) >= 90 else 28, self.anim_t, alpha)
            g.draw_text(t["name"], x + 10, y + h - 20, g.f_sbold, (255, 255, 255), max_w=w - 18, alpha=alpha)

    def _draw_single_tile(self, g, idx: int, t: dict, is_dragged: bool = False):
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

        if t["l_anim"] > 0.0 and t["size"] != "small":
            ep = ease_in_out_cubic(t["l_anim"])
            if t["live_style"] == "slide_up":
                g.set_clip((x, y, w, h))
                off = int(ep * h)
                self._draw_tile_face(g, t, t["face"], x, y - off, w, h, alpha)
                self._draw_tile_face(g, t, t["next_face"], x, y + h - off, w, h, alpha)
                g.set_clip(None)
            else:
                c = math.cos(ep * math.pi)
                fh = max(2, int(abs(c) * h))
                fy = y + (h - fh) // 2
                face_show = t["face"] if ep < 0.5 else t["next_face"]
                g.set_clip((x, fy, w, fh))
                self._draw_tile_face(g, t, face_show, x, y, w, h, alpha)
                dark_a = int((1.0 - abs(c)) * 115)
                if dark_a > 4:
                    g.fill_rect(x, fy, w, fh, (0, 0, 0), dark_a)
                g.set_clip(None)
        else:
            g.set_clip((x, y, w, h))
            self._draw_tile_face(g, t, t["face"], x, y, w, h, alpha)
            g.set_clip(None)

        hov = (
            self.mouse_active and self.drag_idx == -1
            and x <= self.mx < x + w and y <= self.my < y + h
            and not self.appbar_open and not self.charms_open
        )
        if is_dragged or idx == self.sel_idx or (self.appbar_open and idx == self.appbar_tile_idx):
            g.draw_rect(x - 2, y - 2, w + 4, h + 4, (255, 255, 255), alpha, thick=2)
        elif hov:
            g.draw_rect(x - 1, y - 1, w + 2, h + 2, (255, 255, 255), int(185 * alpha / 255), thick=2)

    def draw_start_screen(self, g):
        g.draw_start_bg(self.theme_idx, self.scroll_x, self.anim_t, self.bg_image_path)
        self.header_hits = []

        g.draw_text("Start", 34, 24, g.f_title, (255, 255, 255))

        now_s = time.strftime("%H:%M")
        g.draw_text("Anbernic", SCREEN_W - 64, 24, g.f_body, (255, 255, 255), align="right")
        g.draw_text(f"{now_s}  •  {self.sys_stats['batt']}%", SCREEN_W - 64, 42, g.f_small, (210, 232, 255), align="right")
        g.fill_rect(SCREEN_W - 54, 24, 34, 34, (255, 255, 255), 38)
        g.draw_metro_icon("settings", SCREEN_W - 37, 41, 20, self.anim_t)
        self.header_hits.append((SCREEN_W - 150, 18, SCREEN_W - 14, 62, "charms"))

        g.draw_circle(124, 42, 12, (255, 255, 255), 185)
        g.draw_text("v", 124, 42, g.f_sbold, (255, 255, 255), align="center_both")
        g.draw_text("All Apps", 142, 35, g.f_small, (220, 235, 255))
        self.header_hits.append((108, 26, 204, 58, "allapps"))

        for gn, gx, gw, gcol, gcnt in self.group_headers:
            ex_off = 0.0
            ga = 245
            if self.entrance_t > 0.0:
                delay = min(0.45, gcol * 0.038)
                p = clamp01((self.entrance_t - delay) / 0.42)
                ex_off = (1.0 - ease_out_quint(p)) * 180.0
                ga = int(245 * clamp01(p * 1.4))
            hx = int(gx - self.scroll_x + ex_off)
            if hx + gw >= -20 and hx <= SCREEN_W + 20:
                accent = (27, 161, 226) if gn == "Essentials" else (0, 210, 195)
                g.fill_rect(hx, 71, 4, 16, accent, ga)
                g.draw_text(f"{gn}  ({gcnt})", hx + 10, 70, g.f_bold, (248, 252, 255), alpha=ga)
                g.fill_rect(hx, 90, int(max(90, gw)), 2, accent, min(140, ga))

        for idx, t in enumerate(self.tiles):
            if idx != self.drag_idx:
                self._draw_single_tile(g, idx, t, is_dragged=False)
        if 0 <= self.drag_idx < len(self.tiles):
            self._draw_single_tile(g, self.drag_idx, self.tiles[self.drag_idx], is_dragged=True)

        if self.max_scroll_x > 1.0:
            tr_w = SCREEN_W - 68
            g.fill_rect(34, 418, tr_w, 4, (255, 255, 255), 40)
            thumb_w = max(48, int(tr_w * SCREEN_W / (SCREEN_W + self.max_scroll_x)))
            thumb_x = 34 + int((tr_w - thumb_w) * (self.scroll_x / self.max_scroll_x))
            g.fill_rect(thumb_x, 418, thumb_w, 4, (255, 255, 255), 185)

        if self.appbar_anim < 0.15:
            g.draw_text("[A] Open  [A+Stick] Drag Tile  [Y/X] Resize  [R1] Charms  [SEL] All Apps  [B+Stick] Slow",
                        SCREEN_W // 2, SCREEN_H - 16, g.f_small, (225, 235, 255), align="center_both", alpha=210)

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
            ("games",    "MuBox",    "games"),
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
