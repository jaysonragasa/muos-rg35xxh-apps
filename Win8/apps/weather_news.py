#!/usr/bin/env python3
"""Windows 8 Metro Weather (Open-Meteo API) & News (Live RSS) Apps."""

from apps.base import BaseMetroApp, MetroAppRegistry, draw_metro_header
from feeds import PRESET_CITIES
from metro_gfx import SCREEN_W, SCREEN_H


@MetroAppRegistry.register
class MetroWeatherApp(BaseMetroApp):
    app_id = "weather"

    def __init__(self, shell):
        self.shell = shell
        self.city_panel = False
        self.sel_city = 0
        self.hits = []

    def on_open(self):
        self.city_panel = False
        self.shell.weather.refresh_async()

    def on_dpad(self, dx, dy):
        if self.city_panel:
            self.sel_city = (self.sel_city + (dy or dx)) % len(PRESET_CITIES)

    def on_button(self, btn):
        if btn == "A" and self.city_panel:
            c, lat, lon, co = PRESET_CITIES[self.sel_city]
            self.shell.weather.set_city(c, lat, lon, co)
            self.shell.save_state()
            self.city_panel = False
            self.shell.show_toast(f"Fetching Open-Meteo for {c}...")
        elif btn == "Y":
            self.shell.weather.refresh_async()
            self.shell.show_toast("Refreshing Open-Meteo weather...")
        elif btn == "X":
            self.city_panel = not self.city_panel
        elif btn == "B":
            if self.city_panel:
                self.city_panel = False
            else:
                self.shell.close_app()

    def on_click(self, mx, my):
        for x1, y1, x2, y2, kind, val in reversed(self.hits):
            if x1 <= mx < x2 and y1 <= my < y2:
                if kind == "back":
                    self.shell.close_app()
                elif kind == "hdr_btn":
                    if val == "refresh":
                        self.shell.weather.refresh_async()
                        self.shell.show_toast("Refreshing Open-Meteo...")
                    elif val == "cities":
                        self.city_panel = not self.city_panel
                elif kind == "city":
                    c, lat, lon, co = PRESET_CITIES[val]
                    self.shell.weather.set_city(c, lat, lon, co)
                    self.shell.save_state()
                    self.city_panel = False
                    self.shell.show_toast(f"Weather: {c}")
                return

    def render(self, g, anim_t: float):
        self.hits = []
        w = self.shell.weather.snapshot()
        # Dynamic Metro sky gradient based on weather condition & day/night
        if not w["is_day"]:
            top_c, bot_c = (12, 22, 54), (24, 48, 94)
        elif w["icon"] in ("rain", "storm"):
            top_c, bot_c = (24, 46, 72), (42, 74, 102)
        elif w["icon"] == "cloud":
            top_c, bot_c = (38, 76, 114), (66, 112, 148)
        else:
            top_c, bot_c = (0, 104, 178), (22, 152, 218)

        g.fill_vgrad(0, 0, SCREEN_W, SCREEN_H, top_c, bot_c, steps=22)
        draw_metro_header(
            g, f"{w['city']}", top_c, self.hits,
            right_btns=[("cities", "Cities"), ("refresh", "Sync..." if w["loading"] else "Refresh")],
        )

        # Country + Open-Meteo badge
        sub = f"{w['country']}  •  Open-Meteo {'Live' if w['live'] else 'Cached'}"
        g.draw_text(sub, 56, 48, g.f_small, (215, 236, 255))

        # Hero Current Temperature + Animated Weather Icon
        g.draw_weather_icon(w["icon"], 96, 128, 72, anim_t)
        g.draw_text(f"{w['temp']}°C", 156, 94, g.f_hero, (255, 255, 255))
        g.draw_text(w["cond"], 160, 148, g.f_h1, (235, 245, 255))

        # Current Details Card (right side of hero)
        dx, dy = 384, 88
        g.fill_rect(dx, dy, 238, 86, (0, 0, 0), 58)
        g.draw_text(f"Feels Like:   {w['feels']}°C", dx + 14, dy + 10, g.f_body, (255, 255, 255))
        g.draw_text(f"Humidity:     {w['humidity']}%", dx + 14, dy + 34, g.f_body, (255, 255, 255))
        g.draw_text(f"Wind Speed:   {w['wind']} km/h", dx + 14, dy + 58, g.f_body, (255, 255, 255))

        # Hourly Temperature Strip
        g.draw_text("HOURLY FORECAST", 18, 190, g.f_sbold, (210, 235, 255))
        hourly = w.get("hourly") or []
        if hourly:
            cw = (SCREEN_W - 36 - (len(hourly) - 1) * 5) // max(1, len(hourly))
            for i, (hh, ht, hic) in enumerate(hourly[:8]):
                hx = 18 + i * (cw + 5)
                g.fill_rect(hx, 208, cw, 78, (0, 0, 0), 52)
                g.draw_text(hh, hx + cw // 2, 214, g.f_micro, (210, 230, 255), align="center")
                g.draw_weather_icon(hic, hx + cw // 2, 244, 24, anim_t)
                g.draw_text(f"{ht}°", hx + cw // 2, 266, g.f_bold, (255, 255, 255), align="center")

        # 5-Day Forecast Metro Cards
        g.draw_text("5-DAY FORECAST", 18, 300, g.f_sbold, (210, 235, 255))
        daily = w.get("daily") or []
        if daily:
            dw = (SCREEN_W - 36 - 4 * 6) // 5
            for i, (dlbl, tmax, tmin, dic, rp, dc) in enumerate(daily[:5]):
                fx = 18 + i * (dw + 6)
                g.fill_rect(fx, 318, dw, 128, (0, 0, 0), 62)
                if i == 0:
                    g.draw_rect(fx, 318, dw, 128, (255, 255, 255), 130)
                g.draw_text(dlbl, fx + dw // 2, 325, g.f_bold, (255, 255, 255), align="center")
                g.draw_weather_icon(dic, fx + dw // 2, 362, 32, anim_t)
                g.draw_text(f"{tmax}° / {tmin}°", fx + dw // 2, 392, g.f_bold, (255, 255, 255), align="center")
                g.draw_text(f"Rain {rp}%", fx + dw // 2, 410, g.f_micro, (160, 224, 255), align="center")
                g.draw_text(dc, fx + dw // 2, 426, g.f_micro, (220, 232, 245), align="center", max_w=dw - 8)

        g.draw_text("[X] Change City   [Y] Refresh Open-Meteo   [B] Back to Start",
                    SCREEN_W // 2, SCREEN_H - 14, g.f_small, (220, 238, 255), align="center_both")

        # City Picker Drawer Overlay
        if self.city_panel:
            g.fill_rect(0, 0, SCREEN_W, SCREEN_H, (0, 0, 0), 145)
            pw, ph = 340, 320
            px, py = (SCREEN_W - pw) // 2, (SCREEN_H - ph) // 2
            g.fill_rect(px, py, pw, ph, (18, 42, 74))
            g.draw_rect(px, py, pw, ph, (255, 255, 255), 180, thick=2)
            g.draw_text("Select City (Open-Meteo)", px + 16, py + 12, g.f_h2, (255, 255, 255))
            for i, (cn, _, _, co) in enumerate(PRESET_CITIES):
                ry = py + 44 + i * 32
                sel = (i == self.sel_city)
                g.fill_rect(px + 12, ry, pw - 24, 28, (27, 161, 226) if sel else (28, 56, 94))
                g.draw_text(f"{cn}, {co}", px + 22, ry + 7, g.f_bold if sel else g.f_body, (255, 255, 255))
                self.hits.append((px + 12, ry, px + pw - 12, ry + 28, "city", i))


# ---------------------------------------------------------------------------
# 2. METRO NEWS APP (Live RSS — No Mail!)
# ---------------------------------------------------------------------------
NEWS_CATS = ["All", "Top Stories", "Tech", "Science", "Gaming"]
CAT_COLS = {
    "Top Stories": (186, 20, 26),
    "Tech":        (0, 130, 153),
    "Science":     (46, 138, 60),
    "Gaming":      (124, 42, 168),
}


@MetroAppRegistry.register
class MetroNewsApp(BaseMetroApp):
    app_id = "news"

    def __init__(self, shell):
        self.shell = shell
        self.cat_idx = 0
        self.sel_idx = 0
        self.scroll = 0
        self.reading = None
        self.hits = []

    def on_open(self):
        self.reading = None
        self.shell.news.refresh_async()

    def _articles(self):
        return self.shell.news.snapshot(NEWS_CATS[self.cat_idx])

    def on_dpad(self, dx, dy):
        arts = self._articles()
        if self.reading is not None:
            if dx != 0 and arts:
                self.sel_idx = (self.sel_idx + dx) % len(arts)
                self.reading = arts[self.sel_idx]
            return
        if not arts:
            return
        if dy != 0:
            self.sel_idx = max(0, min(len(arts) - 1, self.sel_idx + dy * 2))
        elif dx != 0:
            self.sel_idx = max(0, min(len(arts) - 1, self.sel_idx + dx))

    def on_button(self, btn):
        arts = self._articles()
        if btn == "B":
            if self.reading is not None:
                self.reading = None
            else:
                self.shell.close_app()
        elif btn == "A" and arts and self.reading is None:
            self.reading = arts[self.sel_idx]
        elif btn in ("L1", "R1"):
            self.reading = None
            self.cat_idx = (self.cat_idx + (1 if btn == "R1" else -1)) % len(NEWS_CATS)
            self.sel_idx = 0
            self.scroll = 0
        elif btn == "Y":
            self.shell.news.refresh_async()
            self.shell.show_toast("Refreshing Live News RSS...")

    def on_click(self, mx, my):
        for x1, y1, x2, y2, kind, val in reversed(self.hits):
            if x1 <= mx < x2 and y1 <= my < y2:
                if kind == "back":
                    if self.reading is not None:
                        self.reading = None
                    else:
                        self.shell.close_app()
                elif kind == "hdr_btn" and val == "refresh":
                    self.shell.news.refresh_async()
                    self.shell.show_toast("Refreshing Live News...")
                elif kind == "cat":
                    self.cat_idx = val
                    self.sel_idx = 0
                    self.scroll = 0
                    self.reading = None
                elif kind == "card":
                    arts = self._articles()
                    if 0 <= val < len(arts):
                        self.sel_idx = val
                        self.reading = arts[val]
                elif kind == "close_read":
                    self.reading = None
                return

    def render(self, g, anim_t: float):
        self.hits = []
        g.fill_vgrad(0, 0, SCREEN_W, SCREEN_H, (26, 12, 16), (52, 18, 24), steps=16)
        draw_metro_header(
            g, "News", (162, 0, 37), self.hits,
            right_btns=[("refresh", "Sync..." if self.shell.news.loading else "Refresh")],
        )

        # Category Tabs
        tx = 54
        for i, cat in enumerate(NEWS_CATS):
            act = (i == self.cat_idx)
            tw, _ = g.measure_text(cat, g.f_bold)
            g.draw_text(cat, tx, 50, g.f_bold if act else g.f_body,
                        (255, 255, 255) if act else (195, 165, 175))
            if act:
                g.fill_rect(tx, 68, tw, 3, (255, 110, 120))
            self.hits.append((tx - 4, 46, tx + tw + 6, 72, "cat", i))
            tx += tw + 18

        arts = self._articles()
        if self.reading is not None:
            # Full-Screen Metro Article Reader
            a = self.reading
            ccol = CAT_COLS.get(a["category"], (186, 20, 26))
            g.fill_rect(24, 84, SCREEN_W - 48, 356, (20, 22, 28), 235)
            g.fill_rect(24, 84, SCREEN_W - 48, 6, ccol)
            g.draw_text(f"{a['category'].upper()}   •   {a['source']}   •   {a['pub']}", 40, 102, g.f_sbold, (255, 150, 160))
            tlines = g.wrap_text(a["title"], g.f_h1, SCREEN_W - 84, max_lines=3)
            ty = 124
            for ln in tlines:
                g.draw_text(ln, 40, ty, g.f_h1, (255, 255, 255))
                ty += 25
            g.fill_rect(40, ty + 6, SCREEN_W - 84, 1, (80, 84, 96))
            blines = g.wrap_text(a["summary"], g.f_body, SCREEN_W - 84, max_lines=9)
            by = ty + 18
            for ln in blines:
                g.draw_text(ln, 40, by, g.f_body, (226, 230, 238))
                by += 20
            g.fill_rect(SCREEN_W - 134, 404, 96, 26, ccol)
            g.draw_text("Back to List", SCREEN_W - 86, 417, g.f_sbold, (255, 255, 255), align="center_both")
            self.hits.append((SCREEN_W - 134, 404, SCREEN_W - 38, 430, "close_read", None))
        else:
            # 2x3 Metro News Magazine Grid
            cols, vis_rows = 2, 3
            if self.sel_idx // cols < self.scroll:
                self.scroll = self.sel_idx // cols
            elif self.sel_idx // cols >= self.scroll + vis_rows:
                self.scroll = self.sel_idx // cols - vis_rows + 1
            cw, ch = 294, 114
            for r in range(vis_rows):
                for c in range(cols):
                    idx = (self.scroll + r) * cols + c
                    if idx >= len(arts):
                        break
                    a = arts[idx]
                    x = 20 + c * (cw + 12)
                    y = 82 + r * (ch + 10)
                    sel = (idx == self.sel_idx)
                    ccol = CAT_COLS.get(a["category"], (186, 20, 26))
                    g.fill_rect(x, y, cw, ch, (34, 24, 30) if not sel else (54, 32, 42))
                    g.fill_rect(x, y, 6, ch, ccol)
                    if sel:
                        g.draw_rect(x, y, cw, ch, (255, 255, 255), 235, thick=2)
                    g.draw_text(f"{a['category'].upper()} • {a['source']}", x + 14, y + 8, g.f_micro, (255, 168, 178))
                    for li, ln in enumerate(g.wrap_text(a["title"], g.f_bold, cw - 24, max_lines=3)):
                        g.draw_text(ln, x + 14, y + 24 + li * 17, g.f_bold, (255, 255, 255))
                    g.draw_text(a["summary"], x + 14, y + 88, g.f_micro, (198, 192, 200), max_w=cw - 24)
                    self.hits.append((x, y, x + cw, y + ch, "card", idx))

        g.draw_text("[L1/R1] Category   [A] Read Story   [Y] Refresh   [B] Back",
                    SCREEN_W // 2, SCREEN_H - 14, g.f_small, (225, 205, 210), align="center_both")


# ---------------------------------------------------------------------------
# 3. METRO PHOTOS APP
# ---------------------------------------------------------------------------
