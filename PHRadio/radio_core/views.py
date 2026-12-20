#!/usr/bin/env python3
"""PH Radio UI Views: Browser, Mini-Player, Full Player, Cover-Flow, Live Visualizers & Modals."""

import ctypes
import hashlib
import math
import re
import time

from radio_core.constants import *  # noqa: F401,F403
from radio_core.feeds import fmt_time
from radio_core.sdl_gfx import sdl, gfx, SDL_Rect, get_battery_percent


class RadioViewsMixin:
    """All SDL2 views including Cover-Flow perspective cards & Winamp/Bar/Sine visualizers."""

    def draw_header(self, snap: dict):
        self.fill_rect(0, 0, SCREEN_W, 38, C_HEADER)
        self.fill_rect(0, 37, SCREEN_W, 1, C_BORDER)

        # Pulsing ON AIR dot
        state = snap["state"]
        pulse = 0.55 + 0.45 * math.sin((time.time() - self.t_start) * 5.0)
        if state == "playing":
            self.fill_circle(18, 19, 7, C_RED, int(90 * pulse))
            self.fill_circle(18, 19, 4, C_RED, 255)
        elif state in ("connecting", "buffering"):
            self.fill_circle(18, 19, 5, C_AMBER, int(255 * pulse))
        else:
            self.fill_circle(18, 19, 4, C_TEXT_DIM, 255)

        # Brand title with PH accent
        self.draw_text("PH", 30, 10, self.font_brand, C_GOLD)
        self.draw_text("RADIO", 58, 10, self.font_brand, C_TEXT)

        # Live badge or catalog count
        if state == "playing":
            self.fill_rrect(122, 10, 44, 18, 5, (190, 32, 52))
            self.draw_text("LIVE", 144, 19, self.font_sbold, C_TEXT, align="center_both")
        else:
            cnt = f"{len(self.stations)} STN"
            self.fill_rrect(122, 10, 56, 18, 5, C_SURFACE_ALT)
            self.draw_text(cnt, 150, 19, self.font_sbold, C_TEXT_SUB, align="center_both")

        # Right telemetry: Sleep timer, Volume, Battery, Clock
        rx = SCREEN_W - 12
        clock_str = time.strftime("%H:%M")
        cw = self.draw_text(clock_str, rx, 12, self.font_bold, C_TEXT, align="right")
        rx -= cw + 12

        # Battery pill
        if self.battery_pct >= 0:
            bat_col = C_GREEN if self.battery_pct > 25 else (C_AMBER if self.battery_pct > 12 else C_RED)
            bat_str = f"{self.battery_pct}%"
            bw = self.draw_text(bat_str, rx, 12, self.font_small, bat_col, align="right")
            # Mini battery icon
            bx = rx - bw - 20
            self.draw_rect(bx, 13, 15, 10, bat_col)
            self.fill_rect(bx + 15, 16, 2, 4, bat_col)
            fill_w = max(1, int(11 * self.battery_pct / 100))
            self.fill_rect(bx + 2, 15, fill_w, 6, bat_col)
            rx = bx - 12

        # Volume readout
        if self.volume_pct >= 0:
            vcol = C_CYAN if time.time() < self.vol_toast_until else C_TEXT_SUB
            vstr = f"VOL {self.volume_pct}%"
            vw = self.draw_text(vstr, rx, 12, self.font_small, vcol, align="right")
            rx -= vw + 12

        # Sleep timer badge
        if self.sleep_deadline > 0:
            rem = max(1, int(math.ceil((self.sleep_deadline - time.time()) / 60.0)))
            self.fill_rrect(rx - 54, 10, 54, 18, 5, (55, 42, 95))
            self.draw_text(f"ZZZ {rem}m", rx - 27, 19, self.font_sbold, C_GOLD, align="center_both")

    def draw_tabs_bar(self):
        y = 42
        if self.search_query:
            self.fill_rrect(10, y, SCREEN_W - 20, 28, 7, (24, 48, 82))
            self.draw_rrect(10, y, SCREEN_W - 20, 28, 7, C_CYAN, 200)
            self.draw_text(
                f"SEARCH: \"{self.search_query}\"  ({len(self.list_items)} stations)",
                20, y + 7, self.font_bold, C_GOLD, max_w=460,
            )
            self.draw_text("[B] Clear", SCREEN_W - 20, y + 8, self.font_sbold, C_CYAN, align="right")
            return

        if self.sub_filter:
            ftype, fval = self.sub_filter
            self.fill_rrect(10, y, SCREEN_W - 20, 28, 7, (26, 38, 66))
            self.draw_rrect(10, y, SCREEN_W - 20, 28, 7, C_GOLD, 190)
            if ftype == "podcast":
                cnt = sum(1 for x in self.list_items if not x.get("_is_load_more"))
                label = f"PODCAST: {fval.get('title', '')}  ({cnt} eps)"
            elif ftype == "song_stations":
                label = f"PLAYED ON: {fval.get('title', '')} — {fval.get('artist', '')}"
            else:
                label = f"{ftype.upper()}: {fval}  ({len(self.list_items)})"
            self.draw_text(label, 20, y + 7, self.font_bold, C_TEXT, max_w=510)
            self.draw_text("[B] Back", SCREEN_W - 20, y + 8, self.font_sbold, C_GOLD, align="right")
            return

        # Standard 8-tab bar with L1 / R1 badges
        self.fill_rrect(10, y + 3, 22, 22, 5, C_SURFACE_ALT)
        self.draw_text("L1", 21, y + 14, self.font_sbold, C_TEXT_SUB, align="center_both")
        self.fill_rrect(SCREEN_W - 32, y + 3, 22, 22, 5, C_SURFACE_ALT)
        self.draw_text("R1", SCREEN_W - 21, y + 14, self.font_sbold, C_TEXT_SUB, align="center_both")

        bar_x = 36
        bar_w = SCREEN_W - 72
        slot_w = bar_w // len(TABS)
        for i, name in enumerate(TABS):
            tx = bar_x + i * slot_w
            active = (i == self.tab_idx)
            if active:
                self.fill_rrect(tx + 1, y + 1, slot_w - 2, 26, 6, C_BLUE)
                self.draw_rrect(tx + 1, y + 1, slot_w - 2, 26, 6, C_CYAN, 220)
                col = C_TEXT
            else:
                self.fill_rrect(tx + 1, y + 2, slot_w - 2, 24, 5, C_SURFACE)
                col = C_TEXT_SUB
            label = f"FAV({len(self.favorites)})" if name == "FAV" and self.favorites and len(self.favorites) < 100 else name
            self.draw_text(label, tx + slot_w // 2, y + 14, self.font_sbold, col, align="center_both")

    def draw_all_sort_bar(self):
        if not self._is_all_tab_active():
            return
        y = 74
        h = 24
        self.fill_rrect(10, y, SCREEN_W - 20, h, 6, (17, 25, 42))
        self.draw_rrect(10, y, SCREEN_W - 20, h, 6, C_BORDER, 130)

        sort_lbl = SORT_MODES[self.sort_idx][1]
        group_lbl = GROUP_MODES[self.group_idx][1]
        sort_active = (self.sort_idx != 0)
        group_active = (self.group_idx != 0)

        # Left pill: Sort (D-Pad Left)
        sx = 15
        self.fill_rrect(sx, y + 3, 210, 18, 4, (24, 48, 82) if sort_active else C_SURFACE_ALT)
        if sort_active:
            self.draw_rrect(sx, y + 3, 210, 18, 4, C_CYAN, 170)
        self.draw_text("<", sx + 8, y + 12, self.font_sbold, C_GOLD, align="center_both")
        self.draw_text("SORT:", sx + 18, y + 5, self.font_sbold, C_TEXT_SUB)
        self.draw_text(sort_lbl, sx + 60, y + 5, self.font_sbold, C_GOLD if sort_active else C_TEXT, max_w=144)

        # Middle pill: Group (D-Pad Right)
        gx = 233
        self.fill_rrect(gx, y + 3, 206, 18, 4, (44, 38, 78) if group_active else C_SURFACE_ALT)
        if group_active:
            self.draw_rrect(gx, y + 3, 206, 18, 4, C_GOLD, 180)
        self.draw_text("GROUP:", gx + 8, y + 5, self.font_sbold, C_TEXT_SUB)
        self.draw_text(group_lbl, gx + 58, y + 5, self.font_sbold, C_GOLD if group_active else C_TEXT, max_w=132)
        self.draw_text(">", gx + 196, y + 12, self.font_sbold, C_GOLD, align="center_both")

        # Right contextual hint
        if group_active:
            hint = "L2/R2: Jump Grp"
            hcol = C_CYAN
        else:
            hint = "L/R: Sort / Group"
            hcol = C_TEXT_DIM
        self.draw_text(hint, SCREEN_W - 18, y + 5, self.font_small, hcol, align="right")

    def draw_mini_eq(self, x: int, y: int, w: int, h: int, color, playing: bool):
        bars = 4
        gap = 2
        bw = (w - gap * (bars - 1)) // bars
        for i in range(bars):
            frac = self.eq_bars[i * 3 + 2] if playing else 0.15
            bh = max(3, int(h * frac))
            self.fill_rect(x + i * (bw + gap), y + h - bh, bw, bh, color)

    def draw_browser_list(self, snap: dict):
        top_y, list_h = self._list_geometry()
        n = len(self.list_items)
        playing_id = snap["station"]["id"] if snap["station"] else None
        is_playing = snap["state"] == "playing"

        if n == 0:
            self.fill_rrect(30, 160, SCREEN_W - 60, 110, 12, C_SURFACE)
            self.draw_rrect(30, 160, SCREEN_W - 60, 110, 12, C_BORDER)
            if self.sub_filter and self.sub_filter[0] == "podcast":
                pid = self.sub_filter[1]["id"]
                with self.pod_episodes_lock:
                    ent = self.pod_episodes_cache.get(pid)
                if ent and ent.get("loading"):
                    msg = "Loading episodes from onlineradio.ph..."
                    sub = "Fetching latest episodes over Wi-Fi"
                elif ent and ent.get("error"):
                    msg = "Could not load episodes"
                    sub = ent["error"][:62]
                else:
                    msg = "No episodes found for this podcast"
                    sub = "Press B to go back to Podcasts"
            elif self.sub_filter and self.sub_filter[0] == "song_stations":
                msg = "No matching live stations found"
                sub = "Press B to return to Top 40"
            elif TABS[self.tab_idx] == "FAV":
                msg = "No favorite stations yet"
                sub = "Press Y on any station to add it to Favorites"
            elif TABS[self.tab_idx] == "RECENT":
                msg = "No recently played stations"
                sub = "Play any station to see it here"
            else:
                msg = "No matching items found"
                sub = "Press B to clear filter or X to search again"
            self.draw_text(msg, SCREEN_W // 2, 198, self.font_title, C_TEXT, align="center")
            self.draw_text(sub, SCREEN_W // 2, 226, self.font_body, C_TEXT_SUB, align="center")
            return

        cur_y = top_y
        rendered_count = 0
        idx = self.scroll_idx
        while idx < n:
            item = self.list_items[idx]
            row_h = self._item_height(item)
            if cur_y + row_h > top_y + list_h + 2:
                break
            ry = cur_y
            sel = (idx == self.sel_idx)

            if self.list_mode == "categories":
                bg = C_CARD_SEL if sel else C_SURFACE
                self.fill_rrect(10, ry + 2, SCREEN_W - 28, row_h - 5, 8, bg)
                if sel:
                    self.fill_rect(11, ry + 8, 4, row_h - 17, C_GOLD)
                    self.draw_rrect(10, ry + 2, SCREEN_W - 28, row_h - 5, 8, C_CYAN, 220)
                else:
                    self.draw_rrect(10, ry + 2, SCREEN_W - 28, row_h - 5, 8, C_BORDER, 90)
                self.draw_text(item["name"], 26, ry + 12, self.font_title, C_TEXT if sel else C_TEXT_SUB, max_w=460)
                cstr = f"{item['count']} stations"
                self.fill_rrect(SCREEN_W - 122, ry + 9, 94, 22, 6, C_BLUE if sel else C_SURFACE_ALT)
                self.draw_text(cstr, SCREEN_W - 75, ry + 20, self.font_sbold, C_TEXT if sel else C_TEXT_SUB, align="center_both")

            elif item.get("_is_header"):
                # Inline collapsible group header banner
                collapsed = item.get("collapsed", False)
                bg = (36, 46, 78) if sel else (20, 30, 52)
                self.fill_rrect(10, ry + 2, SCREEN_W - 28, row_h - 4, 6, bg)
                if sel:
                    self.fill_rect(11, ry + 6, 4, row_h - 12, C_GOLD)
                    self.draw_rrect(10, ry + 2, SCREEN_W - 28, row_h - 4, 6, C_GOLD, 220)
                else:
                    self.fill_rect(11, ry + 6, 3, row_h - 12, C_CYAN)
                    self.draw_rrect(10, ry + 2, SCREEN_W - 28, row_h - 4, 6, C_BORDER, 130)

                # Expand/Collapse indicator badge
                badge = "+" if collapsed else "-"
                self.fill_rrect(21, ry + 7, 16, 16, 3, C_GOLD if sel else C_SURFACE_ALT)
                self.draw_text(badge, 29, ry + 15, self.font_sbold, (12, 16, 28) if sel else C_CYAN, align="center_both")

                # Group title
                gname = item["name"].upper()
                self.draw_text(gname, 44, ry + 8, self.font_bold, C_GOLD if sel else C_CYAN, max_w=385)

                # Station count + optional action hint
                cnt_str = f"{item['count']} stn"
                if sel:
                    act_str = "[A] Expand" if collapsed else "[A] Collapse"
                    self.draw_text(act_str, SCREEN_W - 94, ry + 8, self.font_small, C_TEXT_SUB, align="right")
                self.fill_rrect(SCREEN_W - 82, ry + 6, 56, 18, 5, C_BLUE if sel else C_SURFACE_ALT)
                self.draw_text(cnt_str, SCREEN_W - 54, ry + 15, self.font_sbold, C_TEXT if sel else C_TEXT_SUB, align="center_both")

            elif item.get("_is_load_more"):
                bg = C_CARD_SEL if sel else (22, 34, 58)
                self.fill_rrect(10, ry + 6, SCREEN_W - 28, row_h - 12, 8, bg)
                self.draw_rrect(10, ry + 6, SCREEN_W - 28, row_h - 12, 8, C_GOLD if sel else C_CYAN, 200)
                self.draw_text(item["title"], SCREEN_W // 2, ry + row_h // 2, self.font_bold,
                               C_GOLD if sel else C_CYAN, align="center_both")

            else:
                st = item
                kind = st.get("kind", "radio")
                active_play = (st["id"] == playing_id)
                compact = (row_h <= 56)

                bg = C_CARD_SEL if sel else (C_CARD_PLAY if active_play else C_SURFACE)
                self.fill_rrect(10, ry + 2, SCREEN_W - 28, row_h - 4, 9, bg)
                if sel:
                    self.fill_rect(11, ry + 8, 4, row_h - 16, C_GOLD if active_play else C_CYAN)
                    self.draw_rrect(10, ry + 2, SCREEN_W - 28, row_h - 4, 9, C_BORDER_SEL, 230)
                elif active_play:
                    self.fill_rect(11, ry + 8, 4, row_h - 16, C_GREEN)
                    self.draw_rrect(10, ry + 2, SCREEN_W - 28, row_h - 4, 9, C_GREEN, 140)
                else:
                    self.draw_rrect(10, ry + 2, SCREEN_W - 28, row_h - 4, 9, C_BORDER, 70)

                # Logo (or Rank + Album Art for Top 40)
                logo_sz = 42 if compact else 45
                logo_y = ry + (row_h - logo_sz) // 2
                if kind == "song":
                    self.draw_text(f"#{st.get('rank', idx + 1)}", 32, ry + row_h // 2, self.font_title,
                                   C_GOLD if st.get("rank", 99) <= 3 else C_TEXT_SUB, align="center_both")
                    self.draw_station_logo(st, 50, logo_y, logo_sz)
                    tx = 104
                else:
                    self.draw_station_logo(st, 20, logo_y, logo_sz)
                    tx = 72 if compact else 74

                # Title
                title_y = ry + (7 if compact else 9)
                title_col = C_GOLD if active_play else C_TEXT
                self.draw_text(st["title"], tx, title_y, self.font_title, title_col, max_w=542 - tx)

                # Second row: contextual pill + metadata
                mx = tx
                sub_y = ry + (29 if compact else 33)
                if kind == "podcast_show":
                    pill_txt = "PODCAST"
                    pill_bg, pill_fg = (52, 32, 78), (216, 180, 254)
                    info_parts = [p for p in [st.get("author"), " / ".join(st.get("genres", [])[:2])] if p]
                elif kind == "podcast":
                    pill_txt = st.get("duration_str") or "EPISODE"
                    pill_bg, pill_fg = (20, 52, 72), C_CYAN
                    info_parts = [p for p in [st.get("date"), st.get("desc", "")[:65]] if p]
                elif kind == "song":
                    pill_txt = f"{st.get('plays', 0)} spins"
                    pill_bg, pill_fg = (62, 46, 16), C_GOLD
                    st_cnt = len(st.get("stations", []))
                    info_parts = [st.get("artist", "")]
                    if st_cnt:
                        info_parts.append(f"{st_cnt} PH stations")
                else:
                    band = st.get("band", "Online")
                    pill_txt = st.get("frequency", "") or "ONLINE"
                    if band == "FM":
                        pill_bg, pill_fg = (58, 46, 16), C_GOLD
                    elif band == "AM":
                        pill_bg, pill_fg = (64, 34, 16), C_AMBER
                    else:
                        pill_bg, pill_fg = (18, 48, 66), C_CYAN
                    info_parts = []
                    if st.get("city"):
                        info_parts.append(st["city"])
                    if st.get("genres"):
                        info_parts.append(" / ".join(st["genres"][:2]))

                fw, _ = self.measure_text(pill_txt, self.font_sbold)
                pw = min(115, fw + 12)
                self.fill_rrect(mx, sub_y, pw, 17, 4, pill_bg)
                self.draw_text(pill_txt, mx + 6, sub_y + 2, self.font_sbold, pill_fg, max_w=pw - 8)
                mx += pw + 8

                info_str = "  •  ".join(info_parts)
                self.draw_text(info_str, mx, sub_y + 2, self.font_small, C_TEXT_SUB, max_w=542 - mx)

                # Right indicators
                rx = SCREEN_W - 26
                if kind == "radio":
                    is_fav = st["id"] in self.favorites
                    if is_fav:
                        self.fill_rrect(rx - 30, title_y, 28, 16, 4, (74, 56, 14))
                        self.draw_rrect(rx - 30, title_y, 28, 16, 4, C_GOLD, 160)
                        self.draw_text("FAV", rx - 16, title_y + 8, self.font_sbold, C_GOLD, align="center_both")
                    if active_play:
                        self.draw_mini_eq(rx - 26, sub_y, 20, 15, C_GREEN if is_playing else C_AMBER, is_playing)
                    elif st.get("_spin_count"):
                        self.draw_text(f"{st['_spin_count']}x", rx - 2, sub_y + 2, self.font_sbold, C_GOLD, align="right")
                    else:
                        self.draw_text(f"#{st.get('rank', idx + 1)}", rx - 2, sub_y + 2, self.font_small, C_TEXT_DIM, align="right")
                elif kind == "podcast_show":
                    self.draw_text("EPS >", rx - 2, sub_y + 2, self.font_sbold, C_CYAN if sel else C_TEXT_DIM, align="right")
                elif kind == "song":
                    if active_play:
                        self.draw_mini_eq(rx - 26, sub_y, 20, 15, C_GREEN if is_playing else C_AMBER, is_playing)
                    elif sel and st.get("stations"):
                        self.draw_text("Y: Stns", rx - 2, sub_y + 2, self.font_sbold, C_GOLD, align="right")
                elif kind == "podcast":
                    if active_play:
                        self.draw_mini_eq(rx - 26, sub_y, 20, 15, C_GREEN if is_playing else C_AMBER, is_playing)

            cur_y += row_h
            rendered_count += 1
            idx += 1

        # Scrollbar
        if n > rendered_count and rendered_count > 0:
            sb_x = SCREEN_W - 11
            sb_y = top_y + 4
            sb_h = list_h - 8
            self.fill_rect(sb_x, sb_y, 5, sb_h, C_SURFACE_ALT)
            thumb_h = max(18, int(sb_h * rendered_count / n))
            max_scroll = max(1, n - rendered_count)
            frac = min(1.0, self.scroll_idx / max_scroll)
            thumb_y = sb_y + int((sb_h - thumb_h) * frac)
            self.fill_rect(sb_x, thumb_y, 5, thumb_h, C_CYAN)

    def draw_mini_player(self, snap: dict):
        y = 382
        h = 62
        self.fill_rrect(10, y, SCREEN_W - 20, h, 10, (18, 28, 48))
        st = snap["station"]
        state = snap["state"]
        border_col = C_GREEN if state == "playing" else (C_AMBER if state in ("connecting", "buffering") else C_BORDER)
        self.draw_rrect(10, y, SCREEN_W - 20, h, 10, border_col, 210)

        if not st:
            self.draw_text("Ready to tune in — Select any of 807 Philippine stations and press A",
                           SCREEN_W // 2, y + 22, self.font_body, C_TEXT_SUB, align="center")
            self.draw_text("Tip: Press X to search by name, city, or frequency (e.g. 96.3, Cebu, OPM)",
                           SCREEN_W // 2, y + 40, self.font_small, C_TEXT_DIM, align="center")
            return

        self.draw_station_logo(st, 18, y + 8, 46)
        tx = 74
        self.draw_text(st["title"], tx, y + 9, self.font_title, C_TEXT, max_w=360)

        # Live subtitle (ICY title or status)
        if state == "connecting":
            sub, scol = snap["error_msg"] or "Connecting to stream...", C_AMBER
        elif state == "buffering":
            sub, scol = "Buffering audio...", C_AMBER
        elif state == "paused":
            sub, scol = "Paused — Press A to resume", C_TEXT_SUB
        elif state == "error":
            sub, scol = snap["error_msg"] or "Stream offline", C_RED
        elif state == "playing":
            if snap["kind"] in ("podcast", "song") and snap["duration"] > 0:
                t_txt = f"{fmt_time(snap['time_pos'])} / {fmt_time(snap['duration'])}"
                tag = "Podcast" if snap["kind"] == "podcast" else "Top 40 Preview"
                sub, scol = f"{tag}  •  {t_txt}  •  {st.get('city', '')}", C_CYAN if snap["kind"] == "podcast" else C_GOLD
            elif snap["icy_title"]:
                sub, scol = f"Now Playing: {snap['icy_title']}", C_GOLD
            else:
                meta = st.get("meta") or st.get("region") or "Live Broadcast"
                sub, scol = f"On Air  •  {meta}", C_GREEN
        else:
            sub, scol = "Stopped", C_TEXT_DIM

        self.draw_marquee(sub, tx, y + 32, 360, 22, self.font_body, scol)

        # Right side: Codec/Bitrate + Visualizer + START hint
        rx = SCREEN_W - 22
        if state == "playing" and (snap["codec"] or snap["bitrate"]):
            tech = f"{snap['codec']} {snap['bitrate']}k" if snap["bitrate"] else snap["codec"]
            self.draw_text(tech, rx, y + 10, self.font_sbold, C_CYAN, align="right")
        else:
            self.draw_text(state.upper(), rx, y + 10, self.font_sbold, border_col, align="right")

        # 8-bar mini spectrum (driven by real live FFT bands)
        eq_x = SCREEN_W - 186
        for i in range(8):
            frac = (self.eq_bars[i * 3] + self.eq_bars[i * 3 + 1] + self.eq_bars[i * 3 + 2]) / 3.0
            bh = max(2, int(22 * frac))
            col = C_CYAN if i % 2 == 0 else C_GREEN
            if state != "playing":
                col = C_AMBER if state in ("connecting", "buffering") else C_TEXT_DIM
            self.fill_rect(eq_x + i * 7, y + 52 - bh, 5, bh, col)

        self.fill_rrect(rx - 86, y + 32, 86, 20, 5, C_SURFACE_ALT)
        self.draw_rrect(rx - 86, y + 32, 86, 20, 5, C_BORDER, 140)
        self.draw_text("START: Flow", rx - 43, y + 42, self.font_sbold, C_TEXT_SUB, align="center_both")

    def draw_footer(self, items: list[tuple[str, str]]):
        y = 450
        self.fill_rect(0, y, SCREEN_W, 30, C_FOOTER)
        self.fill_rect(0, y, SCREEN_W, 1, C_BORDER)
        x = 10
        for key, label in items:
            kw, _ = self.measure_text(key, self.font_sbold)
            pw = kw + 8
            self.fill_rrect(x, y + 6, pw, 18, 4, C_SURFACE_ALT)
            self.draw_rrect(x, y + 6, pw, 18, 4, C_BORDER)
            self.draw_text(key, x + pw // 2, y + 15, self.font_sbold, C_GOLD, align="center_both")
            x += pw + 4
            lw = self.draw_text(label, x, y + 8, self.font_small, C_TEXT_SUB)
            x += lw + 9

    # -----------------------------------------------------------------------
    # Dedicated Fullscreen Now Playing / Hi-Fi Tuner View
    # -----------------------------------------------------------------------
    def draw_player_view(self, snap: dict):
        st = snap["station"]
        state = snap["state"]
        if not st:
            self.draw_text("No station selected", SCREEN_W // 2, 220, self.font_h1, C_TEXT_SUB, align="center")
            self.draw_footer([("B", "Back to Stations")])
            return

        # Main card frame
        self.fill_rrect(16, 50, SCREEN_W - 32, 386, 14, C_SURFACE)
        self.draw_rrect(16, 50, SCREEN_W - 32, 386, 14, C_BORDER)

        # Left column: Big Station Logo + Frequency Digital Readout
        lx, ly = 34, 70
        # Glow ring behind artwork when playing
        if state == "playing":
            self.fill_rrect(lx - 4, ly - 4, 152, 152, 12, (28, 72, 108), 110)
        self.draw_station_logo(st, lx, ly, 144)

        # Digital frequency / media readout box
        kind = snap.get("kind", "radio")
        self.fill_rrect(lx, 226, 144, 54, 9, (10, 16, 28))
        box_col = (192, 132, 252) if kind == "podcast" else (C_GOLD if kind == "song" or st.get("band") == "FM" else C_CYAN)
        self.draw_rrect(lx, 226, 144, 54, 9, box_col, 175)
        if kind == "podcast":
            top_txt = st.get("duration_str") or fmt_time(snap["duration"]) or "PODCAST"
            bot_txt = "PODCAST EPISODE"
        elif kind == "song":
            top_txt = f"TOP #{st.get('rank', 1)}"
            bot_txt = f"{st.get('plays', 0)} RADIO SPINS"
        else:
            top_txt = st.get("frequency") or "WEB STREAM"
            if len(top_txt) > 10:
                top_txt = top_txt.split(",")[0].strip()
            bot_txt = st.get("band", "Online").upper() + " TUNER"
        self.draw_text(top_txt, lx + 72, 246, self.font_h1 if len(top_txt) <= 8 else self.font_title, box_col, align="center_both")
        self.draw_text(bot_txt, lx + 72, 267, self.font_sbold, C_TEXT_SUB, align="center_both")

        # Status & Favorite badges under frequency
        st_col = C_GREEN if state == "playing" else (C_AMBER if state in ("connecting", "buffering") else (C_RED if state == "error" else C_TEXT_SUB))
        self.fill_rrect(lx, 290, 144, 24, 6, (14, 22, 38))
        self.draw_rrect(lx, 290, 144, 24, 6, st_col, 190)
        self.draw_text(state.upper(), lx + 72, 302, self.font_sbold, st_col, align="center_both")

        is_fav = st["id"] in self.favorites
        self.fill_rrect(lx, 322, 144, 24, 6, (72, 54, 14) if is_fav else C_SURFACE_ALT)
        self.draw_text("FAVORITE" if is_fav else "[Y] Add Favorite", lx + 72, 334, self.font_sbold,
                       C_GOLD if is_fav else C_TEXT_SUB, align="center_both")

        # Right column: Metadata + Live Song Ticker + 24-bar Audio Spectrum
        rx = 198
        rw = SCREEN_W - rx - 34

        self.draw_marquee(st["title"], rx, 68, rw, 30, self.font_h1, C_TEXT)

        loc = "  •  ".join([p for p in [st.get("city"), st.get("region")] if p])
        self.draw_text(loc, rx, 102, self.font_body, C_CYAN, max_w=rw)

        # Genre pills
        gx = rx
        for g in st.get("genres", [])[:4]:
            gw, _ = self.measure_text(g, self.font_sbold)
            pw = gw + 14
            if gx + pw > rx + rw:
                break
            self.fill_rrect(gx, 126, pw, 20, 6, C_SURFACE_ALT)
            self.draw_rrect(gx, 126, pw, 20, 6, C_BORDER)
            self.draw_text(g, gx + pw // 2, 136, self.font_sbold, C_TEXT_SUB, align="center_both")
            gx += pw + 6

        # Live ICY Now Playing Box
        self.fill_rrect(rx, 158, rw, 58, 9, (12, 19, 34))
        self.draw_rrect(rx, 158, rw, 58, 9, C_BORDER)
        self.draw_text("ON AIR / TRACK INFO", rx + 12, 166, self.font_sbold, C_TEXT_DIM)

        if state == "error":
            np_txt, np_col = snap["error_msg"] or "Stream offline — try Left/Right", C_RED
        elif state == "connecting":
            np_txt, np_col = snap["error_msg"] or "Tuning stream...", C_AMBER
        elif state == "buffering":
            np_txt, np_col = "Buffering stream...", C_AMBER
        elif snap["icy_title"]:
            np_txt, np_col = snap["icy_title"], C_GOLD
        elif snap["icy_name"]:
            np_txt, np_col = snap["icy_name"], C_TEXT
        else:
            np_txt, np_col = f"Live Broadcast — {st['title']}", C_TEXT

        self.draw_marquee(np_txt, rx + 12, 184, rw - 24, 24, self.font_title, np_col)

        # Codec / Bitrate / Sample Rate technical strip
        tech_parts = []
        if snap["codec"]:
            tech_parts.append(snap["codec"])
        if snap["bitrate"]:
            tech_parts.append(f"{snap['bitrate']} kbps")
        if snap["sample_rate"]:
            tech_parts.append(f"{snap['sample_rate'] / 1000:.1f} kHz")
        tech_str = "  •  ".join(tech_parts) if tech_parts else "Adaptive Internet Stream"
        self.draw_text(tech_str, rx, 226, self.font_small, C_TEXT_SUB)

        # Live Real-Time Audio Visualizer (Winamp / Bars / Sine-Wave / Mirror)
        vx, vy, vw, vh = rx, 248, rw, 98
        self.draw_visualizer(vx, vy, vw, vh, state)

        # Bottom Deck: Scrubber Timeline for Podcasts / Top 40 Songs, OR Retro FM/AM Dial for Radio
        dx, dy, dw, dh = 34, 362, SCREEN_W - 68, 56
        self.fill_rrect(dx, dy, dw, dh, 8, (10, 15, 26))
        self.draw_rrect(dx, dy, dw, dh, 8, C_BORDER)

        if kind in ("podcast", "song"):
            pos = snap["time_pos"]
            dur = snap["duration"]
            frac = max(0.0, min(1.0, pos / dur)) if dur > 0 else 0.0
            bar_x = dx + 62
            bar_w = dw - 124
            bar_y = dy + 22
            self.draw_text(fmt_time(pos), dx + 14, dy + 16, self.font_sbold, C_CYAN)
            self.draw_text(fmt_time(dur) if dur > 0 else "--:--", dx + dw - 14, dy + 16, self.font_sbold, C_TEXT_SUB, align="right")
            self.fill_rrect(bar_x, bar_y, bar_w, 8, 4, C_SURFACE_ALT)
            fill_w = max(4, int(bar_w * frac)) if pos > 0 else 0
            if fill_w > 0:
                self.fill_rrect(bar_x, bar_y, fill_w, 8, 4, (192, 132, 252) if kind == "podcast" else C_GOLD)
            knob_x = bar_x + int(bar_w * frac)
            self.fill_circle(knob_x, bar_y + 4, 6, C_TEXT)
            hint_s = "[Left] -15s   •   [Right] +30s   •   [L1/R1] Prev / Next Episode" if kind == "podcast" else "APPLE MUSIC 30s PREVIEW   •   AUTO-ADVANCES TO NEXT TOP 40 TRACK"
            self.draw_text(hint_s, dx + dw // 2, dy + 38, self.font_small, C_TEXT_DIM, align="center")
        else:
            band = st.get("band", "Online")
            m_num = re.search(r"(\d+(?:\.\d+)?)", st.get("frequency", ""))
            fval = float(m_num.group(1)) if m_num else 0.0

            if band == "FM":
                lo_f, hi_f = 87.5, 108.0
                marks = [88, 90, 92, 94, 96, 98, 100, 102, 104, 106, 108]
                unit = "MHz"
            elif band == "AM":
                lo_f, hi_f = 530.0, 1700.0
                marks = [550, 700, 850, 1000, 1150, 1300, 1450, 1600]
                unit = "kHz"
            else:
                lo_f, hi_f = 0.0, 100.0
                marks = []
                unit = "DIGITAL"

            pad = 22
            span_w = dw - pad * 2
            for i in range(41):
                tx = dx + pad + int(span_w * i / 40)
                tall = (i % 4 == 0)
                self.fill_rect(tx, dy + (12 if tall else 18), 1, 14 if tall else 8, C_TEXT_DIM)

            for mk in marks:
                frac = (mk - lo_f) / (hi_f - lo_f)
                tx = dx + pad + int(span_w * frac)
                self.draw_text(str(mk), tx, dy + 34, self.font_small, C_TEXT_SUB, align="center")

            if band == "Online":
                self.draw_text("DIGITAL INTERNET RADIO STREAM  •  HD AUDIO", dx + dw // 2, dy + 35,
                               self.font_sbold, C_CYAN, align="center")
                needle_frac = ((st["id"] % 80) + 10) / 100.0
            else:
                needle_frac = max(0.0, min(1.0, (fval - lo_f) / (hi_f - lo_f))) if fval else 0.5

            nx = dx + pad + int(span_w * needle_frac)
            self.fill_rect(nx - 2, dy + 6, 4, 28, C_RED)
            self.fill_circle(nx, dy + 10, 4, C_GOLD)
            self.draw_text(unit, dx + dw - 10, dy + 8, self.font_sbold, C_TEXT_DIM, align="right")

        self.draw_footer([
            ("A", "Play"),
            ("L/R", "Seek" if kind == "podcast" else "Tune"),
            ("U/D", "Vol"),
            ("Y", "Fav"),
            ("R2", "Vis"),
            ("START", "Flow"),
            ("SEL", "Off"),
            ("B", "List"),
        ])

    # -----------------------------------------------------------------------
    # Fullscreen Apple-Style 3D Perspective Cover Flow
    # -----------------------------------------------------------------------
    def _draw_perspective_cover(
        self, station: dict, d: float, is_center: bool, is_playing: bool, is_fav: bool
    ):
        """
        Render one cover sleeve in true 3D Apple Cover Flow perspective using
        SDL_RenderGeometry + glossy vertical alpha-faded floor reflection.
        """
        ad = abs(d)
        t = min(1.0, ad)
        sign = 1.0 if d > 0 else (-1.0 if d < 0 else 0.0)
        extra = max(0.0, ad - 1.0)
        decay = 0.91 ** extra

        # Horizontal layout: center at 320, ±1 at ±152, then fanned every 58px
        cx = (SCREEN_W * 0.5) + sign * (152.0 * t + 58.0 * extra)
        cy = 186.0 + 4.0 * t

        base_s = 176.0
        # Foreshortened width & Apple Cover Flow perspective heights:
        # Outer edge is angled closer to viewer (taller), inner edge recedes (shorter)
        w = base_s * (1.0 - 0.45 * t) * decay
        h_outer = base_s * (1.0 - 0.14 * t) * decay
        h_inner = base_s * (1.0 - 0.30 * t) * decay

        if d < 0:
            hl, hr = h_outer, h_inner
        elif d > 0:
            hl, hr = h_inner, h_outer
        else:
            hl = hr = base_s

        x0 = cx - w * 0.5
        x1 = cx + w * 0.5
        y_tl = cy - hl * 0.5
        y_bl = cy + hl * 0.5
        y_tr = cy - hr * 0.5
        y_br = cy + hr * 0.5

        # Distance lighting & directional 3D shading (outer edge slightly brighter)
        base_shade = int(255 * (1.0 - 0.22 * t) * (0.76 ** extra))
        base_shade = max(48, min(255, base_shade))
        s_outer = min(255, int(base_shade * 1.08))
        s_inner = max(36, int(base_shade * 0.80))
        if d < 0:
            sl, sr = s_outer, s_inner
        elif d > 0:
            sl, sr = s_inner, s_outer
        else:
            sl = sr = 255

        # Outer sleeve frame glow/border for center cover
        if is_center and ad < 0.25:
            glow_col = C_GREEN if is_playing else C_CYAN
            pad_g = 4.0
            self.draw_quad(
                None,
                ((x0 - pad_g, y_tl - pad_g), (x1 + pad_g, y_tr - pad_g),
                 (x1 + pad_g, y_br + pad_g), (x0 - pad_g, y_bl + pad_g)),
                ((glow_col[0], glow_col[1], glow_col[2], 145),) * 4,
            )

        # Dark rim border quad
        rim_col = (58, 76, 112) if not is_center else (C_GREEN if is_playing else C_CYAN)
        rim = 2.0 if is_center else 1.5
        self.draw_quad(
            None,
            ((x0 - rim, y_tl - rim), (x1 + rim, y_tr - rim),
             (x1 + rim, y_br + rim), (x0 - rim, y_bl + rim)),
            ((int(rim_col[0] * sl / 255), int(rim_col[1] * sl / 255), int(rim_col[2] * sl / 255), 255),
             (int(rim_col[0] * sr / 255), int(rim_col[1] * sr / 255), int(rim_col[2] * sr / 255), 255),
             (int(rim_col[0] * sr / 255), int(rim_col[1] * sr / 255), int(rim_col[2] * sr / 255), 255),
             (int(rim_col[0] * sl / 255), int(rim_col[1] * sl / 255), int(rim_col[2] * sl / 255), 255)),
        )

        tex_info = self.logos.get_texture(station)
        if tex_info:
            tex, tw, th = tex_info
            # Glossy light sleeve backing so transparent/dark logos pop cleanly
            bg_l = (int(242 * sl / 255), int(245 * sl / 255), int(250 * sl / 255), 255)
            bg_r = (int(242 * sr / 255), int(245 * sr / 255), int(250 * sr / 255), 255)
            self.draw_quad(None, ((x0, y_tl), (x1, y_tr), (x1, y_br), (x0, y_bl)), (bg_l, bg_r, bg_r, bg_l))

            # Aspect-preserving inset inside perspective sleeve
            pad_x = w * 0.05
            if tw > 0 and th > 0:
                aspect = tw / th
                if aspect >= 1.0:
                    u_pad_x, u_pad_y = 0.05, 0.05 + 0.45 * (1.0 - 1.0 / aspect)
                else:
                    u_pad_x, u_pad_y = 0.05 + 0.45 * (1.0 - aspect), 0.05
            else:
                u_pad_x = u_pad_y = 0.05

            # Bilinearly interpolate 4 inset corners on the trapezoid
            def _bilerp(u, v):
                top_x = x0 + (x1 - x0) * u
                top_y = y_tl + (y_tr - y_tl) * u
                bot_x = x0 + (x1 - x0) * u
                bot_y = y_bl + (y_br - y_bl) * u
                return (top_x + (bot_x - top_x) * v, top_y + (bot_y - top_y) * v)

            ip0 = _bilerp(u_pad_x, u_pad_y)
            ip1 = _bilerp(1.0 - u_pad_x, u_pad_y)
            ip2 = _bilerp(1.0 - u_pad_x, 1.0 - u_pad_y)
            ip3 = _bilerp(u_pad_x, 1.0 - u_pad_y)
            cl = (sl, sl, sl, 255)
            cr = (sr, sr, sr, 255)
            self.draw_quad(tex, (ip0, ip1, ip2, ip3), (cl, cr, cr, cl))

            # Glossy mirror floor reflection directly underneath sleeve (alpha-faded into obsidian floor)
            ref_gap = 3.0
            ref_hl = hl * 0.40
            ref_hr = hr * 0.40
            ry_tl, ry_tr = y_bl + ref_gap, y_br + ref_gap
            ry_bl, ry_br = ry_tl + ref_hl, ry_tr + ref_hr
            a_top = int(84 * (1.0 - 0.30 * t) * (0.72 ** extra))
            r_top_l = (int(215 * sl / 255), int(220 * sl / 255), int(230 * sl / 255), int(a_top * 0.45))
            r_top_r = (int(215 * sr / 255), int(220 * sr / 255), int(230 * sr / 255), int(a_top * 0.45))
            r_bot = (10, 14, 24, 0)
            self.draw_quad(None, ((x0, ry_tl), (x1, ry_tr), (x1, ry_br), (x0, ry_bl)),
                           (r_top_l, r_top_r, r_bot, r_bot))
            # Vertically flipped bottom half of logo fading smoothly to alpha=0
            sdl.SDL_SetTextureBlendMode(tex, 1)
            self.draw_quad(
                tex,
                ((x0 + pad_x, ry_tl), (x1 - pad_x, ry_tr), (x1 - pad_x, ry_br), (x0 + pad_x, ry_bl)),
                ((sl, sl, sl, a_top), (sr, sr, sr, a_top), (sr, sr, sr, 0), (sl, sl, sl, 0)),
                uvs=((0.0, 1.0), (1.0, 1.0), (1.0, 0.52), (0.0, 0.52)),
            )
        else:
            # Deterministic vibrant colored perspective card + monogram while downloading
            hv = int(hashlib.md5(station.get("title", "PH").encode()).hexdigest()[:6], 16)
            cr_b, cg_b, cb_b = 55 + (hv >> 16) % 115, 65 + ((hv >> 8) & 0xFF) % 105, 95 + (hv & 0xFF) % 120
            cl = (int(cr_b * sl / 255), int(cg_b * sl / 255), int(cb_b * sl / 255), 255)
            cr = (int(cr_b * sr / 255), int(cg_b * sr / 255), int(cb_b * sr / 255), 255)
            self.draw_quad(None, ((x0, y_tl), (x1, y_tr), (x1, y_br), (x0, y_bl)), (cl, cr, cr, cl))
            if is_center and ad < 0.35:
                words = [wd for wd in re.split(r"[^A-Za-z0-9]+", station.get("title", "PH")) if wd]
                mono = (words[0][:2] if len(words) == 1 else (words[0][0] + words[1][0])).upper() if words else "FM"
                self.draw_text(mono, int(cx), int(cy), self.font_freq, C_TEXT, align="center_both")
            # Matching colored reflection
            ref_gap = 4.0
            a_top = int(68 * (1.0 - 0.30 * t) * (0.75 ** extra))
            self.draw_quad(
                None,
                ((x0, y_bl + ref_gap), (x1, y_br + ref_gap),
                 (x1, y_br + ref_gap + hr * 0.40), (x0, y_bl + ref_gap + hl * 0.40)),
                ((cl[0], cl[1], cl[2], a_top), (cr[0], cr[1], cr[2], a_top),
                 (cr[0], cr[1], cr[2], 0), (cl[0], cl[1], cl[2], 0)),
            )

        # Clean corner pills on centered cover only (PLAYING / FAV)
        if is_center and ad < 0.25:
            if is_playing:
                self.fill_rrect(int(x0) + 6, int(y_tl) + 6, 62, 18, 5, (14, 128, 68), 235)
                self.draw_text("ON AIR", int(x0) + 37, int(y_tl) + 15, self.font_sbold, C_TEXT, align="center_both")
            if is_fav:
                self.fill_rrect(int(x1) - 38, int(y_tl) + 6, 32, 18, 5, (74, 56, 14), 235)
                self.draw_rrect(int(x1) - 38, int(y_tl) + 6, 32, 18, 5, C_GOLD, 210)
                self.draw_text("FAV", int(x1) - 22, int(y_tl) + 15, self.font_sbold, C_GOLD, align="center_both")

    def draw_coverflow_view(self, snap: dict):
        gname, st_list = self._cf_current_group()
        n = len(st_list)

        # Deep obsidian studio backdrop + subtle stage floor gradient
        self.fill_rect(0, 38, SCREEN_W, 412, (7, 10, 18))
        # Subtle stage floor plane gradient (y=260..366)
        self.draw_quad(
            None,
            ((0, 260), (SCREEN_W, 260), (SCREEN_W, 368), (0, 368)),
            ((22, 32, 54, 150), (22, 32, 54, 150), (7, 10, 18, 255), (7, 10, 18, 255)),
        )
        self.fill_rect(0, 260, SCREEN_W, 1, (38, 54, 86), 140)

        # Top Group Navigation Strip (y=44..72)
        if self.cf_is_grouped and len(self.cf_groups) > 1:
            g_cnt = len(self.cf_groups)
            prev_g = self.cf_groups[(self.cf_group_idx - 1) % g_cnt][0]
            next_g = self.cf_groups[(self.cf_group_idx + 1) % g_cnt][0]

            # Faded previous / next group labels on left & right edges
            self.draw_text(f"^ {prev_g}", 14, 51, self.font_small, C_TEXT_DIM, max_w=145)
            self.draw_text(f"{next_g} v", SCREEN_W - 14, 51, self.font_small, C_TEXT_DIM, align="right", max_w=145)

            # Active centered group capsule
            cap_txt = f"{gname.upper()}   ({self.cf_idx + 1}/{n})"
            cw, _ = self.measure_text(cap_txt, self.font_bold)
            pw = min(320, cw + 34)
            px = (SCREEN_W - pw) // 2
            self.fill_rrect(px, 44, pw, 26, 8, (22, 36, 66))
            self.draw_rrect(px, 44, pw, 26, 8, C_GOLD, 210)
            self.draw_text(cap_txt, SCREEN_W // 2, 57, self.font_bold, C_GOLD, align="center_both", max_w=pw - 18)
        else:
            cap_txt = f"{gname}   •   {self.cf_idx + 1} / {max(1, n)}"
            cw, _ = self.measure_text(cap_txt, self.font_sbold)
            pw = min(440, cw + 28)
            px = (SCREEN_W - pw) // 2
            self.fill_rrect(px, 45, pw, 24, 7, (18, 28, 48))
            self.draw_rrect(px, 45, pw, 24, 7, C_BORDER, 170)
            self.draw_text(cap_txt, SCREEN_W // 2, 57, self.font_sbold, C_TEXT_SUB, align="center_both", max_w=pw - 16)

        if not st_list:
            self.draw_text("No stations in this list", SCREEN_W // 2, 200, self.font_h1, C_TEXT_SUB, align="center")
            self.draw_footer([("B", "Back")])
            return

        # Subtle live FFT spectrum silhouette glowing behind stage horizon
        if snap["state"] == "playing":
            bars = len(self.eq_bars)
            bw = 18
            gap = 6
            total_w = bars * bw + (bars - 1) * gap
            sx = (SCREEN_W - total_w) // 2
            for i, frac in enumerate(self.eq_bars):
                bh = max(2, int(42 * frac))
                col = self._winamp_seg_color(frac) if VIS_MODES[self.vis_idx][0] == "winamp" else C_CYAN
                self.fill_rect(sx + i * (bw + gap), 258 - bh, bw, bh, col, 48)

        # Render covers back-to-front (painter's order: furthest sides first, center last)
        playing_id = snap["station"]["id"] if snap["station"] else None
        is_live_play = snap["state"] == "playing"
        center_i = int(round(self.cf_pos))

        draw_order = []
        for dist in range(4, 0, -1):
            li = center_i - dist
            ri = center_i + dist
            if 0 <= li < n:
                draw_order.append(li)
            if 0 <= ri < n:
                draw_order.append(ri)
        if 0 <= center_i < n:
            draw_order.append(center_i)

        for idx in draw_order:
            st = st_list[idx]
            d = float(idx) - self.cf_pos
            if abs(d) > 4.2:
                continue
            self._draw_perspective_cover(
                st,
                d,
                is_center=(idx == self.cf_idx),
                is_playing=(is_live_play and st["id"] == playing_id),
                is_fav=(st["id"] in self.favorites),
            )

        # Focused Station Details Panel below reflection (y=354..446)
        cur_st = st_list[self.cf_idx]
        active_play = (cur_st["id"] == playing_id)

        # Station title (centered, marquee-safe truncation)
        self.draw_text(
            cur_st["title"], SCREEN_W // 2, 356, self.font_h1,
            C_GOLD if active_play else C_TEXT, align="center", max_w=580,
        )

        # Metadata row: Frequency pill + City · Region + Genres
        freq = cur_st.get("frequency") or "ONLINE"
        band = cur_st.get("band", "Online")
        meta_parts = [p for p in [cur_st.get("city"), cur_st.get("region")] if p]
        if cur_st.get("genres"):
            meta_parts.append(" / ".join(cur_st["genres"][:2]))
        meta_str = "  •  ".join(meta_parts)

        fw, _ = self.measure_text(freq, self.font_sbold)
        fpw = min(115, fw + 14)
        mw, _ = self.measure_text(meta_str, self.font_body)
        mw = min(440, mw)
        total_meta_w = fpw + 10 + mw
        mx = (SCREEN_W - total_meta_w) // 2

        if band == "FM" or band == "Top 40":
            pbg, pfg = (58, 46, 16), C_GOLD
        elif band == "AM":
            pbg, pfg = (64, 34, 16), C_AMBER
        elif band == "Podcast":
            pbg, pfg = (52, 32, 78), (216, 180, 254)
        else:
            pbg, pfg = (18, 48, 66), C_CYAN
        self.fill_rrect(mx, 386, fpw, 19, 5, pbg)
        self.draw_text(freq, mx + fpw // 2, 395, self.font_sbold, pfg, align="center_both", max_w=fpw - 6)
        self.draw_text(meta_str, mx + fpw + 10, 388, self.font_body, C_TEXT_SUB, max_w=440)

        # Now Playing status bar at bottom of Cover Flow (y=414..440)
        if snap["station"]:
            np_st = snap["station"]
            if snap["state"] == "playing":
                if snap["icy_title"]:
                    np_line = f"ON AIR ({np_st['title']}): {snap['icy_title']}"
                else:
                    np_line = f"ON AIR: {np_st['title']}  •  {snap['codec']} {snap['bitrate']}k" if snap["bitrate"] else f"ON AIR: {np_st['title']}"
                np_col = C_GREEN
            elif snap["state"] in ("connecting", "buffering"):
                np_line = f"Tuning {np_st['title']}..."
                np_col = C_AMBER
            elif snap["state"] == "paused":
                np_line = f"Paused: {np_st['title']}  (Press A to resume)"
                np_col = C_TEXT_SUB
            else:
                np_line = f"{np_st['title']} — {snap['error_msg'] or 'Stopped'}"
                np_col = C_RED

            self.fill_rrect(36, 414, SCREEN_W - 72, 26, 7, (14, 22, 38), 220)
            self.draw_rrect(36, 414, SCREEN_W - 72, 26, 7, C_GREEN if snap["state"] == "playing" else C_BORDER, 160)
            self.draw_marquee(np_line, 48, 416, SCREEN_W - 160, 22, self.font_small, np_col)
            # Live 8-bar mini FFT on right of strip
            for i in range(8):
                frac = (self.eq_bars[i * 3] + self.eq_bars[i * 3 + 1] + self.eq_bars[i * 3 + 2]) / 3.0
                bh = max(2, int(16 * frac))
                self.fill_rect(SCREEN_W - 96 + i * 6, 435 - bh, 4, bh, C_GREEN if snap["state"] == "playing" else C_TEXT_DIM)
        else:
            self.draw_text("Press A to tune into this station", SCREEN_W // 2, 420, self.font_small, C_TEXT_DIM, align="center")

        self.draw_footer([
            ("A", "Play"),
            ("L/R", "Station"),
            ("U/D", "Group" if self.cf_is_grouped else "Vol"),
            ("Y", "Fav"),
            ("START", "Tuner"),
            ("B", "List"),
        ])

    def _winamp_seg_color(self, frac: float) -> tuple[int, int, int]:
        """Classic Winamp vertical fire palette: emerald -> lime -> gold -> orange -> red."""
        if frac < 0.35:
            t = frac / 0.35
            return (int(32 + 40 * t), int(205 + 35 * t), int(95 - 35 * t))
        if frac < 0.68:
            t = (frac - 0.35) / 0.33
            return (int(72 + 183 * t), int(240 - 25 * t), int(60 - 10 * t))
        t = min(1.0, (frac - 0.68) / 0.32)
        return (255, int(215 - 155 * t), int(50 + 25 * t))

    def draw_visualizer(self, vx: int, vy: int, vw: int, vh: int, state: str):
        vcode, vlabel = VIS_MODES[self.vis_idx]
        self.fill_rrect(vx, vy, vw, vh, 9, (8, 12, 22))
        self.draw_rrect(vx, vy, vw, vh, 9, C_BORDER)

        # Subtle background oscilloscope grid
        for gy in (vy + 26, vy + 52, vy + 76):
            self.fill_rect(vx + 6, gy, vw - 12, 1, (20, 30, 48))

        # Visualizer top status strip: Live FFT indicator + [R2] Mode Pill
        if self.vis_is_live:
            self.fill_circle(vx + 13, vy + 10, 3, C_GREEN, 255)
            self.draw_text("LIVE FFT", vx + 20, vy + 4, self.font_sbold, C_GREEN)
        else:
            self.fill_circle(vx + 13, vy + 10, 3, C_AMBER if state in ("connecting", "buffering") else C_TEXT_DIM, 255)
            self.draw_text(
                "BUFFERING" if state in ("connecting", "buffering") else "STANDBY",
                vx + 20, vy + 4, self.font_sbold, C_TEXT_DIM,
            )

        mode_txt = f"[R2] {vlabel.upper()}"
        mw, _ = self.measure_text(mode_txt, self.font_sbold)
        self.fill_rrect(vx + vw - mw - 14, vy + 3, mw + 10, 15, 4, (22, 34, 58))
        self.draw_text(mode_txt, vx + vw - 9, vy + 4, self.font_sbold, C_CYAN, align="right")

        # Drawing region inside box below tiny top label strip
        px = vx + 8
        py = vy + 21
        pw = vw - 16
        ph = vh - 27

        bars = len(self.eq_bars)

        if vcode == "winamp":
            # Classic Winamp segmented LED spectrum + gravity peak-hold caps
            gap = 2
            bw = max(4, (pw - gap * (bars - 1)) // bars)
            start_x = px + (pw - (bars * bw + (bars - 1) * gap)) // 2
            seg_h = 3
            seg_step = 4
            max_segs = max(1, ph // seg_step)

            for i in range(bars):
                bx = start_x + i * (bw + gap)
                lit = int(round(self.eq_bars[i] * max_segs))
                for s in range(max_segs):
                    sy = py + ph - (s + 1) * seg_step + 1
                    if s < lit:
                        if state == "playing":
                            col = self._winamp_seg_color(s / max(1, max_segs - 1))
                        elif state in ("connecting", "buffering"):
                            col = C_AMBER
                        else:
                            col = (44, 56, 80)
                        self.fill_rect(bx, sy, bw, seg_h, col)
                    else:
                        # Faint unlit LED recess
                        self.fill_rect(bx, sy, bw, seg_h, (15, 22, 36))

                # Gravity peak-hold cap
                pk_seg = min(max_segs - 1, int(round(self.eq_peaks[i] * (max_segs - 1))))
                if self.eq_peaks[i] > 0.03:
                    pky = py + ph - (pk_seg + 1) * seg_step + 1
                    pk_col = (248, 250, 252) if state == "playing" else C_TEXT_SUB
                    self.fill_rect(bx, pky, bw, 2, pk_col)

        elif vcode == "bars":
            # Modern smooth gradient spectrum bars + glowing cyan/gold peak caps
            gap = 3
            bw = max(4, (pw - gap * (bars - 1)) // bars)
            start_x = px + (pw - (bars * bw + (bars - 1) * gap)) // 2
            for i in range(bars):
                frac = self.eq_bars[i]
                bh = max(2, int(ph * frac))
                bx = start_x + i * (bw + gap)
                by = py + ph - bh
                t = i / max(1, bars - 1)
                if state == "playing":
                    col = (
                        int(56 + (255 - 56) * max(0.0, t - 0.35) / 0.65),
                        int(189 + (213 - 189) * t),
                        int(248 * (1.0 - t * 0.68)),
                    )
                elif state in ("connecting", "buffering"):
                    col = C_AMBER
                else:
                    col = (44, 56, 80)
                self.fill_rect(bx, by, bw, bh, col)
                if self.eq_peaks[i] > 0.03:
                    pky = py + ph - max(2, int(ph * self.eq_peaks[i]))
                    self.fill_rect(bx, max(py, pky - 2), bw, 2, C_GOLD if state == "playing" else C_TEXT_SUB)

        elif vcode == "wave":
            # Live Zero-Crossing-Stabilized Sine-Wave Oscilloscope (+ faint spectrum backdrop)
            gap = 3
            bw = max(4, (pw - gap * (bars - 1)) // bars)
            start_x = px + (pw - (bars * bw + (bars - 1) * gap)) // 2
            for i in range(bars):
                bh = max(2, int(ph * 0.55 * self.eq_bars[i]))
                self.fill_rect(start_x + i * (bw + gap), py + ph - bh, bw, bh, (24, 48, 76), 110)

            mid_y = py + ph // 2
            self.fill_rect(px, mid_y, pw, 1, (36, 54, 82))

            wlen = len(self.wave_buf)
            amp = (ph // 2) - 4
            prev_x = px
            prev_y = mid_y - int(self.wave_buf[0] * amp)
            glow_col = (30, 160, 220) if state == "playing" else C_TEXT_DIM
            core_col = (110, 245, 255) if state == "playing" else C_TEXT_SUB
            for i in range(1, wlen):
                cx = px + int(pw * i / (wlen - 1))
                cy = mid_y - int(self.wave_buf[i] * amp)
                cy = max(py + 2, min(py + ph - 3, cy))
                # Soft neon halo + crisp 2px oscilloscope beam
                self.draw_line(prev_x, prev_y - 1, cx, cy - 1, glow_col, 130)
                self.draw_line(prev_x, prev_y + 2, cx, cy + 2, glow_col, 130)
                self.draw_line(prev_x, prev_y, cx, cy, core_col, 255)
                self.draw_line(prev_x, prev_y + 1, cx, cy + 1, C_GREEN if state == "playing" else C_TEXT_SUB, 230)
                prev_x, prev_y = cx, cy

        else:
            # Mirror: Dual symmetric center-out spectrum + live center waveform ribbon
            mid_y = py + ph // 2
            gap = 2
            bw = max(4, (pw - gap * (bars - 1)) // bars)
            start_x = px + (pw - (bars * bw + (bars - 1) * gap)) // 2
            half_h = (ph // 2) - 3
            for i in range(bars):
                bh = max(1, int(half_h * self.eq_bars[i]))
                bx = start_x + i * (bw + gap)
                t = i / max(1, bars - 1)
                if state == "playing":
                    top_col = (int(56 + 199 * t), int(189 + 24 * (1 - t)), int(248 - 170 * t))
                    bot_col = (int(46 + 180 * t), int(140 + 30 * (1 - t)), int(220 - 120 * t))
                else:
                    top_col = bot_col = (46, 58, 82)
                self.fill_rect(bx, mid_y - bh, bw, bh, top_col)
                self.fill_rect(bx, mid_y + 1, bw, bh, bot_col, 180)
                if self.eq_peaks[i] > 0.04:
                    pk_off = max(2, int(half_h * self.eq_peaks[i]))
                    self.fill_rect(bx, mid_y - pk_off - 1, bw, 2, C_GOLD)
                    self.fill_rect(bx, mid_y + pk_off, bw, 2, C_CYAN, 170)

            # Live center waveform ribbon
            wlen = len(self.wave_buf)
            amp = max(6, half_h // 2)
            prev_x = px
            prev_y = mid_y - int(self.wave_buf[0] * amp)
            for i in range(1, wlen):
                cx = px + int(pw * i / (wlen - 1))
                cy = mid_y - int(self.wave_buf[i] * amp)
                self.draw_line(prev_x, prev_y, cx, cy, (245, 250, 255), 220)
                prev_x, prev_y = cx, cy

    # -----------------------------------------------------------------------
    # Search (Virtual Keyboard) Modal
    # -----------------------------------------------------------------------
    def draw_search_modal(self):
        self.fill_rect(0, 38, SCREEN_W, SCREEN_H - 38, (8, 12, 22), 235)

        mx, my, mw, mh = 22, 50, SCREEN_W - 44, 390
        self.fill_rrect(mx, my, mw, mh, 12, C_SURFACE)
        self.draw_rrect(mx, my, mw, mh, 12, C_CYAN, 200)

        # Input box + Live match count
        tab = TABS[self.tab_idx]
        pool = self.podcasts if tab == "PODCAST" else (self.top_songs if tab == "TOP 40" else self.stations)
        q = self.osk_text.strip().lower()
        if q:
            parts = q.split()
            matches = sum(1 for s in pool if all(p in s["_search"] for p in parts))
        else:
            matches = len(pool)

        self.draw_text("SEARCH STATIONS (Name, City, Frequency, Genre)", mx + 18, my + 12, self.font_sbold, C_CYAN)
        self.draw_text(f"{matches} matches", mx + mw - 18, my + 12, self.font_sbold, C_GOLD, align="right")

        self.fill_rrect(mx + 16, my + 32, mw - 32, 38, 8, (10, 15, 26))
        self.draw_rrect(mx + 16, my + 32, mw - 32, 38, 8, C_GOLD, 210)
        cursor = "_" if int(time.time() * 2) % 2 == 0 else " "
        disp = (self.osk_text + cursor) if self.osk_text else ("Type to search..." if cursor == " " else "_")
        self.draw_text(disp, mx + 28, my + 41, self.font_title, C_TEXT if self.osk_text else C_TEXT_DIM)

        # Quick filter chips row
        qy = my + 82
        self.draw_text("QUICK:", mx + 18, qy + 6, self.font_sbold, C_TEXT_DIM)
        qx = mx + 72
        qw = (mw - 88) // len(OSK_QUICK)
        for i, word in enumerate(OSK_QUICK):
            sel = self.osk_in_quick and i == self.osk_quick_idx
            self.fill_rrect(qx + i * qw, qy, qw - 5, 26, 6, C_BLUE if sel else C_SURFACE_ALT)
            if sel:
                self.draw_rrect(qx + i * qw, qy, qw - 5, 26, 6, C_GOLD, 240)
            self.draw_text(word, qx + i * qw + (qw - 5) // 2, qy + 13, self.font_sbold,
                           C_TEXT if sel else C_TEXT_SUB, align="center_both")

        # Keyboard grid
        ky = my + 120
        for r_idx, row in enumerate(OSK_ROWS):
            cols = len(row)
            key_w = (mw - 32 - (cols - 1) * 6) // cols
            key_h = 44
            for c_idx, ch in enumerate(row):
                kx = mx + 16 + c_idx * (key_w + 6)
                ky_r = ky + r_idx * (key_h + 7)
                sel = (not self.osk_in_quick) and (r_idx == self.osk_row and c_idx == self.osk_col)
                bg = C_BLUE if sel else (C_GREEN if ch == "SEARCH" and sel else C_SURFACE_ALT)
                if ch == "SEARCH" and not sel:
                    bg = (22, 68, 52)
                self.fill_rrect(kx, ky_r, key_w, key_h, 7, bg)
                if sel:
                    self.draw_rrect(kx, ky_r, key_w, key_h, 7, C_GOLD, 255)
                else:
                    self.draw_rrect(kx, ky_r, key_w, key_h, 7, C_BORDER, 140)
                lbl = "SPC" if ch == " " else ch
                self.draw_text(lbl, kx + key_w // 2, ky_r + key_h // 2, self.font_key,
                               C_TEXT if sel or ch == "SEARCH" else C_TEXT_SUB, align="center_both")

        self.draw_footer([
            ("A", "Type"),
            ("Y", "Bksp"),
            ("X", "Clear"),
            ("START", "Apply Search"),
            ("B", "Cancel"),
        ])

    # -----------------------------------------------------------------------
    # Quick Tools / Sort & Group / Pocket Mode Popup
    # -----------------------------------------------------------------------
    def _tools_options(self) -> list[tuple[str, str, str]]:
        sleep_mins = SLEEP_PRESETS[self.sleep_preset_idx]
        sleep_lbl = f"Sleep Timer: {'OFF' if sleep_mins == 0 else f'{sleep_mins} minutes'}"
        sort_lbl = f"ALL Sort:  < {SORT_MODES[self.sort_idx][1]} >"
        group_lbl = f"ALL Group: < {GROUP_MODES[self.group_idx][1]} >"
        vis_lbl = f"Visualizer: < {VIS_MODES[self.vis_idx][1]} >"
        opts = [
            ("coverflow", "Cover Flow View (3D)", "Apple-style fullscreen album art carousel"),
            ("sort", sort_lbl, "Popular, Name A-Z/Z-A, Frequency, City (L/R or A)"),
            ("group", group_lbl, "None, Region, Genre, Band, City, A-Z (L/R or A)"),
            ("vis", vis_lbl, "Live FFT: Winamp, Bars, Sine-Wave, Mirror (L/R or A)"),
        ]
        if GROUP_MODES[self.group_idx][0] != "none":
            opts.append(("collapse_all", "Collapse / Expand All Groups", "Toggle all group sections in the ALL tab"))
        opts.extend([
            ("bg_audio", f"Background Playback: {'ON' if self.bg_audio_on_quit else 'OFF'}", "Keep radio playing when switching apps or exiting"),
            ("pocket", "Pocket Mode (Turn Screen Off)", "Keep audio playing, press any key to wake"),
            ("sleep", sleep_lbl, "Auto-stop playback after countdown"),
            ("random", "Surprise Me! (Random Station)", "Tune into a random Philippine station"),
            ("stop", "Stop Playback", "Silence active radio stream"),
            ("quit", "Quit PH Radio", "Save preferences & return to muOS"),
        ])
        return opts

    def draw_tools_modal(self):
        self.fill_rect(0, 38, SCREEN_W, SCREEN_H - 38, (6, 10, 18), 205)
        options = self._tools_options()
        self.tools_idx = min(self.tools_idx, len(options) - 1)
        row_step = 35 if len(options) >= 10 else (38 if len(options) >= 9 else 41)
        row_h = 31 if len(options) >= 10 else (33 if len(options) >= 9 else 35)
        mw = 446
        mh = 46 + len(options) * row_step + 6
        mx = (SCREEN_W - mw) // 2
        my = max(41, (448 - mh) // 2)

        self.fill_rrect(mx, my, mw, mh, 12, C_SURFACE)
        self.draw_rrect(mx, my, mw, mh, 12, C_CYAN, 220)
        self.draw_text("COVER FLOW, SORT & RADIO TOOLS", mx + mw // 2, my + 12, self.font_title, C_GOLD, align="center")

        oy = my + 40
        for i, (act, title, sub) in enumerate(options):
            sel = (i == self.tools_idx)
            ry = oy + i * row_step
            self.fill_rrect(mx + 14, ry, mw - 28, row_h, 7, C_CARD_SEL if sel else C_SURFACE_ALT)
            if sel:
                self.draw_rrect(mx + 14, ry, mw - 28, row_h, 7, C_GOLD, 220)
            col = C_RED if act == "quit" and sel else (C_CYAN if act == "coverflow" and sel else (C_GOLD if act in ("sort", "group", "vis") and sel else (C_TEXT if sel else C_TEXT_SUB)))
            self.draw_text(title, mx + 26, ry + 2, self.font_bold, col)
            self.draw_text(sub, mx + 26, ry + 16, self.font_small, C_TEXT_DIM, max_w=mw - 52)

        self.draw_footer([("A / L-R", "Change / Select"), ("U/D", "Choose"), ("B", "Close")])

    def draw_toast(self):
        if time.time() < self.toast_until and self.toast_msg:
            tw, _ = self.measure_text(self.toast_msg, self.font_bold)
            pw = min(SCREEN_W - 40, tw + 32)
            px = (SCREEN_W - pw) // 2
            py = 340 if self.view == "browser" else (314 if self.view == "coverflow" else 402)
            self.fill_rrect(px, py, pw, 30, 8, (14, 22, 38), 240)
            self.draw_rrect(px, py, pw, 30, 8, C_GOLD, 230)
            self.draw_text(self.toast_msg, SCREEN_W // 2, py + 15, self.font_bold, C_GOLD, align="center_both")

