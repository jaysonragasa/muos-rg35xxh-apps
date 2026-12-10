#!/usr/bin/env python3
"""Windows 8 Live Metro UI Views for ROM Downloader."""

import os
import time

from core.models import fmt_bytes, is_archive_path, resolve_dest_folder
from metro_gfx import SCREEN_W, SCREEN_H, clamp01

OSK_ROWS = [
    list("1234567890"),
    list("qwertyuiop"),
    list("asdfghjkl."),
    list("zxcvbnm_- "),
    ["SPACE", "BKSP", "CLEAR", "CANCEL", "SEARCH"],
]

VISIBLE_ROWS = 8
ROW_H = 26


class RomDownloaderViewsMixin:
    """Single-responsibility Metro UI renderer for ROM Downloader."""

    def render(self):
        g = self.gfx
        self.hits = []
        g.clear(14, 34, 58)
        g.fill_vgrad(0, 0, SCREEN_W, SCREEN_H, (16, 36, 68), (12, 62, 96), steps=16)

        prov = self.current_provider()
        cons = self.current_console()
        snap = self.downloader.snapshot()

        # ---- METRO HEADER ----
        g.draw_circle(28, 28, 13, (255, 255, 255), 220)
        g.draw_text("<", 27, 28, g.f_h2, (255, 255, 255), align="center_both")
        self.hits.append((10, 10, 46, 46, "back", None))
        g.draw_text("ROM Downloader", 52, 10, g.f_title, (255, 255, 255))
        g.draw_text(prov.subtitle, 54, 41, g.f_micro, (182, 224, 252), max_w=330)

        # Site Provider Switcher (top-right)
        sx = SCREEN_W - 226
        g.fill_rect(sx, 14, 24, 28, (255, 255, 255), 34)
        g.draw_text("<", sx + 12, 28, g.f_sbold, (255, 255, 255), align="center_both")
        self.hits.append((sx, 14, sx + 24, 42, "prov_prev", None))

        g.fill_rect(sx + 26, 14, 158, 28, (0, 0, 0), 115)
        g.fill_rect(sx + 26, 14, 3, 28, (0, 178, 148))
        g.draw_text(prov.display_name, sx + 105, 28, g.f_sbold, (255, 255, 255), align="center_both", max_w=148)

        g.fill_rect(sx + 186, 14, 24, 28, (255, 255, 255), 34)
        g.draw_text(">", sx + 198, 28, g.f_sbold, (255, 255, 255), align="center_both")
        self.hits.append((sx + 186, 14, sx + 210, 42, "prov_next", None))

        # ---- CONTROL RIBBON (Console Switcher + Search Bar + Downloads Tab) ----
        ry = 58
        # Console Switcher
        g.fill_rect(20, ry, 24, 28, (255, 255, 255), 32)
        g.draw_text("<", 32, ry + 14, g.f_sbold, (255, 255, 255), align="center_both")
        self.hits.append((20, ry, 44, ry + 28, "cons_prev", None))

        g.fill_rect(46, ry, 166, 28, (0, 0, 0), 105)
        g.fill_rect(46, ry, 3, 28, (27, 161, 226))
        g.draw_text(cons.label, 129, ry + 14, g.f_sbold, (255, 255, 255), align="center_both", max_w=156)

        g.fill_rect(214, ry, 24, 28, (255, 255, 255), 32)
        g.draw_text(">", 226, ry + 14, g.f_sbold, (255, 255, 255), align="center_both")
        self.hits.append((214, ry, 238, ry + 28, "cons_next", None))

        # Search Box
        sb_x, sb_w = 248, 242
        g.fill_rect(sb_x, ry, sb_w, 28, (10, 20, 34), 195)
        g.draw_rect(sb_x, ry, sb_w, 28, (96, 198, 248) if self.search_query else (255, 255, 255), 140)
        q_lbl = f"Search: {self.search_query}" if self.search_query else "Click or [X] to search ROMs..."
        q_col = (255, 255, 255) if self.search_query else (155, 195, 225)
        g.draw_text(q_lbl, sb_x + 10, ry + 7, g.f_small, q_col, max_w=sb_w - 42)
        if self.search_query:
            g.fill_rect(sb_x + sb_w - 26, ry + 3, 22, 22, (186, 52, 62), 210)
            g.draw_text("x", sb_x + sb_w - 15, ry + 14, g.f_sbold, (255, 255, 255), align="center_both")
            self.hits.append((sb_x + sb_w - 26, ry, sb_x + sb_w, ry + 28, "clear_search", None))
            self.hits.append((sb_x, ry, sb_x + sb_w - 28, ry + 28, "open_search", None))
        else:
            self.hits.append((sb_x, ry, sb_x + sb_w, ry + 28, "open_search", None))

        # Downloads Tab Pill
        dl_x, dl_w = 498, 122
        dl_act = (self.view_mode == "downloads")
        g.fill_rect(dl_x, ry, dl_w, 28, (142, 68, 173) if dl_act else (0, 0, 0), 235 if dl_act else 115)
        g.draw_rect(dl_x, ry, dl_w, 28, (255, 255, 255), 220 if dl_act else 110)
        g.draw_text(f"Downloads ({len(snap['history'])})", dl_x + dl_w // 2, ry + 14, g.f_sbold,
                    (255, 255, 255), align="center_both")
        self.hits.append((dl_x, ry, dl_x + dl_w, ry + 28, "toggle_downloads", None))

        # ---- LEFT PANE: CATALOG OR DOWNLOADS ----
        lx, ly, lw, lh = 20, 96, 386, 352
        g.fill_rect(lx, ly, lw, lh, (0, 0, 0), 100)

        selected_entry = None
        if self.view_mode == "downloads":
            self._render_downloads_pane(g, lx, ly, lw, lh, snap)
        else:
            selected_entry = self._render_catalog_pane(g, lx, ly, lw, lh, snap)

        # ---- RIGHT PANE: SELECTED ROM PREVIEW & DETAILS ----
        self._render_right_preview(g, 418, 96, 202, 352, selected_entry, snap)

        # Footer Bar
        footer = (
            "[A] Download   [X] Search   [Y] Auto-Extract   [L1/R1] Console   [L2/R2] Site   [B] Exit"
            if self.view_mode == "browse"
            else "[A] Extract Archive   [B] Back to Browse   [L1/R1] Console"
        )
        g.draw_text(footer, SCREEN_W // 2, SCREEN_H - 13, g.f_micro, (205, 232, 252), align="center_both")

        # Compact 40% Bottom OSK Modal when searching
        if self.osk_open:
            self._render_osk_modal(g)

        # Toast
        if time.time() < self.toast_until and self.toast:
            tw, _ = g.measure_text(self.toast, g.f_sbold)
            pw2 = min(SCREEN_W - 28, tw + 26)
            g.fill_rect(SCREEN_W - pw2 - 14, 12, pw2, 28, (14, 20, 30), 245)
            g.fill_rect(SCREEN_W - pw2 - 14, 12, 4, 28, (0, 188, 152))
            g.draw_text(self.toast, SCREEN_W - pw2 - 2, 19, g.f_sbold, (255, 255, 255))

        if self.mouse_active:
            g.draw_cursor(int(self.mx), int(self.my))
        g.present()

    def _render_progress_strip(self, g, lx: int, py: int, lw: int, snap: dict):
        g.fill_rect(lx + 10, py, lw - 20, 26, (8, 18, 30), 185)
        st = snap["status_text"]
        col = (118, 242, 165) if snap["stage"] == "Done" else (
            (255, 130, 130) if snap["stage"] == "Error" else (210, 238, 255)
        )
        g.draw_text(st, lx + 16, py + 4, g.f_micro, col, max_w=lw - 110)
        if snap["busy"]:
            if snap["stage"] == "Downloading" and snap["bytes_total"] > 0:
                frac = clamp01(snap["bytes_done"] / float(snap["bytes_total"]))
                spd = f"{fmt_bytes(int(snap['speed_bps']))}/s" if snap["speed_bps"] > 0 else ""
                g.draw_text(f"{int(frac * 100)}% {spd}", lx + lw - 16, py + 4, g.f_micro, (125, 224, 255), align="right")
            else:
                frac = 0.25 + 0.55 * (0.5 + 0.5 * ((self.anim_t * 1.4) % 1.0))
            g.fill_rect(lx + 16, py + 19, lw - 32, 4, (255, 255, 255), 35)
            g.fill_rect(lx + 16, py + 19, int((lw - 32) * frac), 4, (0, 198, 162))

    def _render_catalog_pane(self, g, lx: int, ly: int, lw: int, lh: int, snap: dict):
        # Header + Pagination
        cnt_lbl = f"Loading..." if self.loading_catalog else f"{len(self.entries)} ROMs  •  Page {self.page}"
        g.draw_text(cnt_lbl, lx + 12, ly + 10, g.f_sbold, (255, 255, 255), max_w=210)

        if self.page > 1:
            g.fill_rect(lx + lw - 122, ly + 6, 52, 22, (255, 255, 255), 34)
            g.draw_text("< Prev", lx + lw - 96, ly + 17, g.f_micro, (255, 255, 255), align="center_both")
            self.hits.append((lx + lw - 122, ly + 6, lx + lw - 70, ly + 28, "page_prev", None))
        if self.has_more:
            g.fill_rect(lx + lw - 64, ly + 6, 52, 22, (255, 255, 255), 34)
            g.draw_text("Next >", lx + lw - 38, ly + 17, g.f_micro, (255, 255, 255), align="center_both")
            self.hits.append((lx + lw - 64, ly + 6, lx + lw - 12, ly + 28, "page_next", None))

        list_x, list_y = lx + 10, ly + 34
        list_w = lw - 20
        list_h = VISIBLE_ROWS * ROW_H
        g.fill_rect(list_x, list_y, list_w, list_h, (8, 16, 28), 175)

        selected = None
        if self.loading_catalog:
            g.draw_text("Fetching ROM catalog...", list_x + list_w // 2, list_y + list_h // 2,
                        g.f_sbold, (175, 222, 252), align="center_both")
        elif self.catalog_error:
            g.draw_text(self.catalog_error, list_x + list_w // 2, list_y + list_h // 2 - 10,
                        g.f_small, (255, 165, 130), align="center_both", max_w=list_w - 24)
            g.draw_text("Try another console, search term, or site [L2/R2].",
                        list_x + list_w // 2, list_y + list_h // 2 + 12,
                        g.f_micro, (185, 215, 240), align="center_both")
        elif not self.entries:
            g.draw_text("No ROMs found. Try [X] Search or switch Site/Console.",
                        list_x + list_w // 2, list_y + list_h // 2,
                        g.f_small, (180, 212, 238), align="center_both")
        else:
            self._clamp_cursor(len(self.entries))
            selected = self.entries[self.sel_idx]
            sb_w = 6 if len(self.entries) > VISIBLE_ROWS else 0
            row_w = list_w - sb_w - 2
            mx, my = int(self.mx), int(self.my)
            end = min(len(self.entries), self.scroll_idx + VISIBLE_ROWS)
            for idx in range(self.scroll_idx, end):
                ent = self.entries[idx]
                ry = list_y + (idx - self.scroll_idx) * ROW_H
                is_sel = (idx == self.sel_idx)
                is_hov = self.mouse_active and (list_x <= mx < list_x + row_w and ry <= my < ry + ROW_H)
                if is_sel:
                    g.fill_rect(list_x + 1, ry + 1, row_w - 1, ROW_H - 2, (20, 92, 148), 230)
                    g.fill_rect(list_x + 1, ry + 1, 3, ROW_H - 2, (0, 210, 170))
                elif is_hov:
                    g.fill_rect(list_x + 1, ry + 1, row_w - 1, ROW_H - 2, (255, 255, 255), 24)
                elif idx % 2 == 1:
                    g.fill_rect(list_x + 1, ry + 1, row_w - 1, ROW_H - 2, (255, 255, 255), 10)

                # Console badge
                badge_lbl = "ARCADE" if ent.console.upper() == "VARCADE" else ent.console[:6]
                g.fill_rect(list_x + 7, ry + 5, 44, 16, (255, 255, 255), 28)
                g.draw_text(badge_lbl, list_x + 29, ry + 13, g.f_micro, (175, 232, 255), align="center_both")

                btn_w = 42
                btn_x = list_x + row_w - btn_w - 4
                sz_lbl = ent.size_label[:8] if ent.size_label else ""
                sz_w = 48 if sz_lbl else 0
                name_max_w = btn_x - sz_w - (list_x + 56) - 4
                g.draw_text(ent.title, list_x + 56, ry + 6, g.f_small, (255, 255, 255), max_w=name_max_w)
                if sz_lbl:
                    g.draw_text(sz_lbl, btn_x - 6, ry + 7, g.f_micro, (175, 212, 238), align="right")

                self.hits.append((list_x, ry, btn_x - 2, ry + ROW_H, "row", idx))
                g.fill_rect(btn_x, ry + 4, btn_w, 18, (0, 164, 96), 235 if (is_sel or is_hov) else 185)
                g.draw_text("Get", btn_x + btn_w // 2, ry + 13, g.f_micro, (255, 255, 255), align="center_both")
                self.hits.append((btn_x, ry + 2, btn_x + btn_w, ry + ROW_H - 2, "dl_row", (idx, ent)))

            if sb_w > 0:
                sb_x = list_x + list_w - sb_w
                g.fill_rect(sb_x, list_y + 2, sb_w - 1, list_h - 4, (255, 255, 255), 26)
                th = max(18, int((list_h - 4) * (VISIBLE_ROWS / float(len(self.entries)))))
                msc = max(1, len(self.entries) - VISIBLE_ROWS)
                ty = list_y + 2 + int((list_h - 4 - th) * (self.scroll_idx / float(msc)))
                g.fill_rect(sb_x, ty, sb_w - 1, th, (0, 198, 162), 225)

        # Progress Strip + Bottom Action Buttons
        self._render_progress_strip(g, lx, ly + 248, lw, snap)
        by = ly + lh - 44
        if snap["busy"]:
            g.fill_rect(lx + 10, by, 134, 34, (196, 48, 56), 245)
            g.draw_text("Cancel [B]", lx + 77, by + 17, g.f_sbold, (255, 255, 255), align="center_both")
            self.hits.append((lx + 10, by, lx + 144, by + 34, "cancel_dl", None))
        else:
            en = selected is not None
            g.fill_rect(lx + 10, by, 134, 34, (0, 164, 96) if en else (60, 74, 92), 245)
            g.draw_text("Download [A]", lx + 77, by + 17, g.f_sbold, (255, 255, 255), align="center_both")
            if en:
                self.hits.append((lx + 10, by, lx + 144, by + 34, "dl_sel", None))

        ex_col = (27, 138, 198) if self.auto_extract else (64, 78, 98)
        g.fill_rect(lx + 150, by, 114, 34, ex_col, 235)
        g.draw_text(f"Extract: {'ON' if self.auto_extract else 'OFF'}", lx + 207, by + 17,
                    g.f_sbold, (255, 255, 255), align="center_both")
        self.hits.append((lx + 150, by, lx + 264, by + 34, "toggle_extract", None))

        rm_col = (206, 132, 22) if self.delete_archive else (64, 78, 98)
        g.fill_rect(lx + 270, by, 106, 34, rm_col, 235)
        g.draw_text(f"Del Zip: {'ON' if self.delete_archive else 'OFF'}", lx + 323, by + 17,
                    g.f_micro, (255, 255, 255), align="center_both")
        self.hits.append((lx + 270, by, lx + 376, by + 34, "toggle_del_arc", None))

        return selected

    def _render_downloads_pane(self, g, lx: int, ly: int, lw: int, lh: int, snap: dict):
        hist = snap["history"]
        g.draw_text(f"DOWNLOADED FILES ({len(hist)})", lx + 12, ly + 10, g.f_sbold, (255, 255, 255))
        g.fill_rect(lx + lw - 92, ly + 6, 80, 22, (255, 255, 255), 34)
        g.draw_text("Browse [B]", lx + lw - 52, ly + 17, g.f_micro, (255, 255, 255), align="center_both")
        self.hits.append((lx + lw - 92, ly + 6, lx + lw - 12, ly + 28, "toggle_downloads", None))

        list_x, list_y = lx + 10, ly + 34
        list_w, list_h = lw - 20, VISIBLE_ROWS * ROW_H
        g.fill_rect(list_x, list_y, list_w, list_h, (8, 16, 28), 175)

        if not hist:
            g.draw_text("No downloads yet in this session.", list_x + list_w // 2, list_y + list_h // 2,
                        g.f_small, (178, 212, 238), align="center_both")
        else:
            self.dl_sel = max(0, min(self.dl_sel, len(hist) - 1))
            for idx, rec in enumerate(hist[:VISIBLE_ROWS]):
                ry = list_y + idx * ROW_H
                is_sel = (idx == self.dl_sel)
                if is_sel:
                    g.fill_rect(list_x + 1, ry + 1, list_w - 2, ROW_H - 2, (62, 48, 114), 225)
                elif idx % 2 == 1:
                    g.fill_rect(list_x + 1, ry + 1, list_w - 2, ROW_H - 2, (255, 255, 255), 10)
                g.fill_rect(list_x + 7, ry + 5, 44, 16, (255, 255, 255), 28)
                g.draw_text(rec.console[:6], list_x + 29, ry + 13, g.f_micro, (212, 188, 255), align="center_both")

                can_ex = (not rec.extracted) and is_archive_path(rec.local_path) and os.path.isfile(rec.local_path)
                btn_w = 58 if can_ex else 0
                btn_x = list_x + list_w - btn_w - 6
                g.draw_text(f"{rec.title} — {rec.status}", list_x + 56, ry + 6, g.f_micro,
                            (235, 246, 255), max_w=btn_x - (list_x + 60))
                self.hits.append((list_x, ry, btn_x - 2, ry + ROW_H, "dl_hist_row", idx))
                if can_ex:
                    g.fill_rect(btn_x, ry + 4, btn_w, 18, (27, 152, 206), 240)
                    g.draw_text("Extract", btn_x + btn_w // 2, ry + 13, g.f_micro, (255, 255, 255), align="center_both")
                    self.hits.append((btn_x, ry + 2, btn_x + btn_w, ry + ROW_H - 2, "extract_rec", rec))

        self._render_progress_strip(g, lx, ly + 248, lw, snap)

    def _render_right_preview(self, g, px: int, py: int, pw: int, ph: int, entry, snap: dict):
        g.fill_rect(px, py, pw, ph, (0, 0, 0), 100)
        g.draw_text("ROM DETAILS", px + 12, py + 10, g.f_micro, (182, 224, 252))
        ax, ay, aw, ah = px + 14, py + 28, pw - 28, 166
        g.fill_rect(ax, ay, aw, ah, (10, 22, 38), 230)

        if entry is not None:
            local_thumb = self.thumbs.get_local_path(entry.thumb_url) if entry.thumb_url else ""
            if local_thumb and os.path.isfile(local_thumb):
                g.set_clip((ax, ay, aw, ah))
                g.blit_image_cover(local_thumb, ax, ay, aw, ah)
                g.set_clip(None)
            else:
                g.draw_metro_icon("games", ax + aw // 2, ay + ah // 2, 48, self.anim_t)
            g.draw_rect(ax, ay, aw, ah, (255, 255, 255), 110)

            for li, ln in enumerate(g.wrap_text(entry.title, g.f_sbold, pw - 24, max_lines=2)):
                g.draw_text(ln, px + 12, py + 202 + li * 15, g.f_sbold, (255, 255, 255))
            dest_name = os.path.basename(resolve_dest_folder(entry.console))
            g.draw_text(f"Save to: /ROMS/{dest_name}/", px + 12, py + 236, g.f_micro, (118, 240, 178), max_w=pw - 24)
            g.draw_text(f"File: {entry.filename}", px + 12, py + 252, g.f_micro, (185, 220, 248), max_w=pw - 24)
            if entry.is_compressed:
                tag = "Compressed (Auto-Extract ON)" if self.auto_extract else "Compressed (Extract OFF)"
                g.draw_text(tag, px + 12, py + 268, g.f_micro, (252, 202, 92), max_w=pw - 24)
            if entry.developer:
                g.draw_text(f"Source: {entry.developer}", px + 12, py + 286, g.f_micro, (152, 192, 222), max_w=pw - 24)
            if entry.description:
                for li, ln in enumerate(g.wrap_text(entry.description, g.f_micro, pw - 24, max_lines=3)):
                    g.draw_text(ln, px + 12, py + 304 + li * 13, g.f_micro, (168, 202, 230))
        else:
            g.draw_metro_icon("games", ax + aw // 2, ay + ah // 2, 48, self.anim_t)
            g.draw_rect(ax, ay, aw, ah, (255, 255, 255), 90)
            g.draw_text("Select a ROM to preview", px + pw // 2, py + 216, g.f_small, (175, 208, 235), align="center")

    def _render_osk_modal(self, g):
        self.hits = []  # Modal captures clicks exclusively
        oh = 204
        oy = SCREEN_H - oh
        g.fill_rect(0, 0, SCREEN_W, oy, (0, 0, 0), 120)
        g.fill_rect(0, oy, SCREEN_W, oh, (16, 26, 42), 252)
        g.fill_rect(0, oy, SCREEN_W, 3, (0, 198, 162))

        # Input preview bar
        g.draw_text("Search ROMs:", 18, oy + 12, g.f_sbold, (180, 225, 252))
        g.fill_rect(112, oy + 7, 420, 26, (8, 16, 28), 255)
        g.draw_rect(112, oy + 7, 420, 26, (96, 205, 255), 220)
        g.draw_text(self.osk_buf + "_", 120, oy + 13, g.f_bold, (255, 255, 255), max_w=404)
        g.draw_text("[B] Back", SCREEN_W - 18, oy + 13, g.f_micro, (180, 212, 238), align="right")

        # Keys
        ky0 = oy + 40
        row_h = 31
        for ri, row in enumerate(OSK_ROWS):
            n = len(row)
            kw = (SCREEN_W - 36 - (n - 1) * 4) // n
            for ci, key in enumerate(row):
                kx = 18 + ci * (kw + 4)
                ky = ky0 + ri * row_h
                sel = (ri == self.osk_r and ci == self.osk_c)
                if key == "SEARCH":
                    bg = (0, 164, 96) if sel else (16, 118, 76)
                elif key in ("CANCEL", "CLEAR"):
                    bg = (188, 56, 66) if sel else (112, 42, 50)
                else:
                    bg = (27, 148, 212) if sel else (34, 52, 78)
                g.fill_rect(kx, ky, kw, row_h - 4, bg, 255)
                if sel:
                    g.draw_rect(kx, ky, kw, row_h - 4, (255, 255, 255), 240)
                lbl = "SPC" if key == " " else key
                g.draw_text(lbl, kx + kw // 2, ky + (row_h - 4) // 2, g.f_sbold, (255, 255, 255), align="center_both")
                self.hits.append((kx, ky, kx + kw, ky + row_h - 4, "osk_key", key))
