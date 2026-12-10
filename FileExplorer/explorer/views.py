#!/usr/bin/env python3
"""Windows 11 Fluent Dark Explorer UI Views, Modals, Resizable 40% OSK & Cursor."""

import ctypes
import datetime
import os
import shutil
import time

from explorer.constants import *  # noqa: F401,F403
from explorer.fs_ops import fmt_size, get_battery_percent
from explorer.sdl_gfx import sdl, gfx, SDL_Rect


class ExplorerViewsMixin:
    """Chrome, Command Ribbon, Address Bar, Folder Tree, File List/Grid, Modals & OSK."""

    def draw_title_chrome(self):
        # Top Tab Strip (y=0..28)
        self.fill_rect(0, 0, SCREEN_W, 28, C_CHROME)
        # Active Windows 11 rounded tab
        tab_title = "This PC" if self.current_path == VIRTUAL_THIS_PC else (
            "Root (/)" if self.current_path == "/" else os.path.basename(self.current_path.rstrip("/"))
        )
        self.fill_rrect(8, 4, 210, 26, 6, C_TAB_ACTIVE)
        self.draw_folder_icon(16, 8, 15)
        self.draw_text(tab_title, 36, 9, self.font_bold, C_TEXT, max_w=160)
        self.draw_text("x", 204, 8, self.font_small, C_TEXT_DIM)

        # App branding + right window controls & battery/clock
        self.draw_text("File Explorer", 230, 8, self.font_small, C_TEXT_DIM)

        rx = SCREEN_W - 10
        # Classic minimal Windows chrome glyphs (— □ ×)
        close_hov = self._hover_in(SCREEN_W - 26, 2, 24, 24, allow_under_modal=True)
        if close_hov:
            self.fill_rrect(SCREEN_W - 26, 2, 24, 24, 4, (186, 38, 48))
        self.draw_text("×", rx - 4, 7, self.font_bold, C_TEXT if close_hov else C_TEXT_SUB, align="right")
        self._add_hit(SCREEN_W - 26, 2, 24, 24, "win_close")
        self.draw_rect(rx - 28, 10, 8, 8, C_TEXT_DIM)
        self.fill_rect(rx - 48, 14, 8, 1, C_TEXT_DIM)
        rx -= 62

        cw = self.draw_text(time.strftime("%H:%M"), rx, 8, self.font_sbold, C_TEXT, align="right")
        rx -= cw + 10
        if self.battery_pct >= 0:
            bcol = C_GREEN if self.battery_pct > 25 else (C_AMBER if self.battery_pct > 12 else C_RED)
            self.draw_text(f"{self.battery_pct}%", rx, 8, self.font_small, bcol, align="right")

    def draw_command_ribbon(self):
        # Windows 11 Command Bar (y=28..56)
        y = 28
        self.fill_rect(0, y, SCREEN_W, 28, C_RIBBON)
        self.fill_rect(0, y + 27, SCREEN_W, 1, C_DIVIDER)

        has_clip = self.clipboard is not None
        has_sel = bool(self.selected_paths) or (self.focus_pane == "files" and bool(self._visible_entries()))
        cmds = [
            ("new", "+ New", C_ACCENT),
            ("cut", "Cut", C_TEXT if has_sel else C_TEXT_DIM),
            ("copy", "Copy", C_TEXT if has_sel else C_TEXT_DIM),
            ("paste", "Paste", C_ACCENT if has_clip else C_TEXT_DIM),
            ("rename", "Rename", C_TEXT if has_sel else C_TEXT_DIM),
            ("delete", "Delete", C_RED if has_sel else C_TEXT_DIM),
            ("sort", f"Sort: {SORT_MODES[self.sort_idx][1]}", C_TEXT_SUB),
            ("view", f"View: {VIEW_MODES[self.view_idx][1]}", C_TEXT_SUB),
        ]
        x = 10
        for idx, (cid, lbl, col) in enumerate(cmds):
            tw, _ = self.measure_text(lbl, self.font_small)
            pw = tw + 12
            hov = self._hover_in(x, y + 4, pw, 20)
            if idx == 0:
                self.fill_rrect(x, y + 4, pw, 20, 4, (48, 72, 96) if hov else (36, 52, 68))
            elif idx == 3 and has_clip:
                self.fill_rrect(x, y + 4, pw, 20, 4, (42, 82, 114) if hov else (30, 62, 88))
            elif hov:
                self.fill_rrect(x, y + 4, pw, 20, 4, C_HOVER)
            self.draw_text(lbl, x + pw // 2, y + 14, self.font_small, col, align="center_both")
            self._add_hit(x, y + 4, pw, 20, "ribbon", cid)
            x += pw + 4
            if idx in (0, 5):
                self.fill_rect(x, y + 6, 1, 16, C_DIVIDER)
                x += 5

        mw, _ = self.measure_text("[X] Menu", self.font_sbold)
        mx_btn = SCREEN_W - 10 - mw - 8
        if self._hover_in(mx_btn, y + 4, mw + 10, 20):
            self.fill_rrect(mx_btn, y + 4, mw + 10, 20, 4, C_HOVER)
        self.draw_text("[X] Menu", SCREEN_W - 10, y + 8, self.font_sbold, C_ACCENT, align="right")
        self._add_hit(mx_btn, y + 4, mw + 10, 20, "ribbon", "menu")

        # Clickable "?" Help button next to [X] Menu
        hx_btn = mx_btn - 26
        hhov = self._hover_in(hx_btn, y + 4, 22, 20)
        self.fill_rrect(hx_btn, y + 4, 22, 20, 4, (50, 70, 94) if hhov else (38, 44, 54))
        self.draw_rrect(hx_btn, y + 4, 22, 20, 4, C_ACCENT if hhov else C_BORDER)
        self.draw_text("?", hx_btn + 11, y + 14, self.font_bold, C_ACCENT, align="center_both")
        self._add_hit(hx_btn, y + 4, 22, 20, "ribbon", "help")

    def draw_address_bar(self):
        # Back / Forward / Up + Windows Breadcrumb Bar + Filter Box (y=56..85)
        y = 56
        self.fill_rect(0, y, SCREEN_W, 29, C_ADDR_BAR)
        self.fill_rect(0, y + 28, SCREEN_W, 1, C_DIVIDER)

        can_back = self.hist_idx > 0
        can_fwd = self.hist_idx < len(self.history) - 1
        can_up = self.current_path != VIRTUAL_THIS_PC
        for bx_n, sym, en, kind in (
            (7, "<", can_back, "nav_back"),
            (27, ">", can_fwd, "nav_fwd"),
            (47, "^", can_up, "nav_up"),
        ):
            if en and self._hover_in(bx_n, y + 4, 18, 20):
                self.fill_rrect(bx_n, y + 4, 18, 20, 4, C_HOVER)
            self.draw_text(sym, bx_n + 9, y + 14, self.font_bold, C_TEXT if en else C_TEXT_DIM, align="center_both")
            self._add_hit(bx_n, y + 4, 18, 20, kind)

        # Clickable Windows Breadcrumb Bar
        bx, bw = 72, 434
        self.fill_rrect(bx, y + 4, bw, 21, 4, C_ADDR_BOX)
        self.draw_rrect(bx, y + 4, bw, 21, 4, C_BORDER)
        self.draw_folder_icon(bx + 6, y + 7, 13)

        crumb_pairs = [("This PC", VIRTUAL_THIS_PC)]
        if self.current_path == "/":
            crumb_pairs.append(("Root (/)", "/"))
        elif self.current_path != VIRTUAL_THIS_PC:
            parts = [p for p in self.current_path.split("/") if p]
            acc = ""
            full_pairs = []
            for p in parts:
                acc += "/" + p
                full_pairs.append((p, acc))
            crumb_pairs.extend(full_pairs[-4:])

        cx = bx + 24
        max_cx = bx + bw - 8
        self.set_clip((bx + 22, y + 4, bw - 26, 21))
        for ci, (clbl, cpath) in enumerate(crumb_pairs):
            if cx >= max_cx:
                break
            tw, _ = self.measure_text(clbl, self.font_small)
            seg_w = min(tw + 6, max_cx - cx)
            if self._hover_in(cx - 2, y + 6, seg_w + 2, 17):
                self.fill_rrect(cx - 2, y + 6, seg_w + 2, 17, 3, (64, 70, 80))
            self.draw_text(clbl, cx + 1, y + 8, self.font_small, C_TEXT, max_w=seg_w)
            self._add_hit(cx - 2, y + 5, seg_w + 2, 19, "crumb", cpath)
            cx += seg_w + 2
            if ci < len(crumb_pairs) - 1 and cx + 10 < max_cx:
                self.draw_text(">", cx + 4, y + 14, self.font_small, C_TEXT_DIM, align="center_both")
                cx += 11
        self.set_clip(None)

        # Search / Filter box on right
        sx, sw = 512, SCREEN_W - 520
        fhov = self._hover_in(sx, y + 4, sw, 21)
        self.fill_rrect(sx, y + 4, sw, 21, 4, (54, 56, 62) if fhov else C_ADDR_BOX)
        self.draw_rrect(sx, y + 4, sw, 21, 4, C_ACCENT if (self.search_filter or fhov) else C_BORDER)
        stxt = self.search_filter if self.search_filter else "Filter..."
        self.draw_text(stxt, sx + 8, y + 8, self.font_small, C_ACCENT if self.search_filter else C_TEXT_DIM, max_w=sw - 14)
        self._add_hit(sx, y + 4, sw, 21, "filter")

    def draw_left_tree(self):
        x0, y0 = 0, self.TOP_Y
        w = self.TREE_W
        h = self.STATUS_Y - y0
        self.fill_rect(x0, y0, w, h, C_TREE_BG)
        split_hov = self.dragging_splitter or self._hover_in(w - 4, y0, 9, h)
        self.fill_rect(w, y0, 2 if split_hov else 1, h, C_ACCENT if split_hov else C_DIVIDER)
        self._add_hit(w - 4, y0, 9, h, "splitter")

        # Active pane top Fluent accent line
        if self.focus_pane == "tree":
            self.fill_rect(0, y0, w, 2, C_ACCENT)

        row_h = 24
        vis = (h - 6) // row_h
        n = len(self.tree_nodes)
        self.set_clip((0, y0 + 2, w - 6, h - 4))

        for row in range(vis):
            idx = self.tree_scroll + row
            if idx >= n:
                break
            nd = self.tree_nodes[idx]
            ry = y0 + 4 + row * row_h
            is_sel = (idx == self.tree_sel)
            is_cur = (nd["path"] == self.current_path and nd["kind"] != "pin")
            is_hov = self._hover_in(4, ry, w - 12, row_h - 2)
            is_drop = bool(self.drag_active and self.drag_drop_dir and nd["path"] == self.drag_drop_dir)

            if is_drop:
                d_col = C_AMBER if self.drag_ask_menu else C_GREEN
                self.fill_rrect(4, ry, w - 12, row_h - 2, 4, (44, 62, 48) if not self.drag_ask_menu else (64, 52, 30))
                self.draw_rrect(4, ry, w - 12, row_h - 2, 4, d_col)
            elif is_sel:
                bg = C_SEL_BG if self.focus_pane == "tree" else C_SEL_INACT
                self.fill_rrect(4, ry, w - 12, row_h - 2, 4, bg)
                if self.focus_pane == "tree":
                    self.fill_rect(5, ry + 4, 3, row_h - 10, C_ACCENT)
            elif is_hov:
                self.fill_rrect(4, ry, w - 12, row_h - 2, 4, C_HOVER)
            elif is_cur:
                self.fill_rrect(4, ry, w - 12, row_h - 2, 4, (34, 42, 50))

            indent = 8 + nd["depth"] * 12

            # Subtle vertical tree guide lines for nested folders
            for lvl in range(1, nd["depth"] + 1):
                gx = 8 + (lvl - 1) * 12 + 4
                self.draw_line(gx, ry, gx, ry + row_h - 1, (44, 48, 54))

            # Register row hit-rect first, then chevron hitbox on top (reversed search checks chevron first!)
            self._add_hit(4, ry, w - 12, row_h - 2, "tree_row", idx)

            # Expand / Collapse chevron (> or v)
            if nd["expandable"]:
                chev = "v" if nd["expanded"] else ">"
                ch_hov = self._hover_in(indent - 4, ry, 16, row_h - 2)
                self.draw_text(chev, indent + 4, ry + 11, self.font_sbold,
                               C_ACCENT if (is_sel or ch_hov) else C_TEXT_DIM, align="center_both")
                self._add_hit(indent - 4, ry, 16, row_h - 2, "tree_chev", idx)

            # Node icon
            ix = indent + 12
            kind = nd["kind"]
            if kind == "qa":
                self.draw_pin_icon(ix, ry + 4, 14)
            elif kind == "pc":
                self.draw_pc_icon(ix, ry + 4, 14)
            elif kind == "drive":
                self.draw_drive_icon(ix, ry + 4, 14, nd.get("dtype", "sd"))
            else:
                self.draw_folder_icon(ix, ry + 4, 14)

            tx = ix + 18
            col = C_TEXT if (is_sel or is_cur or nd["depth"] == 0) else C_TEXT_SUB
            fnt = self.font_sbold if nd["depth"] == 0 else self.font_small
            self.draw_text(nd["label"], tx, ry + 5, fnt, col, max_w=w - tx - 10)

        self.set_clip(None)

        # Tree scrollbar
        if n > vis:
            sb_x = w - 5
            sb_y = y0 + 4
            sb_h = h - 8
            self.fill_rect(sb_x, sb_y, 3, sb_h, (36, 36, 36))
            th = max(18, int(sb_h * vis / n))
            ty = sb_y + int((sb_h - th) * self.tree_scroll / max(1, n - vis))
            self.fill_rect(sb_x, ty, 3, th, C_ACCENT if self.focus_pane == "tree" else (88, 92, 98))

    def draw_right_files(self):
        x0 = self.TREE_W + 1
        y0 = self.TOP_Y
        w = SCREEN_W - x0
        h = self.STATUS_Y - y0
        self.fill_rect(x0, y0, w, h, C_FILES_BG)

        if self.focus_pane == "files":
            self.fill_rect(x0, y0, w, 2, C_ACCENT)

        items = self._visible_entries()
        n = len(items)

        # -------- THIS PC DRIVES OVERVIEW --------
        if self.current_path == VIRTUAL_THIS_PC:
            self.draw_text("Devices and drives", x0 + 14, y0 + 10, self.font_bold, C_TEXT_SUB)
            self.fill_rect(x0 + 14, y0 + 28, w - 28, 1, C_DIVIDER)
            card_h = 58
            for idx, drv in enumerate(items):
                ry = y0 + 36 + idx * (card_h + 6)
                if ry + card_h > self.STATUS_Y:
                    break
                sel = (idx == self.file_sel and self.focus_pane == "files")
                hov = self._hover_in(x0 + 14, ry, w - 28, card_h)
                self.fill_rrect(x0 + 14, ry, w - 28, card_h, 6, C_SEL_BG if sel else (C_HOVER if hov else (35, 37, 42)))
                if sel:
                    self.draw_rrect(x0 + 14, ry, w - 28, card_h, 6, C_SEL_BORDER)
                self._add_hit(x0 + 14, ry, w - 28, card_h, "file_item", idx)
                self.draw_drive_icon(x0 + 24, ry + 14, 28, drv.get("dtype", "sd"))
                self.draw_text(drv["name"], x0 + 62, ry + 8, self.font_bold, C_TEXT)

                # Authentic Windows blue/red drive usage progress bar
                bar_x, bar_y, bar_w, bar_h = x0 + 62, ry + 27, w - 94, 10
                self.fill_rect(bar_x, bar_y, bar_w, bar_h, (54, 58, 66))
                pct = drv["used"] / max(1, drv["total"])
                bcol = C_RED if pct > 0.85 else C_ACCENT_DARK
                self.fill_rect(bar_x, bar_y, max(2, int(bar_w * pct)), bar_h, bcol)
                self.draw_rect(bar_x, bar_y, bar_w, bar_h, (82, 86, 94))

                sub = f"{fmt_size(drv['free'])} free of {fmt_size(drv['total'])}"
                self.draw_text(sub, x0 + 62, ry + 41, self.font_small, C_TEXT_SUB)
            return

        vmode = VIEW_MODES[self.view_idx][0]

        if n == 0:
            self.draw_text("This folder is empty.", x0 + w // 2, y0 + 120, self.font_bold, C_TEXT_SUB, align="center")
            self.draw_text("Press [X] for New Folder or Paste.", x0 + w // 2, y0 + 142, self.font_small, C_TEXT_DIM, align="center")
            return

        # -------- MEDIUM ICONS GRID VIEW --------
        if vmode == "grid":
            cols, vis_rows = 4, 4
            cell_w = (w - 18) // cols
            cell_h = (h - 12) // vis_rows
            self.set_clip((x0, y0 + 2, w - 8, h - 4))
            for r in range(vis_rows):
                for c in range(cols):
                    idx = (self.file_scroll + r) * cols + c
                    if idx >= n:
                        break
                    ent = items[idx]
                    cx = x0 + 6 + c * cell_w
                    cy = y0 + 6 + r * cell_h
                    sel = (idx == self.file_sel)
                    checked = ent["path"] in self.selected_paths
                    hov = self._hover_in(cx + 2, cy + 2, cell_w - 4, cell_h - 4)
                    if sel:
                        self.fill_rrect(cx + 2, cy + 2, cell_w - 4, cell_h - 4, 6,
                                        C_SEL_BG if self.focus_pane == "files" else C_SEL_INACT)
                        if self.focus_pane == "files":
                            self.draw_rrect(cx + 2, cy + 2, cell_w - 4, cell_h - 4, 6, C_SEL_BORDER)
                    elif checked:
                        self.fill_rrect(cx + 2, cy + 2, cell_w - 4, cell_h - 4, 6, (34, 52, 68))
                    elif hov:
                        self.fill_rrect(cx + 2, cy + 2, cell_w - 4, cell_h - 4, 6, C_HOVER)

                    self._add_hit(cx + 2, cy + 2, cell_w - 4, cell_h - 4, "file_item", idx)
                    if checked or hov:
                        self.fill_rect(cx + 7, cy + 7, 12, 12, C_ACCENT_DARK if checked else (48, 52, 60))
                        self.draw_rect(cx + 7, cy + 7, 12, 12, C_ACCENT if checked else C_BORDER)
                        if checked:
                            self.draw_text("v", cx + 13, cy + 13, self.font_sbold, C_TEXT, align="center_both")
                        self._add_hit(cx + 5, cy + 5, 16, 16, "file_check", idx)

                    # Live image thumbnail or crisp vector icon
                    icon_y = cy + 10
                    if ent["kind"] == "image":
                        if not self._draw_inline_thumb(cx + (cell_w - 44) // 2, icon_y, 44, 44, ent["path"]):
                            self.draw_file_icon(cx + (cell_w - 34) // 2, icon_y + 6, ent["kind"], 34)
                    else:
                        self.draw_file_icon(cx + (cell_w - 34) // 2, icon_y + 6, ent["kind"], 34)

                    self.draw_text(ent["name"], cx + cell_w // 2, cy + cell_h - 20, self.font_small,
                                   C_TEXT if sel else C_TEXT_SUB, align="center", max_w=cell_w - 10)
            self.set_clip(None)
            tot_rows = (n + cols - 1) // cols
            if tot_rows > vis_rows:
                self._draw_right_scrollbar(y0 + 4, h - 8, self.file_scroll, vis_rows, tot_rows)
            return

        # -------- DETAILS / COMPACT LIST VIEW --------
        hdr_h = 22
        self.fill_rect(x0, y0 + 2, w, hdr_h, C_COL_HDR)
        self.fill_rect(x0, y0 + 2 + hdr_h, w, 1, C_DIVIDER)
        s_arrow = " v" if self.sort_desc else " ^"
        sm = SORT_MODES[self.sort_idx][0]
        type_x = x0 + max(130, w - 156)
        size_x = SCREEN_W - 14

        if self._hover_in(x0, y0 + 2, type_x - x0 - 4, hdr_h):
            self.fill_rect(x0, y0 + 2, type_x - x0 - 4, hdr_h, C_HOVER)
        if self._hover_in(type_x - 4, y0 + 2, (size_x - 62) - (type_x - 4), hdr_h):
            self.fill_rect(type_x - 4, y0 + 2, (size_x - 62) - (type_x - 4), hdr_h, C_HOVER)
        if self._hover_in(size_x - 62, y0 + 2, 72, hdr_h):
            self.fill_rect(size_x - 62, y0 + 2, 72, hdr_h, C_HOVER)

        self.draw_text("Name" + (s_arrow if sm == "name" else ""), x0 + 34, y0 + 7, self.font_sbold, C_TEXT_SUB)
        self.draw_text("Type" + (s_arrow if sm == "type" else ""), type_x, y0 + 7, self.font_sbold, C_TEXT_SUB)
        self.draw_text("Size" + (s_arrow if sm == "size" else ""), size_x, y0 + 7, self.font_sbold, C_TEXT_SUB, align="right")
        self._add_hit(x0, y0 + 2, type_x - x0 - 4, hdr_h, "col_sort", 0)
        self._add_hit(type_x - 4, y0 + 2, (size_x - 62) - (type_x - 4), hdr_h, "col_sort", 3)
        self._add_hit(size_x - 62, y0 + 2, 72, hdr_h, "col_sort", 1)

        row_h = 23 if vmode == "compact" else 29
        list_top = y0 + hdr_h + 4
        vis = (self.STATUS_Y - list_top - 2) // row_h

        self.set_clip((x0, list_top, w - 8, self.STATUS_Y - list_top))
        for row in range(vis):
            idx = self.file_scroll + row
            if idx >= n:
                break
            ent = items[idx]
            ry = list_top + row * row_h
            sel = (idx == self.file_sel)
            checked = ent["path"] in self.selected_paths
            hov = self._hover_in(x0 + 4, ry + 1, w - 14, row_h - 2)
            is_drop = bool(self.drag_active and self.drag_drop_dir and ent["path"] == self.drag_drop_dir)

            if is_drop:
                d_col = C_AMBER if self.drag_ask_menu else C_GREEN
                self.fill_rrect(x0 + 4, ry + 1, w - 14, row_h - 2, 4, (44, 62, 48) if not self.drag_ask_menu else (64, 52, 30))
                self.draw_rrect(x0 + 4, ry + 1, w - 14, row_h - 2, 4, d_col)
            elif sel:
                bg = C_SEL_BG if self.focus_pane == "files" else C_SEL_INACT
                self.fill_rrect(x0 + 4, ry + 1, w - 14, row_h - 2, 4, bg)
                if self.focus_pane == "files":
                    self.fill_rect(x0 + 5, ry + 4, 3, row_h - 8, C_ACCENT)
            elif checked:
                self.fill_rrect(x0 + 4, ry + 1, w - 14, row_h - 2, 4, (34, 52, 68))
            elif hov:
                self.fill_rrect(x0 + 4, ry + 1, w - 14, row_h - 2, 4, C_HOVER)
            elif row % 2 == 1:
                self.fill_rect(x0 + 4, ry + 1, w - 14, row_h - 2, (31, 31, 31))

            self._add_hit(x0 + 4, ry + 1, w - 14, row_h - 2, "file_item", idx)

            # Checkbox visible when selected, multi-selecting, or hovered
            show_chk = checked or bool(self.selected_paths) or hov
            if show_chk:
                self.fill_rect(x0 + 9, ry + (row_h - 11) // 2, 11, 11, C_ACCENT_DARK if checked else (44, 48, 56))
                self.draw_rect(x0 + 9, ry + (row_h - 11) // 2, 11, 11, C_ACCENT if checked else C_BORDER)
                if checked:
                    self.draw_text("v", x0 + 14, ry + row_h // 2, self.font_sbold, C_TEXT, align="center_both")
                self._add_hit(x0 + 6, ry + 1, 18, row_h - 2, "file_check", idx)
                ix = x0 + 25
            else:
                ix = x0 + 12

            if ent["kind"] == "image":
                th_sz = 23 if vmode == "details" else 17
                if self._draw_inline_thumb(ix, ry + (row_h - th_sz) // 2, th_sz, th_sz, ent["path"]):
                    tx = ix + th_sz + 6
                else:
                    self.draw_file_icon(ix, ry + (row_h - 15) // 2, ent["kind"], 15)
                    tx = ix + 20
            else:
                self.draw_file_icon(ix, ry + (row_h - 15) // 2, ent["kind"], 15)
                tx = ix + 20
            ty = ry + (row_h - 13) // 2
            is_cut = bool(self.clipboard and self.clipboard["mode"] == "cut" and ent["path"] in self.clipboard["paths"])
            name_col = C_TEXT_DIM if is_cut else (C_TEXT if sel or ent["is_dir"] else C_TEXT_SUB)
            self.draw_text(ent["name"], tx, ty, self.font_body if vmode == "details" else self.font_small,
                           name_col, max_w=max(60, type_x - tx - 8))
            self.draw_text(ent["type_label"], type_x, ty + 1, self.font_small, C_TEXT_DIM,
                           max_w=max(46, (size_x - 58) - type_x))
            if not ent["is_dir"]:
                self.draw_text(fmt_size(ent["size"]), size_x, ty + 1, self.font_small, C_TEXT_SUB, align="right")

        self.set_clip(None)
        if n > vis:
            self._draw_right_scrollbar(list_top, self.STATUS_Y - list_top - 4, self.file_scroll, vis, n)

    def _draw_inline_thumb(self, x: int, y: int, bw: int, bh: int, path: str) -> bool:
        """Render a crisp framed inline image thumbnail; returns False while loading."""
        th = self.thumbs.get(path)
        if not th:
            return False
        tex, tw, th_h = th
        self.fill_rect(x, y, bw, bh, (52, 56, 66))
        inner_w, inner_h = max(1, bw - 2), max(1, bh - 2)
        sc = min(inner_w / max(1, tw), inner_h / max(1, th_h))
        dw, dh = max(1, int(round(tw * sc))), max(1, int(round(th_h * sc)))
        dst = SDL_Rect(x + 1 + (inner_w - dw) // 2, y + 1 + (inner_h - dh) // 2, dw, dh)
        sdl.SDL_RenderCopy(self.rend, tex, None, ctypes.byref(dst))
        self.draw_rect(x, y, bw, bh, (82, 88, 100))
        return True

    def _draw_right_scrollbar(self, top_y: int, track_h: int, scroll: int, vis: int, total: int):
        sb_x = SCREEN_W - 6
        self.fill_rect(sb_x, top_y, 4, track_h, (38, 38, 38))
        th = max(18, int(track_h * vis / max(1, total)))
        ty = top_y + int((track_h - th) * scroll / max(1, total - vis))
        self.fill_rect(sb_x, ty, 4, th, C_ACCENT if self.focus_pane == "files" else (90, 94, 102))

    def draw_status_and_footer(self):
        # Windows Status Bar (y=434..456)
        y = self.STATUS_Y
        self.fill_rect(0, y, SCREEN_W, 22, C_STATUS_BG)
        self.fill_rect(0, y, SCREEN_W, 1, C_DIVIDER)

        vis = self._visible_entries()
        parts = [f"{len(vis)} items"]
        if self.selected_paths:
            parts.append(f"{len(self.selected_paths)} selected")
        if self.clipboard:
            parts.append(f"Clip: {len(self.clipboard['paths'])} ({self.clipboard['mode'].upper()})")
        if self.audio_name:
            parts.append(f"Playing: {self.audio_name[:18]}")
        elif self.current_path != VIRTUAL_THIS_PC:
            try:
                free_b = shutil.disk_usage(self.current_path).free
                parts.append(f"Free: {fmt_size(free_b)}")
            except OSError:
                pass
        self.draw_text("   |   ".join(parts), 10, y + 5, self.font_small, C_TEXT_SUB, max_w=490)

        if self.mouse_slow:
            self.draw_text("SLOW CURSOR (B+Stick)", SCREEN_W - 10, y + 5, self.font_sbold, C_AMBER, align="right")
        else:
            pane_lbl = "PANE: TREE" if self.focus_pane == "tree" else "PANE: FILES"
            self.draw_text(pane_lbl, SCREEN_W - 10, y + 5, self.font_sbold, C_ACCENT, align="right")

        # Gamepad Controls Footer (y=456..480)
        fy = self.FOOTER_Y
        self.fill_rect(0, fy, SCREEN_W, 24, C_FOOTER_BG)
        self.fill_rect(0, fy, SCREEN_W, 1, (44, 44, 44))

        if self.mouse_active and self.mouse_visible:
            hints = [
                ("Stick", "Mouse"), ("B+Stick", "Slow"), ("A", "Click/Dbl"),
                ("X", "R-Click"), ("R-Stick", "Scroll"), ("D-Pad", "Nav"), ("B", "Up/Back"),
            ]
        elif self.focus_pane == "tree":
            hints = [("A/R", "Expand"), ("L", "Collapse"), ("R1", "Files"), ("X", "Menu"), ("Stick", "Mouse"), ("SEL", "View"), ("B", "Quit")]
        else:
            hints = [("A", "Open"), ("Y", "Select"), ("X", "Actions"), ("L1", "Tree"), ("Stick", "Mouse"), ("SEL", "View"), ("B", "Up")]
        x = 8
        for k, lbl in hints:
            kw, _ = self.measure_text(k, self.font_sbold)
            pw = kw + 8
            self.fill_rrect(x, fy + 4, pw, 16, 3, (44, 48, 56))
            self.draw_text(k, x + pw // 2, fy + 12, self.font_sbold, C_ACCENT, align="center_both")
            x += pw + 4
            lw = self.draw_text(lbl, x, fy + 6, self.font_small, C_TEXT_SUB)
            x += lw + 9

    # -----------------------------------------------------------------------
    # Modals & Built-In Viewers
    # -----------------------------------------------------------------------
    def draw_menu_modal(self):
        self.fill_rect(0, 28, SCREEN_W, SCREEN_H - 28, (0, 0, 0), 155)
        n = len(self.menu_items)
        vis = min(n, 11)
        row_h = 30
        mw = 310
        mh = 38 + vis * row_h + 10
        mx = (SCREEN_W - mw) // 2
        my = max(36, (SCREEN_H - mh) // 2)
        self.fill_rrect(mx, my, mw, mh, 8, (36, 36, 38))
        self.draw_rrect(mx, my, mw, mh, 8, C_BORDER)
        self._add_hit(mx, my, mw, mh, "menu_box")
        self.draw_text("File Explorer Actions", mx + 14, my + 10, self.font_h1, C_TEXT)
        self.fill_rect(mx + 10, my + 32, mw - 20, 1, C_DIVIDER)

        scroll = max(0, min(self.menu_idx - vis + 1, n - vis)) if self.menu_idx >= vis else 0
        for row in range(vis):
            idx = scroll + row
            act, lbl = self.menu_items[idx]
            ry = my + 38 + row * row_h
            sel = (idx == self.menu_idx)
            if sel:
                self.fill_rrect(mx + 8, ry, mw - 16, row_h - 3, 5, C_SEL_BG)
                self.fill_rect(mx + 9, ry + 5, 3, row_h - 13, C_ACCENT)
            col = C_RED if act in ("delete", "quit") and sel else (C_ACCENT if act == "paste" else (C_TEXT if sel else C_TEXT_SUB))
            self.draw_text(lbl, mx + 20, ry + 7, self.font_body if not sel else self.font_bold, col, max_w=mw - 34)
            self._add_hit(mx + 8, ry, mw - 16, row_h - 3, "menu_item", idx)

    def draw_confirm_modal(self):
        self.fill_rect(0, 28, SCREEN_W, SCREEN_H - 28, (0, 0, 0), 175)
        mw, mh = 380, 150
        mx, my = (SCREEN_W - mw) // 2, (SCREEN_H - mh) // 2
        self.fill_rrect(mx, my, mw, mh, 8, (36, 36, 38))
        self.draw_rrect(mx, my, mw, mh, 8, C_RED)
        self._add_hit(mx, my, mw, mh, "confirm_box")
        self.draw_text(self.confirm_title, mx + 18, my + 16, self.font_h1, C_RED)
        for i, line in enumerate(self.confirm_lines[:2]):
            self.draw_text(line, mx + 18, my + 46 + i * 20, self.font_body, C_TEXT_SUB, max_w=mw - 36)

        by = my + mh - 44
        # Cancel / Confirm buttons
        self.fill_rrect(mx + 56, by, 120, 30, 5, C_SEL_BG if not self.confirm_yes_sel else (50, 52, 58))
        if not self.confirm_yes_sel:
            self.draw_rrect(mx + 56, by, 120, 30, 5, C_ACCENT)
        self.draw_text("Cancel", mx + 116, by + 15, self.font_bold, C_TEXT, align="center_both")
        self._add_hit(mx + 56, by, 120, 30, "confirm_btn", False)

        self.fill_rrect(mx + 204, by, 120, 30, 5, (150, 36, 44) if self.confirm_yes_sel else (50, 52, 58))
        if self.confirm_yes_sel:
            self.draw_rrect(mx + 204, by, 120, 30, 5, C_RED)
        self.draw_text("Confirm", mx + 264, by + 15, self.font_bold, C_TEXT, align="center_both")
        self._add_hit(mx + 204, by, 120, 30, "confirm_btn", True)

    def draw_properties_modal(self):
        self.fill_rect(0, 28, SCREEN_W, SCREEN_H - 28, (0, 0, 0), 165)
        mw, mh = 420, 72 + len(self.prop_lines) * 26
        mx, my = (SCREEN_W - mw) // 2, (SCREEN_H - mh) // 2
        self.fill_rrect(mx, my, mw, mh, 8, (36, 36, 38))
        self.draw_rrect(mx, my, mw, mh, 8, C_ACCENT)
        self._add_hit(mx, my, mw, mh, "prop_box")
        self.draw_text("Properties", mx + 18, my + 14, self.font_h1, C_TEXT)
        self.fill_rect(mx + 14, my + 38, mw - 28, 1, C_DIVIDER)
        for i, (k, v) in enumerate(self.prop_lines):
            ry = my + 48 + i * 26
            self.draw_text(k + ":", mx + 18, ry, self.font_bold, C_TEXT_SUB)
            self.draw_text(v, mx + 118, ry, self.font_body, C_TEXT, max_w=mw - 134)
        self.draw_text("[A / B] Close", mx + mw // 2, my + mh - 16, self.font_sbold, C_ACCENT, align="center_both")
        self._add_hit(mx + mw // 2 - 60, my + mh - 28, 120, 24, "prop_close")

    def draw_help_modal(self):
        self.fill_rect(0, 28, SCREEN_W, SCREEN_H - 28, (0, 0, 0), 180)
        mw, mh = 568, 396
        mx, my = (SCREEN_W - mw) // 2, max(36, (SCREEN_H - mh) // 2)
        self.fill_rrect(mx, my, mw, mh, 8, (32, 34, 40))
        self.draw_rrect(mx, my, mw, mh, 8, C_ACCENT)
        self._add_hit(mx, my, mw, mh, "help_box")

        # Title + Close button
        self.draw_text("File Explorer — Help & Controls Guide", mx + 16, my + 12, self.font_h1, C_TEXT)
        cx_btn = mx + mw - 66
        chov = self._hover_in(cx_btn, my + 8, 54, 22, allow_under_modal=True)
        self.fill_rrect(cx_btn, my + 8, 54, 22, 4, (140, 42, 48) if chov else (54, 56, 64))
        self.draw_text("Close", cx_btn + 27, my + 19, self.font_sbold, C_TEXT, align="center_both")
        self._add_hit(cx_btn, my + 8, 54, 22, "help_close")

        # 4 Clickable Category Tabs
        tab_y = my + 38
        tab_w = (mw - 32 - 3 * 6) // len(HELP_TABS)
        for ti, (tname, _) in enumerate(HELP_TABS):
            tx = mx + 16 + ti * (tab_w + 6)
            act = (ti == self.help_tab)
            thov = self._hover_in(tx, tab_y, tab_w, 24, allow_under_modal=True)
            self.fill_rrect(tx, tab_y, tab_w, 24, 5, C_SEL_BG if act else (C_HOVER if thov else (42, 44, 52)))
            if act:
                self.draw_rrect(tx, tab_y, tab_w, 24, 5, C_ACCENT)
            self.draw_text(tname, tx + tab_w // 2, tab_y + 12, self.font_sbold if act else self.font_small,
                           C_ACCENT if act else C_TEXT_SUB, align="center_both")
            self._add_hit(tx, tab_y, tab_w, 24, "help_tab", ti)

        self.fill_rect(mx + 14, tab_y + 30, mw - 28, 1, C_DIVIDER)

        # Rows for active tab
        rows = HELP_TABS[self.help_tab][1]
        row_h = 26
        list_y = tab_y + 36
        vis = 11
        for i in range(vis):
            idx = self.help_scroll + i
            if idx >= len(rows):
                break
            k_lbl, desc = rows[idx]
            ry = list_y + i * row_h
            if i % 2 == 1:
                self.fill_rrect(mx + 14, ry, mw - 28, row_h - 2, 4, (37, 40, 47))
            # Key badge pill
            self.fill_rrect(mx + 18, ry + 3, 122, 18, 4, (40, 54, 72))
            self.draw_text(k_lbl, mx + 79, ry + 12, self.font_sbold, C_ACCENT, align="center_both", max_w=114)
            # Plain-English description
            self.draw_text(desc, mx + 150, ry + 5, self.font_small, C_TEXT, max_w=mw - 168)

        # Footer hint inside Help modal
        self.fill_rect(mx + 14, my + mh - 30, mw - 28, 1, C_DIVIDER)
        self.draw_text("[L1/R1 or Left/Right] Switch Tab   [Up/Down] Scroll   [B] Close",
                       mx + mw // 2, my + mh - 15, self.font_sbold, C_TEXT_SUB, align="center_both")

    def draw_progress_modal(self):
        self.fill_rect(0, 28, SCREEN_W, SCREEN_H - 28, (0, 0, 0), 175)
        mw, mh = 390, 124
        mx, my = (SCREEN_W - mw) // 2, (SCREEN_H - mh) // 2
        self.fill_rrect(mx, my, mw, mh, 8, (36, 36, 38))
        self.draw_rrect(mx, my, mw, mh, 8, C_ACCENT)
        with self.op_lock:
            title, detail, done, total = self.op_title, self.op_detail, self.op_done, self.op_total
        self.draw_text(title, mx + 18, my + 16, self.font_h1, C_TEXT)
        self.draw_text(detail, mx + 18, my + 44, self.font_small, C_TEXT_SUB, max_w=mw - 36)
        bx, by, bw, bh = mx + 18, my + 74, mw - 36, 16
        self.fill_rect(bx, by, bw, bh, (52, 54, 60))
        pct = max(0.05, min(1.0, done / max(1, total)))
        self.fill_rect(bx, by, int(bw * pct), bh, C_GREEN)
        self.draw_rect(bx, by, bw, bh, C_BORDER)

    def draw_osk_modal(self):
        # Docked bottom keyboard drawer (40% default = 192px, resizable via top splitter gripper!)
        mh = max(144, min(360, self.osk_h))
        my = SCREEN_H - mh
        mw = SCREEN_W
        mx = 0

        # Subtle backdrop dim only when not editing live code/image above
        if self.osk_return_modal is None:
            self.fill_rect(0, 28, SCREEN_W, max(0, my - 28), (0, 0, 0), 95)

        # Drawer surface
        self.fill_rect(mx, my, mw, mh, (26, 28, 34))
        self._add_hit(mx, my, mw, mh, "osk_box")

        # -------- TOP SPLITTER GRIPPER BAR (drag up/down to resize keyboard!) --------
        grip_h = 16 if self.osk_inline else 11
        grip_hov = self.dragging_osk_splitter or self._hover_in(0, my - 4, SCREEN_W, grip_h + 6, allow_under_modal=True)
        self.fill_rect(0, my, SCREEN_W, grip_h, (42, 48, 60) if grip_hov else (34, 36, 44))
        self.fill_rect(0, my, SCREEN_W, 2 if grip_hov else 1, C_ACCENT if grip_hov else C_BORDER)
        gx = (SCREEN_W - 52) // 2
        self.fill_rrect(gx, my + (grip_h - 4) // 2, 52, 4, 2, C_ACCENT if grip_hov else (112, 118, 132))
        self._add_hit(0, my - 4, SCREEN_W, grip_h + 6, "osk_splitter")

        if self.osk_inline:
            # INLINE CODE EDITING MODE: No duplicate text field! Edit live directly in the code above!
            mode_lbl = "SYM" if self.osk_sym else ("CAPS" if self.osk_caps else "abc")
            mode_col = C_ACCENT if self.osk_sym else (C_AMBER if self.osk_caps else C_TEXT_SUB)
            st_txt = f"Ln {self.ed_cur_line + 1}, Col {self.ed_cur_col + 1}  •  {mode_lbl}"
            self.draw_text(st_txt, 10, my + 2, self.font_sbold, mode_col)

            if self.dragging_osk_splitter:
                pct = int(round(mh * 100.0 / SCREEN_H))
                self.draw_text(f"{pct}%", SCREEN_W - 36, my + 2, self.font_sbold, C_ACCENT, align="right")

            # Compact hide-keyboard "×" on right of gripper bar
            close_x = SCREEN_W - 26
            chov = self._hover_in(close_x, my + 1, 20, grip_h - 2, allow_under_modal=True)
            if chov:
                self.fill_rrect(close_x, my + 1, 20, grip_h - 2, 3, (150, 42, 48))
            self.draw_text("×", close_x + 10, my + grip_h // 2, self.font_sbold, C_TEXT, align="center_both")
            self._add_hit(close_x, my, 24, grip_h, "osk_close")

            ky = my + grip_h + 4
        else:
            # DIALOG PROMPT MODE (Rename / New Folder / Filter / Save As): compact input box
            if self.dragging_osk_splitter:
                pct = int(round(mh * 100.0 / SCREEN_H))
                self.draw_text(f"{pct}%", SCREEN_W - 10, my + 5, self.font_sbold, C_ACCENT, align="right")

            in_y = my + grip_h + 3
            in_h = 22 if mh < 230 else 28
            tw_t, _ = self.measure_text(self.osk_title, self.font_sbold)
            title_w = min(140, tw_t + 10)
            self.draw_text(self.osk_title, 8, in_y + (in_h - 11) // 2, self.font_sbold, C_ACCENT, max_w=title_w)

            close_x = SCREEN_W - 30
            chov = self._hover_in(close_x, in_y, 22, in_h, allow_under_modal=True)
            self.fill_rrect(close_x, in_y, 22, in_h, 4, (150, 42, 48) if chov else (48, 50, 58))
            self.draw_text("×", close_x + 11, in_y + in_h // 2, self.font_bold, C_TEXT, align="center_both")
            self._add_hit(close_x, in_y, 22, in_h, "osk_close")

            mode_lbl = "SYM" if self.osk_sym else ("CAPS" if self.osk_caps else "abc")
            mode_col = C_ACCENT if self.osk_sym else (C_AMBER if self.osk_caps else C_TEXT_DIM)
            mode_x = close_x - 42
            self.fill_rrect(mode_x, in_y, 38, in_h, 4, (38, 44, 56))
            self.draw_text(mode_lbl, mode_x + 19, in_y + in_h // 2, self.font_sbold, mode_col, align="center_both")

            ib_x = 12 + title_w
            ib_w = max(120, mode_x - ib_x - 6)
            self.fill_rrect(ib_x, in_y, ib_w, in_h, 4, (18, 20, 24))
            self.draw_rrect(ib_x, in_y, ib_w, in_h, 4, C_ACCENT)
            cur = "_" if int(time.time() * 2) % 2 == 0 else ""
            disp_txt = self.osk_text + cur
            fnt_in = self.font_mono if self.osk_max_len > 60 else self.font_bold
            max_in_w = ib_w - 14
            tw, _ = self.measure_text(disp_txt, fnt_in)
            if tw > max_in_w:
                while len(disp_txt) > 8:
                    disp_txt = disp_txt[1:]
                    tw2, _ = self.measure_text("..." + disp_txt, fnt_in)
                    if tw2 <= max_in_w:
                        disp_txt = "..." + disp_txt
                        break
            self.draw_text(disp_txt, ib_x + 7, in_y + (in_h - 12) // 2, fnt_in, C_TEXT)
            ky = in_y + in_h + 4

        # -------- 5 RESPONSIVE KEY ROWS --------
        rows = self._osk_active_rows()
        hint_h = 16
        avail_h = max(85, (SCREEN_H - hint_h - 2) - ky)
        gap_y = 3 if avail_h < 180 else 5
        kh = max(16, (avail_h - (len(rows) - 1) * gap_y) // len(rows))
        key_font = self.font_key if kh >= 30 else (self.font_bold if kh >= 21 else self.font_sbold)

        for r_i, row in enumerate(rows):
            cols = len(row)
            gap_x = 4
            kw = (SCREEN_W - 16 - (cols - 1) * gap_x) // cols
            ry = ky + r_i * (kh + gap_y)
            for c_i, ch in enumerate(row):
                kx = 8 + c_i * (kw + gap_x)
                sel = (r_i == self.osk_row and c_i == self.osk_col)
                if sel:
                    bg = C_ACCENT_DARK
                elif ch in ("OK", "ENTER"):
                    bg = (28, 92, 54)
                elif ch in ("SYM", "ABC", "TAB"):
                    bg = (52, 62, 82)
                else:
                    bg = (46, 48, 55)
                self.fill_rrect(kx, ry, kw, kh, 4, bg)
                if sel:
                    self.draw_rrect(kx, ry, kw, kh, 4, C_ACCENT)
                disp = ch.upper() if (self.osk_caps and not self.osk_sym and len(ch) == 1) else ch
                self.draw_text(disp, kx + kw // 2, ry + kh // 2, key_font, C_TEXT, align="center_both")
                self._add_hit(kx, ry, kw, kh, "osk_key", (r_i, c_i))

        hint_txt = (
            "[A] Type  [Y] Bksp  [X] Caps  [L1/R1] Sym  [L2/R2] Caret  [START] Save  [B] Hide"
            if self.osk_inline else
            "[A] Type  [Y] Bksp  [X] Caps  [L1/R1] Sym  [START] OK  [B] Cancel  |  Drag top bar to resize"
        )
        self.draw_text(hint_txt, SCREEN_W // 2, SCREEN_H - 9, self.font_small, C_TEXT_DIM, align="center_both")


    def draw_drag_overlay(self):
        if not self.drag_active or not self.drag_paths:
            return
        mx, my = int(self.mouse_x), int(self.mouse_y)
        n_it = len(self.drag_paths)
        lbl = f"{n_it} items" if n_it > 1 else os.path.basename(self.drag_paths[0].rstrip("/"))
        if self.drag_drop_dir:
            if self.drag_ask_menu:
                act_lbl = f"Drop Menu -> {self.drag_drop_label}"
                bcol = C_AMBER
            else:
                act_lbl = f"+ Copy to {self.drag_drop_label}"
                bcol = C_GREEN
        else:
            act_lbl = "A+X: Drop Menu" if self.drag_ask_menu else "Drop on folder to Copy"
            bcol = C_ACCENT

        w1, _ = self.measure_text(lbl, self.font_bold)
        w2, _ = self.measure_text(act_lbl, self.font_sbold)
        pw = min(230, max(w1, w2) + 28)
        ph = 38
        px = min(SCREEN_W - pw - 6, mx + 14)
        py = min(SCREEN_H - ph - 6, my + 12)
        self.fill_rrect(px, py, pw, ph, 6, (24, 30, 40), 236)
        self.draw_rrect(px, py, pw, ph, 6, bcol, 240)
        self.draw_text(lbl, px + 10, py + 4, self.font_bold, C_TEXT, max_w=pw - 16)
        self.draw_text(act_lbl, px + 10, py + 20, self.font_sbold, bcol, max_w=pw - 16)

    def draw_toast(self):
        if time.time() < self.toast_until and self.toast_msg:
            tw, _ = self.measure_text(self.toast_msg, self.font_bold)
            pw = min(SCREEN_W - 40, tw + 28)
            px = (SCREEN_W - pw) // 2
            py = self.STATUS_Y - 36
            self.fill_rrect(px, py, pw, 28, 6, (22, 32, 44), 240)
            self.draw_rrect(px, py, pw, 28, 6, C_ACCENT, 230)
            self.draw_text(self.toast_msg, SCREEN_W // 2, py + 14, self.font_bold, C_ACCENT, align="center_both")

    def draw_mouse_cursor(self):
        if not self.mouse_visible:
            return
        mx, my = int(self.mouse_x), int(self.mouse_y)

        # Precision Slow-Mode ring & micro-badge when holding B + Stick
        if self.mouse_slow:
            gfx.circleRGBA(self.rend, mx, my, 10, 252, 185, 65, 220)
            gfx.circleRGBA(self.rend, mx, my, 11, 96, 205, 255, 130)
            bx = min(SCREEN_W - 44, mx + 14)
            by = min(SCREEN_H - 18, my + 16)
            self.fill_rrect(bx, by, 38, 15, 3, (26, 30, 38), 235)
            self.draw_rrect(bx, by, 38, 15, 3, C_AMBER, 220)
            self.draw_text("SLOW", bx + 19, by + 7, self.font_sbold, C_AMBER, align="center_both")

        over_split = self.dragging_splitter or (
            self.modal is None and self.TOP_Y <= my < self.STATUS_Y and abs(mx - self.TREE_W) <= 4
        )
        osk_top = SCREEN_H - max(144, min(360, self.osk_h))
        over_vsplit = self.dragging_osk_splitter or (
            self.modal == "osk" and abs(my - (osk_top + 4)) <= 8
        )
        if over_vsplit and self.cursor_vres_tex:
            cw, ch = self.cursor_vres_sz
            dst = SDL_Rect(mx - cw // 2, my - ch // 2, cw, ch)
            sdl.SDL_RenderCopy(self.rend, self.cursor_vres_tex, None, ctypes.byref(dst))
        elif over_split and self.cursor_hres_tex:
            cw, ch = self.cursor_hres_sz
            dst = SDL_Rect(mx - cw // 2, my - ch // 2, cw, ch)
            sdl.SDL_RenderCopy(self.rend, self.cursor_hres_tex, None, ctypes.byref(dst))
        elif self.cursor_arrow_tex:
            cw, ch = self.cursor_arrow_sz
            dst = SDL_Rect(mx, my, cw, ch)
            sdl.SDL_RenderCopy(self.rend, self.cursor_arrow_tex, None, ctypes.byref(dst))

