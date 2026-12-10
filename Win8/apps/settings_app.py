#!/usr/bin/env python3
"""Windows 8 Personalization Settings (Themes, Wallpaper, Screensaver, Dual-Boot) & All Apps."""

import os
import time

from apps.base import BaseMetroApp, MetroAppRegistry, draw_metro_header
from metro_gfx import SCREEN_W, SCREEN_H, WIN8_THEMES
from screensavers import (
    SCREENSAVER_LIST, MAZE_STYLES, TEXT3D_PRESETS, TEXT3D_STYLES, TEXT3D_COLORS,
    TIMEOUT_OPTIONS, SPEED_OPTIONS,
)

BG_IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".webp", ".gif")

TEXT3D_OSK_ROWS = [
    list("1234567890"),
    list("QWERTYUIOP"),
    list("ASDFGHJKL-"),
    list("ZXCVBNM!.:"),
    ["SPACE", "BKSP", "CLEAR", "CANCEL", "SAVE"],
]


@MetroAppRegistry.register
class MetroSettingsApp(BaseMetroApp):
    app_id = "settings"

    def __init__(self, shell):
        self.shell = shell
        self.sel = 0
        self.tab = 0        # 0=Themes & Wallpaper, 1=Screen Saver
        self.ss_row = 0
        self.hits = []
        # Built-in Metro Path & Image Browser + 3D Text Custom OSK
        self.mode = "main"  # "main" | "browser" | "osk"
        self.osk_buf = ""
        self.osk_r = 1
        self.osk_c = 0
        self.cur_dir = "/mnt/mmc" if os.path.isdir("/mnt/mmc") else "/"
        self.items = []     # [("up"|"dir"|"img", label, full_path)]
        self.b_sel = 0
        self.b_scroll = 0

    def on_open(self):
        self.sel = self.shell.theme_idx
        self.mode = "main"

    def _open_browser(self):
        self.mode = "browser"
        start_dir = ""
        if self.shell.bg_image_path and os.path.isfile(self.shell.bg_image_path):
            start_dir = os.path.dirname(self.shell.bg_image_path)
        if not start_dir or not os.path.isdir(start_dir):
            if os.path.isdir("/mnt/mmc/Wallpaper"):
                start_dir = "/mnt/mmc/Wallpaper"
            elif os.path.isdir("/mnt/mmc"):
                start_dir = "/mnt/mmc"
            else:
                start_dir = "/"
        self._load_dir(start_dir)

    def _load_dir(self, path: str):
        path = os.path.abspath(path)
        if not os.path.isdir(path):
            path = "/"
        self.cur_dir = path
        dirs, imgs = [], []
        try:
            for fn in os.listdir(path):
                if fn.startswith("."):
                    continue
                fp = os.path.join(path, fn)
                if os.path.isdir(fp):
                    dirs.append(("dir", fn, fp))
                elif fn.lower().endswith(BG_IMAGE_EXTS):
                    imgs.append(("img", fn, fp))
        except OSError:
            pass
        dirs.sort(key=lambda x: x[1].lower())
        imgs.sort(key=lambda x: x[1].lower())
        items = []
        parent = os.path.dirname(path)
        if parent and parent != path:
            items.append(("up", "..  (Parent Folder)", parent))
        items.extend(dirs)
        items.extend(imgs)
        self.items = items
        self.b_sel = 0
        self.b_scroll = 0
        if self.shell.bg_image_path:
            for i, (_, _, fp) in enumerate(items):
                if fp == self.shell.bg_image_path:
                    self.b_sel = i
                    break

    def _activate_browser_item(self, idx: int):
        if not (0 <= idx < len(self.items)):
            return
        kind, lbl, fp = self.items[idx]
        if kind in ("up", "dir"):
            self._load_dir(fp)
        elif kind == "img":
            self.shell.bg_image_path = fp
            self.shell.save_state()
            self.mode = "main"
            self.shell.show_toast(f"Background: {os.path.basename(fp)}")

    def _ss_step(self, row: int, delta: int):
        cfg = self.shell.ss_cfg
        if row == 0:
            keys = [k for k, _ in SCREENSAVER_LIST]
            i = keys.index(cfg.get("kind", "maze3d")) if cfg.get("kind", "maze3d") in keys else 0
            cfg["kind"] = keys[(i + delta) % len(keys)]
        elif row == 1:
            vals = [v for v, _ in TIMEOUT_OPTIONS]
            i = vals.index(cfg.get("timeout", 120)) if cfg.get("timeout", 120) in vals else 2
            cfg["timeout"] = vals[(i + delta) % len(vals)]
        elif row == 2:
            vals = [v for v, _ in SPEED_OPTIONS]
            cur = float(cfg.get("speed", 1.0))
            i = min(range(len(vals)), key=lambda idx: abs(vals[idx] - cur))
            cfg["speed"] = vals[(i + delta) % len(vals)]
        elif row == 3:
            keys = [k for k, _ in MAZE_STYLES]
            i = keys.index(cfg.get("maze_style", "brick_swirl")) if cfg.get("maze_style") in keys else 0
            cfg["maze_style"] = keys[(i + delta) % len(keys)]
        elif row == 4:
            cur = cfg.get("text3d", "Windows 8")
            i = TEXT3D_PRESETS.index(cur) if cur in TEXT3D_PRESETS else 0
            cfg["text3d"] = TEXT3D_PRESETS[(i + delta) % len(TEXT3D_PRESETS)]
        elif row == 5:
            cur = cfg.get("text3d_style", "Spin")
            i = TEXT3D_STYLES.index(cur) if cur in TEXT3D_STYLES else 0
            cfg["text3d_style"] = TEXT3D_STYLES[(i + delta) % len(TEXT3D_STYLES)]
        elif row == 6:
            keys = [k for k, _ in TEXT3D_COLORS]
            cur = cfg.get("text3d_color", "rainbow")
            i = keys.index(cur) if cur in keys else 0
            cfg["text3d_color"] = keys[(i + delta) % len(keys)]
        self.shell.save_state()

    def _open_text3d_osk(self):
        self.osk_buf = (self.shell.ss_cfg.get("text3d", "Windows 8") or "").strip()[:16]
        self.osk_r = 1
        self.osk_c = 0
        self.mode = "osk"

    def _press_osk_key(self, key: str):
        if key == "SAVE":
            txt = self.osk_buf.strip()[:16] or "Windows 8"
            self.shell.ss_cfg["text3d"] = txt
            self.shell.save_state()
            self.mode = "main"
            self.shell.show_toast(f"3D Text set to: {txt}")
        elif key == "CANCEL":
            self.mode = "main"
        elif key == "CLEAR":
            self.osk_buf = ""
        elif key == "BKSP":
            self.osk_buf = self.osk_buf[:-1]
        elif key == "SPACE":
            if len(self.osk_buf) < 16:
                self.osk_buf += " "
        else:
            if len(self.osk_buf) < 16:
                self.osk_buf += key

    def _preview_ss(self):
        k = self.shell.ss_cfg.get("kind", "maze3d")
        if k == "off":
            k = "maze3d"
        self.shell.screensaver.start(k)

    def on_dpad(self, dx, dy):
        if self.mode == "osk":
            if dy != 0:
                self.osk_r = (self.osk_r + dy) % len(TEXT3D_OSK_ROWS)
                self.osk_c = min(self.osk_c, len(TEXT3D_OSK_ROWS[self.osk_r]) - 1)
            if dx != 0:
                self.osk_c = (self.osk_c + dx) % len(TEXT3D_OSK_ROWS[self.osk_r])
        elif self.mode == "browser":
            if self.items:
                if dy != 0:
                    self.b_sel = (self.b_sel + dy) % len(self.items)
                elif dx != 0:
                    self.b_sel = max(0, min(len(self.items) - 1, self.b_sel + dx * 6))
        elif self.tab == 1:
            if dy != 0:
                self.ss_row = (self.ss_row + dy) % 7
            if dx != 0:
                self._ss_step(self.ss_row, dx)
        else:
            if dx != 0:
                self.sel = (self.sel + dx) % len(WIN8_THEMES)
            elif dy != 0:
                self.sel = (self.sel + dy * 3) % len(WIN8_THEMES)

    def on_button(self, btn):
        if self.mode == "osk":
            if btn == "A":
                self._press_osk_key(TEXT3D_OSK_ROWS[self.osk_r][self.osk_c])
            elif btn == "B":
                self.mode = "main"
            elif btn == "X":
                self._press_osk_key("BKSP")
            elif btn == "Y":
                self._press_osk_key("SAVE")
            return

        if self.mode == "browser":
            if btn == "B":
                parent = os.path.dirname(self.cur_dir)
                if parent and parent != self.cur_dir:
                    self._load_dir(parent)
                else:
                    self.mode = "main"
            elif btn == "A":
                self._activate_browser_item(self.b_sel)
            elif btn == "L1":
                self.b_sel = max(0, self.b_sel - 8)
            elif btn == "R1":
                if self.items:
                    self.b_sel = min(len(self.items) - 1, self.b_sel + 8)
            elif btn == "X":
                self.mode = "main"
            return

        if btn in ("L1", "R1"):
            self.tab = 1 - self.tab
            return

        if self.tab == 1:
            if btn == "B":
                self.shell.close_app()
            elif btn == "A":
                if self.ss_row == 4:
                    self._open_text3d_osk()
                else:
                    self._ss_step(self.ss_row, 1)
            elif btn == "X":
                self._open_text3d_osk()
            elif btn == "Y":
                self._preview_ss()
            return

        if btn == "B":
            self.shell.close_app()
        elif btn == "A":
            self.shell.theme_idx = self.sel
            self.shell.bg_image_path = ""
            self.shell.save_state()
            self.shell.show_toast(f"Theme: {WIN8_THEMES[self.sel][0]}")
        elif btn == "X":
            self._open_browser()
        elif btn == "Y":
            if self.shell.bg_image_path:
                self.shell.bg_image_path = ""
                self.shell.save_state()
                self.shell.show_toast("Cleared Custom Background Image")

    def on_click(self, mx, my):
        for x1, y1, x2, y2, kind, val in reversed(self.hits):
            if x1 <= mx < x2 and y1 <= my < y2:
                if kind == "osk_key":
                    self._press_osk_key(val)
                elif kind == "back":
                    if self.mode in ("browser", "osk"):
                        self.mode = "main"
                    else:
                        self.shell.close_app()
                elif kind == "stab":
                    self.tab = val
                elif kind == "ss_row":
                    self.ss_row = val
                    if val == 4:
                        self._open_text3d_osk()
                elif kind == "ss_edit_text":
                    self.ss_row = 4
                    self._open_text3d_osk()
                elif kind == "ss_prev":
                    self.ss_row = val
                    self._ss_step(val, -1)
                elif kind == "ss_next":
                    self.ss_row = val
                    self._ss_step(val, 1)
                elif kind == "ss_preview":
                    self._preview_ss()
                elif kind == "theme":
                    self.shell.theme_idx = val
                    self.shell.bg_image_path = ""
                    self.sel = val
                    self.shell.save_state()
                    self.shell.show_toast(f"Theme: {WIN8_THEMES[val][0]}")
                elif kind == "browse_bg":
                    self._open_browser()
                elif kind == "clear_bg":
                    self.shell.bg_image_path = ""
                    self.shell.save_state()
                    self.shell.show_toast("Cleared Custom Background Image")
                elif kind == "reset_tiles":
                    self.shell.reset_default_tiles()
                    self.shell.show_toast("Start Tiles Reset to Default")
                elif kind == "toggle_boot":
                    self.shell.toggle_boot_manager()
                elif kind == "jump_dir":
                    self._load_dir(val)
                elif kind == "b_item":
                    if val == self.b_sel or self.items[val][0] != "img":
                        self._activate_browser_item(val)
                    else:
                        self.b_sel = val
                elif kind == "b_apply":
                    self._activate_browser_item(self.b_sel)
                return

    def _render_browser(self, g, anim_t: float):
        g.fill_vgrad(0, 0, SCREEN_W, SCREEN_H, (18, 22, 38), (28, 36, 62), steps=14)
        draw_metro_header(g, "Select Background Image", (27, 161, 226), self.hits)

        # Quick-jump path shortcuts + current path readout
        qx = 24
        jumps = [(".. Up", os.path.dirname(self.cur_dir))]
        for lbl, pth in (("Wallpaper", "/mnt/mmc/Wallpaper"), ("/mnt/mmc", "/mnt/mmc"),
                         ("MUOS", "/mnt/mmc/MUOS"), ("/mnt/sdcard", "/mnt/sdcard"), ("/", "/")):
            if os.path.isdir(pth):
                jumps.append((lbl, pth))
        for lbl, pth in jumps:
            bw = max(54, g.measure_text(lbl, g.f_micro)[0] + 18)
            act = (os.path.abspath(pth) == self.cur_dir and lbl != ".. Up")
            g.fill_rect(qx, 66, bw, 22, (27, 161, 226) if act else (255, 255, 255), 190 if act else 30)
            g.draw_text(lbl, qx + bw // 2, 77, g.f_micro, (255, 255, 255), align="center_both")
            self.hits.append((qx, 66, qx + bw, 88, "jump_dir", pth))
            qx += bw + 6

        g.draw_text(self.cur_dir, 24, 94, g.f_micro, (185, 220, 255), max_w=SCREEN_W - 48)

        # Left Panel: Scrollable Directory & Image List
        lx, ly, lw, lh = 24, 112, 368, 330
        g.fill_rect(lx, ly, lw, lh, (0, 0, 0), 95)
        vis = 11
        row_h = 28
        if self.b_sel < self.b_scroll:
            self.b_scroll = self.b_sel
        elif self.b_sel >= self.b_scroll + vis:
            self.b_scroll = self.b_sel - vis + 1

        if not self.items:
            g.draw_text("No folders or images here.", lx + 16, ly + 20, g.f_body, (190, 205, 225))
        else:
            for r in range(vis):
                idx = self.b_scroll + r
                if idx >= len(self.items):
                    break
                kind, lbl, fp = self.items[idx]
                ry = ly + 6 + r * row_h
                sel = (idx == self.b_sel)
                if sel:
                    g.fill_rect(lx + 4, ry, lw - 8, row_h - 2, (27, 161, 226), 195)
                badge = "UP" if kind == "up" else ("DIR" if kind == "dir" else "IMG")
                bcol = (240, 163, 10) if kind in ("up", "dir") else (0, 171, 169)
                g.fill_rect(lx + 10, ry + 4, 30, 18, bcol, 230)
                g.draw_text(badge, lx + 25, ry + 13, g.f_micro, (255, 255, 255), align="center_both")
                g.draw_text(lbl, lx + 48, ry + 6, g.f_small, (255, 255, 255), max_w=lw - 58)
                self.hits.append((lx + 4, ry, lx + lw - 4, ry + row_h - 2, "b_item", idx))

        # Right Panel: Live Image Preview + Apply Button
        px, py, pw, ph = 404, 112, 212, 330
        g.fill_rect(px, py, pw, ph, (0, 0, 0), 95)
        g.draw_text("PREVIEW", px + 12, py + 10, g.f_sbold, (185, 215, 245))
        sel_item = self.items[self.b_sel] if 0 <= self.b_sel < len(self.items) else None
        if sel_item and sel_item[0] == "img":
            fp = sel_item[2]
            g.fill_rect(px + 12, py + 32, pw - 24, 152, (16, 20, 30), 220)
            g.set_clip((px + 12, py + 32, pw - 24, 152))
            ok = g.blit_image_cover(fp, px + 12, py + 32, pw - 24, 152)
            g.set_clip(None)
            g.draw_rect(px + 12, py + 32, pw - 24, 152, (255, 255, 255), 110)
            g.draw_text(os.path.basename(fp), px + 12, py + 194, g.f_sbold, (255, 255, 255), max_w=pw - 24)
            it = g.load_image(fp) if ok else None
            if it and it[1] > 0:
                g.draw_text(f"{it[1]} x {it[2]} px", px + 12, py + 214, g.f_micro, (185, 220, 250))
            g.fill_rect(px + 12, py + ph - 48, pw - 24, 34, (0, 158, 96), 240)
            g.draw_text("Use as Background [A]", px + pw // 2, py + ph - 31, g.f_sbold, (255, 255, 255), align="center_both")
            self.hits.append((px + 12, py + ph - 48, px + pw - 12, py + ph - 14, "b_apply", None))
        else:
            g.draw_text("Highlight an image", px + pw // 2, py + 135, g.f_small, (175, 195, 220), align="center")
            g.draw_text("(.png / .jpg / .bmp)", px + pw // 2, py + 155, g.f_micro, (145, 165, 195), align="center")

        g.draw_text("[A] Open / Apply Image   [B] Up Folder   [X] Cancel",
                    SCREEN_W // 2, SCREEN_H - 16, g.f_small, (215, 230, 250), align="center_both")

    def _render_screensaver_tab(self, g):
        cfg = self.shell.ss_cfg
        ss_name = dict(SCREENSAVER_LIST).get(cfg.get("kind", "maze3d"), "3D Maze (Win 98)")
        to_name = dict(TIMEOUT_OPTIONS).get(cfg.get("timeout", 120), "2 minutes")
        cur_spd = float(cfg.get("speed", 1.0))
        sp_name = min(SPEED_OPTIONS, key=lambda x: abs(x[0] - cur_spd))[1]
        mz_name = dict(MAZE_STYLES).get(cfg.get("maze_style", "brick_swirl"), "Brick + Psychedelic Swirl")
        tc_name = dict(TEXT3D_COLORS).get(cfg.get("text3d_color", "rainbow"), "Rainbow Cycle")

        rows = [
            ("Screen Saver",     ss_name),
            ("Idle Wait Time",   to_name),
            ("Animation Speed",  sp_name),
            ("3D Maze Walls",    mz_name),
            ("3D Text Message",  cfg.get("text3d", "Windows 8")),
            ("3D Text Motion",   cfg.get("text3d_style", "Spin")),
            ("3D Text Color",    tc_name),
        ]
        for i, (lbl, val) in enumerate(rows):
            ry = 98 + i * 42
            sel = (i == self.ss_row)
            g.fill_rect(24, ry, 592, 38, (27, 138, 206) if sel else (0, 0, 0), 195 if sel else 105)
            g.fill_rect(24, ry, 5, 38, (255, 255, 255) if sel else (27, 161, 226))
            if sel:
                g.draw_rect(24, ry, 592, 38, (255, 255, 255), 220)
            g.draw_text(lbl, 40, ry + 4, g.f_micro, (200, 232, 255))
            g.draw_text(val, 40, ry + 18, g.f_bold, (255, 255, 255), max_w=410)

            bx = 542
            if i == 4:
                # Dedicated "Type [X]" button for custom 3D Text!
                ex = 468
                g.fill_rect(ex, ry + 6, 68, 26, (0, 162, 86), 240)
                g.draw_text("Type [X]", ex + 34, ry + 19, g.f_micro, (255, 255, 255), align="center_both")
                self.hits.append((ex, ry + 6, ex + 68, ry + 32, "ss_edit_text", None))
                self.hits.append((24, ry, ex - 2, ry + 38, "ss_row", i))
            else:
                self.hits.append((24, ry, bx - 2, ry + 38, "ss_row", i))

            g.fill_rect(bx, ry + 6, 28, 26, (255, 255, 255), 36)
            g.draw_text("<", bx + 14, ry + 19, g.f_bold, (255, 255, 255), align="center_both")
            self.hits.append((bx, ry + 6, bx + 28, ry + 32, "ss_prev", i))
            g.fill_rect(bx + 34, ry + 6, 28, 26, (255, 255, 255), 36)
            g.draw_text(">", bx + 48, ry + 19, g.f_bold, (255, 255, 255), align="center_both")
            self.hits.append((bx + 34, ry + 6, bx + 62, ry + 32, "ss_next", i))

        g.fill_rect(24, 402, 240, 36, (0, 162, 86), 245)
        g.draw_text("Preview Screen Saver [Y]", 144, 420, g.f_bold, (255, 255, 255), align="center_both")
        self.hits.append((24, 402, 264, 438, "ss_preview", None))

        g.draw_text("Click 3D Text Message or press [X] to type custom text", 280, 412, g.f_small, (215, 235, 255))
        g.draw_text("[L1/R1] Tab   [Left/Right] Change   [X] Custom 3D Text   [Y] Preview   [B] Back",
                    SCREEN_W // 2, SCREEN_H - 14, g.f_small, (220, 232, 250), align="center_both")

        if self.mode == "osk":
            self._render_text3d_osk(g)

    def _render_text3d_osk(self, g):
        self.hits = []  # Modal captures clicks exclusively
        oh = 212
        oy = SCREEN_H - oh
        g.fill_rect(0, 0, SCREEN_W, oy, (0, 0, 0), 135)
        g.fill_rect(0, oy, SCREEN_W, oh, (16, 24, 42), 252)
        g.fill_rect(0, oy, SCREEN_W, 3, (27, 161, 226))

        g.draw_text("Custom 3D Text:", 18, oy + 12, g.f_sbold, (195, 230, 255))
        g.fill_rect(128, oy + 7, 392, 26, (8, 14, 26), 255)
        g.draw_rect(128, oy + 7, 392, 26, (96, 205, 255), 220)
        g.draw_text(self.osk_buf + "_", 136, oy + 13, g.f_bold, (255, 255, 255), max_w=376)
        g.draw_text(f"{len(self.osk_buf)}/16", SCREEN_W - 18, oy + 13, g.f_micro, (185, 215, 245), align="right")

        ky0 = oy + 40
        row_h = 32
        for ri, row in enumerate(TEXT3D_OSK_ROWS):
            n = len(row)
            kw = (SCREEN_W - 36 - (n - 1) * 4) // n
            for ci, key in enumerate(row):
                kx = 18 + ci * (kw + 4)
                ky = ky0 + ri * row_h
                sel = (ri == self.osk_r and ci == self.osk_c)
                if key == "SAVE":
                    bg = (0, 168, 86) if sel else (16, 120, 72)
                elif key in ("CANCEL", "CLEAR"):
                    bg = (196, 52, 62) if sel else (118, 42, 50)
                else:
                    bg = (27, 152, 222) if sel else (34, 52, 82)
                g.fill_rect(kx, ky, kw, row_h - 4, bg, 255)
                if sel:
                    g.draw_rect(kx, ky, kw, row_h - 4, (255, 255, 255), 240)
                g.draw_text(key, kx + kw // 2, ky + (row_h - 4) // 2, g.f_sbold, (255, 255, 255), align="center_both")
                self.hits.append((kx, ky, kx + kw, ky + row_h - 4, "osk_key", key))

    def render(self, g, anim_t: float):
        self.hits = []
        if self.mode == "browser":
            self._render_browser(g, anim_t)
            return

        g.draw_start_bg(self.shell.theme_idx, 0.0, anim_t, self.shell.bg_image_path)
        draw_metro_header(g, "Personalize", (80, 40, 140), self.hits)

        # Settings Tab Strip: Themes & Wallpaper | Screen Saver
        tx = 24
        for ti, tlbl in enumerate(("Themes & Wallpaper", "Screen Saver")):
            tw = g.measure_text(tlbl, g.f_sbold)[0] + 28
            act = (ti == self.tab)
            g.fill_rect(tx, 62, tw, 26, (27, 161, 226) if act else (0, 0, 0), 225 if act else 105)
            if act:
                g.draw_rect(tx, 62, tw, 26, (255, 255, 255), 180)
            g.draw_text(tlbl, tx + tw // 2, 75, g.f_sbold, (255, 255, 255), align="center_both")
            self.hits.append((tx, 62, tx + tw, 88, "stab", ti))
            tx += tw + 8

        if self.tab == 1:
            self._render_screensaver_tab(g)
            return

        for i, (name, c1, c2, c3) in enumerate(WIN8_THEMES):
            r, c = i // 3, i % 3
            x, y = 24 + c * 200, 98 + r * 90
            act = (i == self.shell.theme_idx and not self.shell.bg_image_path)
            g.fill_vgrad(x, y, 188, 80, c1, c3, steps=8)
            if act or i == self.sel:
                g.draw_rect(x, y, 188, 80, (255, 255, 255), 255, thick=3 if act else 2)
            g.draw_text(name, x + 10, y + 54, g.f_bold, (255, 255, 255))
            if act:
                g.draw_text("ACTIVE", x + 178, y + 8, g.f_micro, (255, 255, 255), align="right")
            self.hits.append((x, y, x + 188, y + 80, "theme", i))

        # Custom Background Image Card
        g.draw_text("CUSTOM BACKGROUND IMAGE", 24, 286, g.f_sbold, (225, 235, 255))
        g.fill_rect(24, 306, 592, 84, (0, 0, 0), 105)
        g.fill_rect(24, 306, 5, 84, (27, 161, 226))
        bgp = self.shell.bg_image_path
        # Mini preview thumbnail
        g.fill_rect(38, 316, 92, 64, (28, 36, 54), 220)
        if bgp and os.path.isfile(bgp):
            g.set_clip((38, 316, 92, 64))
            g.blit_image_cover(bgp, 38, 316, 92, 64)
            g.set_clip(None)
            g.draw_rect(38, 316, 92, 64, (255, 255, 255), 140)
            g.draw_text(os.path.basename(bgp), 144, 318, g.f_bold, (255, 255, 255), max_w=270)
            g.draw_text(bgp, 144, 338, g.f_micro, (190, 220, 250), max_w=270)
            g.draw_text("ACTIVE WALLPAPER", 144, 358, g.f_micro, (110, 235, 165))
        else:
            g.draw_text("Theme", 84, 348, g.f_micro, (180, 200, 230), align="center_both")
            g.draw_text("No custom image selected", 144, 324, g.f_bold, (255, 255, 255))
            g.draw_text("Pick any PNG / JPG / BMP from your SD card", 144, 346, g.f_small, (195, 215, 240))

        # Browse Image Button
        g.fill_rect(424, 318, 178, 28, (27, 161, 226), 235)
        g.draw_text("Browse Image... [X]", 513, 332, g.f_sbold, (255, 255, 255), align="center_both")
        self.hits.append((424, 318, 602, 346, "browse_bg", None))

        # Clear Image Button
        g.fill_rect(424, 352, 178, 26, (160, 42, 54) if bgp else (90, 96, 110), 210 if bgp else 110)
        g.draw_text("Clear Image [Y]", 513, 365, g.f_micro, (255, 255, 255), align="center_both")
        if bgp:
            self.hits.append((424, 352, 602, 378, "clear_bg", None))

        # Bottom Row: Reset Layout + Dual-Boot Manager Toggle
        g.fill_rect(24, 404, 215, 34, (170, 34, 48), 220)
        g.draw_text("Reset Default Start Layout", 131, 421, g.f_sbold, (255, 255, 255), align="center_both")
        self.hits.append((24, 404, 239, 438, "reset_tiles", None))

        bm_on = self.shell.is_boot_manager_enabled()
        g.fill_rect(254, 404, 362, 34, (0, 148, 88) if bm_on else (68, 76, 94), 230)
        g.draw_text(f"Windows 8 Dual-Boot Menu on Startup: {'ON' if bm_on else 'OFF'}",
                    435, 421, g.f_sbold, (255, 255, 255), align="center_both")
        self.hits.append((254, 404, 616, 438, "toggle_boot", None))

        g.draw_text("[A] Apply Theme   [X] Browse Image   [Y] Clear Image   [B] Back",
                    SCREEN_W // 2, SCREEN_H - 14, g.f_small, (220, 232, 250), align="center_both")


# ---------------------------------------------------------------------------
# 8. ALL APPS DIRECTORY (Built-In Metro Apps + All Anbernic muOS Apps!)
# ---------------------------------------------------------------------------
@MetroAppRegistry.register
class MetroAllApps(BaseMetroApp):
    app_id = "allapps"

    def __init__(self, shell):
        self.shell = shell
        self.sel = 0
        self.scroll = 0
        self.hits = []

    def on_open(self):
        self.shell.refresh_anbernic_apps()

    def _entries(self):
        out = [
            {"id": "weather", "name": "Weather (Open-Meteo)", "color": (27, 161, 226), "icon": "weather", "builtin": True},
            {"id": "news",    "name": "News (Live RSS)",      "color": (162, 0, 37),   "icon": "news",    "builtin": True},
            {"id": "photos",  "name": "Photos",               "color": (0, 171, 169),  "icon": "photos",  "builtin": True},
            {"id": "games",   "name": "Games (ROM Library)",  "color": (16, 124, 16),  "icon": "games",   "builtin": True},
            {"id": "muos_action::config",   "name": "muOS Settings",         "color": (0, 114, 198),  "icon": "muos",  "builtin": True},
            {"id": "muos_action::launcher", "name": "MustardOS Main Menu",   "color": (196, 134, 12), "icon": "muos",  "builtin": True},
            {"id": "clock",   "name": "Clock & Stopwatch",    "color": (106, 0, 255),  "icon": "clock",   "builtin": True},
            {"id": "calc",    "name": "Calculator",           "color": (0, 138, 0),    "icon": "calc",    "builtin": True},
            {"id": "taskmgr", "name": "Task Manager",         "color": (43, 87, 151),  "icon": "taskmgr", "builtin": True},
            {"id": "monitor", "name": "System Monitor",       "color": (0, 80, 239),   "icon": "monitor", "builtin": True},
            {"id": "settings","name": "Personalize Settings", "color": (128, 42, 148), "icon": "settings","builtin": True},
        ]
        for a in self.shell.anbernic_apps:
            out.append({
                "id": a["id"], "name": a["name"], "color": a["color"],
                "icon": a["icon_hint"], "builtin": False, "app_info": a,
            })
        return out

    def on_dpad(self, dx, dy):
        ents = self._entries()
        if ents:
            self.sel = (self.sel + dx + dy * 3) % len(ents)

    def on_button(self, btn):
        ents = self._entries()
        if btn == "B":
            self.shell.close_app()
        elif btn == "A" and ents:
            self.shell.launch_entry_id(ents[self.sel]["id"])
        elif btn == "Y" and ents:
            self.shell.pin_entry_to_start(ents[self.sel])

    def on_click(self, mx, my):
        for x1, y1, x2, y2, kind, val in reversed(self.hits):
            if x1 <= mx < x2 and y1 <= my < y2:
                if kind == "back":
                    self.shell.close_app()
                elif kind == "pin":
                    ents = self._entries()
                    if 0 <= val < len(ents):
                        self.shell.pin_entry_to_start(ents[val])
                elif kind == "launch":
                    ents = self._entries()
                    if 0 <= val < len(ents):
                        self.sel = val
                        self.shell.launch_entry_id(ents[val]["id"])
                return

    def render(self, g, anim_t: float):
        self.hits = []
        g.draw_start_bg(self.shell.theme_idx, 0.0, anim_t, self.shell.bg_image_path)
        draw_metro_header(g, "All Apps", (0, 0, 0), self.hits)

        ents = self._entries()
        cols = 3
        vis_rows = 6
        if self.sel // cols < self.scroll:
            self.scroll = self.sel // cols
        elif self.sel // cols >= self.scroll + vis_rows:
            self.scroll = self.sel // cols - vis_rows + 1

        cw, ch = 194, 54
        pinned_ids = {t["app_id"] for t in self.shell.tiles}
        for r in range(vis_rows):
            for c in range(cols):
                idx = (self.scroll + r) * cols + c
                if idx >= len(ents):
                    break
                e = ents[idx]
                x, y = 20 + c * (cw + 10), 74 + r * (ch + 8)
                sel = (idx == self.sel)
                g.fill_rect(x, y, cw, ch, (0, 0, 0), 115 if sel else 78)
                if sel:
                    g.draw_rect(x, y, cw, ch, (255, 255, 255), 230, thick=2)
                g.fill_rect(x + 6, y + 6, 42, 42, e["color"])
                g.draw_metro_icon(e["icon"], x + 27, y + 27, 22, anim_t)
                g.draw_text(e["name"], x + 56, y + 10, g.f_bold, (255, 255, 255), max_w=cw - 62)
                is_pin = e["id"] in pinned_ids
                g.draw_text("Pinned" if is_pin else "+ Pin [Y]", x + 56, y + 30, g.f_micro,
                            (120, 235, 165) if is_pin else (180, 215, 255))
                self.hits.append((x, y, x + cw, y + ch, "launch", idx))
                if not is_pin:
                    self.hits.append((x + 54, y + 26, x + 120, y + 48, "pin", idx))

        g.draw_text("[A] Launch App   [Y] Pin to Start   [B] Back to Start",
                    SCREEN_W // 2, SCREEN_H - 14, g.f_small, (220, 232, 245), align="center_both")


# ---------------------------------------------------------------------------
# 9. WINDOWS 8 TASK MANAGER (Processes Heat-Map, Performance, Services)
# ---------------------------------------------------------------------------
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


