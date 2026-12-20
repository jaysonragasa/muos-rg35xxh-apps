#!/usr/bin/env python3
"""ALT+TAB Card Carousel, Quick Launch Drawer & Switcher Settings Views (SRP)."""

import math
import time

from switcher_core.constants import (
    C_ACCENT,
    C_BAR,
    C_BG,
    C_BG_GRAD,
    C_CARD,
    C_CARD_BORDER,
    C_CARD_SEL,
    C_GOLD,
    C_GREEN,
    C_PILL,
    C_RED,
    C_TEXT,
    C_TEXT_DIM,
    C_TEXT_SUB,
    SCREEN_H,
    SCREEN_W,
)


def _initials(name: str) -> str:
    parts = [p for p in name.replace(".", " ").split() if p]
    if len(parts) >= 2:
        return (parts[0][0] + parts[1][0]).upper()
    return name[:2].upper() if name else "AP"


class SwitcherViews:
    """Renders the 3 views of Task Switcher: ALT+TAB Cards, Quick Launch Drawer, Settings."""

    def render(self, app):
        r = app.gfx
        now = time.time()

        # Subtle layered midnight background gradient (2 horizontal bands -> zero fill overhead)
        r.clear(C_BG)
        r.fill_rect(0, 0, SCREEN_W, 180, C_BG_GRAD)

        self._draw_header(app, now)

        if app.mode == "cards":
            self._draw_cards_view(app, now)
        elif app.mode == "launch":
            self._draw_launch_drawer(app)
        elif app.mode == "settings":
            self._draw_settings_view(app)

        self._draw_footer(app)
        self._draw_toast(app, now)
        r.present()

    def _draw_header(self, app, now: float):
        r = app.gfx
        r.fill_rect(0, 0, SCREEN_W, 56, C_BAR)
        r.fill_rect(0, 55, SCREEN_W, 1, C_CARD_BORDER)

        # Left brand title + hotkey hint pill
        r.draw_text("ALT+TAB  TASK SWITCHER", 18, 10, r.f_h2, C_TEXT)
        _, hk_lbl, _ = app.store.get_hotkey_combo(app.cfg)
        daemon_txt = f"HOTKEY: {hk_lbl}" if app.daemon_alive else "HOTKEY DAEMON: OFF"
        daemon_col = C_ACCENT if app.daemon_alive else C_TEXT_DIM
        r.draw_text(daemon_txt, 18, 33, r.f_micro, daemon_col)

        # Right Live Background Audio Pill (if PH Radio / Earth Radio / BT Audio is active!)
        if app.active_audio:
            probe, ast = app.active_audio[0]
            px, py, pw, ph = 292, 9, 332, 38
            r.fill_rect(px, py, pw, ph, C_PILL)
            border_col = C_GREEN if ast["playing"] else C_GOLD
            r.draw_rect(px, py, pw, ph, border_col, 1)

            # Animated mini equalizer bars (4 bars)
            for bi in range(4):
                if ast["playing"]:
                    bh = int(6 + 14 * (0.5 + 0.5 * math.sin(now * (7.5 + bi * 2.1) + bi * 1.4)))
                else:
                    bh = 5
                r.fill_rect(px + 10 + bi * 5, py + 28 - bh, 3, bh, border_col)

            state_lbl = "LIVE" if ast["playing"] else "PAUSED"
            r.draw_text(f"{probe.app_name}  •  {state_lbl}", px + 36, py + 4, r.f_micro, border_col, max_w=222)
            track_line = f"{ast['title']}  —  {ast['detail']}" if ast.get("detail") else ast["title"]
            r.draw_text(track_line, px + 36, py + 19, r.f_body, C_TEXT, max_w=222)

            # [Y] Play/Pause mini badge
            r.fill_rect(px + pw - 66, py + 8, 58, 22, (20, 52, 78))
            r.draw_rect(px + pw - 66, py + 8, 58, 22, C_ACCENT, 1)
            r.draw_text("[Y] " + ("II" if ast["playing"] else ">"), px + pw - 37, py + 13, r.f_micro, C_TEXT, align="center")
        else:
            r.draw_text(f"{len(app.cards)} OPEN / RECENT", SCREEN_W - 18, 20, r.f_micro, C_TEXT_SUB, align="right")

    def _draw_cards_view(self, app, now: float):
        r = app.gfx
        n = len(app.cards)
        if n == 0:
            r.draw_text("No open applications yet.", SCREEN_W // 2, 195, r.f_h1, C_TEXT_SUB, align="center")
            r.draw_text("Press [SELECT] to launch any app", SCREEN_W // 2, 230, r.f_body, C_ACCENT, align="center")
            return

        # Smooth spring animation toward selected card index
        card_w = 248
        card_h = 266
        gap = 24
        step = card_w + gap
        center_x = SCREEN_W // 2

        for idx, card in enumerate(app.cards):
            rel = idx - app.scroll_pos
            if abs(rel) > 2.2:
                continue
            is_sel = idx == app.sel_idx
            cx = int(center_x + rel * step)
            # Slightly elevate focused hero card
            lift = int(max(0.0, 1.0 - abs(rel)) * 16)
            cw = card_w + (12 if is_sel else 0)
            ch = card_h + (10 if is_sel else 0)
            x = cx - cw // 2
            y = 104 - lift

            # Drop shadow
            r.fill_rect(x + 6, y + 8, cw, ch, (4, 7, 14, 180))

            # Card body
            bg = C_CARD_SEL if is_sel else C_CARD
            r.fill_rect(x, y, cw, ch, bg)

            accent = tuple(card.get("color", [56, 130, 210]))[:3]

            # Preview area (160 px tall): live captured BMP thumbnail OR stylized emblem banner
            prev_x, prev_y, prev_w, prev_h = x + 10, y + 10, cw - 20, 162
            r.fill_rect(prev_x, prev_y, prev_w, prev_h, (12, 18, 32))
            has_thumb = r.draw_thumbnail(card.get("thumb", ""), prev_x, prev_y, prev_w, prev_h)
            if not has_thumb:
                # Stylized high-contrast app emblem backdrop
                r.fill_rect(prev_x, prev_y, prev_w, prev_h, (accent[0] // 3 + 12, accent[1] // 3 + 16, accent[2] // 3 + 26))
                r.fill_rect(prev_x, prev_y, prev_w, 6, accent)
                # Emblem square
                ex = prev_x + prev_w // 2 - 34
                ey = prev_y + prev_h // 2 - 34
                r.fill_rect(ex, ey, 68, 68, accent)
                r.draw_rect(ex, ey, 68, 68, (255, 255, 255, 90), 2)
                r.draw_text(_initials(card["name"]), ex + 34, ey + 15, r.f_icon, C_TEXT, align="center")

            r.draw_rect(prev_x, prev_y, prev_w, prev_h, C_CARD_BORDER, 1)

            # Top-left category badge on preview
            badge = card.get("badge", "APP")
            bw, _ = r.measure_text(r.f_micro, badge)
            r.fill_rect(prev_x + 8, prev_y + 8, bw + 14, 20, (8, 13, 24, 215))
            r.draw_rect(prev_x + 8, prev_y + 8, bw + 14, 20, accent, 1)
            r.draw_text(badge, prev_x + 15, prev_y + 11, r.f_micro, C_TEXT)

            # Top-right LIVE AUDIO / ACTIVE status pill
            al = card.get("audio_live")
            if al:
                st_txt = "PLAYING" if al["playing"] else "PAUSED"
                st_col = C_GREEN if al["playing"] else C_GOLD
                sw, _ = r.measure_text(r.f_micro, st_txt)
                pw_b = sw + 22
                bx = prev_x + prev_w - pw_b - 8
                r.fill_rect(bx, prev_y + 8, pw_b, 20, (8, 18, 26, 225))
                r.draw_rect(bx, prev_y + 8, pw_b, 20, st_col, 1)
                pulse = 255 if (not al["playing"] or int(now * 3.0) % 2 == 0) else 130
                r.fill_rect(bx + 7, prev_y + 15, 6, 6, (st_col[0], st_col[1], st_col[2], pulse))
                r.draw_text(st_txt, bx + 17, prev_y + 11, r.f_micro, st_col)
            elif idx == 0 and app.triggered_by_hotkey:
                r.fill_rect(prev_x + prev_w - 64, prev_y + 8, 56, 20, (12, 24, 42, 220))
                r.draw_text("CURRENT", prev_x + prev_w - 36, prev_y + 11, r.f_micro, C_TEXT_SUB, align="center")

            # Title & live metadata footer inside card
            ty = prev_y + prev_h + 12
            r.draw_text(card["name"], x + 14, ty, r.f_h2, C_TEXT, max_w=cw - 28)

            if al:
                sub1 = al.get("title", "")
                sub2 = al.get("detail", "")
                r.draw_text(sub1, x + 14, ty + 24, r.f_bold, C_ACCENT, max_w=cw - 28)
                r.draw_text(sub2, x + 14, ty + 43, r.f_body, C_TEXT_SUB, max_w=cw - 28)
            else:
                sub = card.get("subtitle") or ("Press [A] to switch" if is_sel else "Suspended")
                r.draw_text(sub, x + 14, ty + 26, r.f_body, C_TEXT_SUB, max_w=cw - 28)
                if card.get("kind") == "app":
                    r.draw_text("Press [A] Switch   •   [X] Close", x + 14, ty + 48, r.f_micro, C_TEXT_DIM, max_w=cw - 28)

            # Focus glow border
            if is_sel:
                r.draw_rect(x - 2, y - 2, cw + 4, ch + 4, C_ACCENT, 2)
                r.fill_rect(x, y + ch - 4, cw, 4, accent)
            else:
                r.draw_rect(x, y, cw, ch, C_CARD_BORDER, 1)

        # Page indicator dots below carousel
        dot_span = n * 16
        dx0 = SCREEN_W // 2 - dot_span // 2
        for i in range(n):
            col = C_ACCENT if i == app.sel_idx else C_CARD_BORDER
            dw = 14 if i == app.sel_idx else 6
            r.fill_rect(dx0 + i * 16 - (4 if i == app.sel_idx else 0), 398, dw, 6, col)

    def _draw_launch_drawer(self, app):
        r = app.gfx
        r.draw_text("QUICK LAUNCH  —  SWITCH OR START ANY APP", 22, 68, r.f_bold, C_ACCENT)
        items = app.launch_items
        if not items:
            r.draw_text("No apps found in /mnt/mmc/MUOS/application", 22, 110, r.f_body, C_TEXT_SUB)
            return

        cols = 2
        row_h = 48
        col_w = 292
        visible_rows = 6
        sel_row = app.launch_idx // cols
        scroll_row = max(0, sel_row - visible_rows + 1)

        for idx, item in enumerate(items):
            row = idx // cols
            col = idx % cols
            if row < scroll_row or row >= scroll_row + visible_rows:
                continue
            vis_r = row - scroll_row
            x = 20 + col * (col_w + 16)
            y = 98 + vis_r * (row_h + 8)
            is_sel = idx == app.launch_idx
            accent = tuple(item.get("color", [56, 130, 210]))[:3]

            r.fill_rect(x, y, col_w, row_h, C_CARD_SEL if is_sel else C_CARD)
            r.fill_rect(x, y, 6, row_h, accent)
            r.draw_rect(x, y, col_w, row_h, C_ACCENT if is_sel else C_CARD_BORDER, 2 if is_sel else 1)

            r.draw_text(item["name"], x + 16, y + 8, r.f_bold, C_TEXT, max_w=col_w - 86)
            r.draw_text(item.get("subtitle", "muOS App"), x + 16, y + 26, r.f_micro, C_TEXT_SUB, max_w=col_w - 86)

            badge = item.get("badge", "APP")
            r.draw_text(badge, x + col_w - 12, y + 16, r.f_micro, accent, align="right")

    def _draw_settings_view(self, app):
        r = app.gfx
        px, py, pw, ph = 54, 78, SCREEN_W - 108, 336
        r.fill_rect(px, py, pw, ph, C_CARD)
        r.draw_rect(px, py, pw, ph, C_ACCENT, 2)
        r.draw_text("ALT+TAB TASK SWITCHER SETTINGS", px + 22, py + 18, r.f_h2, C_TEXT)
        r.fill_rect(px + 20, py + 48, pw - 40, 1, C_CARD_BORDER)

        rows = app.settings_rows()
        for i, (key, title, val_txt, desc) in enumerate(rows):
            ry = py + 62 + i * 62
            is_sel = i == app.settings_idx
            r.fill_rect(px + 18, ry, pw - 36, 54, C_CARD_SEL if is_sel else (15, 23, 40))
            if is_sel:
                r.draw_rect(px + 18, ry, pw - 36, 54, C_ACCENT, 2)
            else:
                r.draw_rect(px + 18, ry, pw - 36, 54, C_CARD_BORDER, 1)

            r.draw_text(title, px + 32, ry + 8, r.f_bold, C_TEXT)
            r.draw_text(desc, px + 32, ry + 28, r.f_micro, C_TEXT_SUB, max_w=pw - 200)

            val_col = C_GREEN if val_txt.startswith("ON") else (C_RED if val_txt.startswith("OFF") else C_ACCENT)
            r.draw_text(val_txt, px + pw - 32, ry + 18, r.f_bold, val_col, align="right")

    def _draw_footer(self, app):
        r = app.gfx
        r.fill_rect(0, SCREEN_H - 36, SCREEN_W, 36, C_BAR)
        r.fill_rect(0, SCREEN_H - 36, SCREEN_W, 1, C_CARD_BORDER)

        if app.mode == "cards":
            legend = "[L/R] Cycle   [A] Switch   [X] Close App   [Y] Play/Pause   [SEL] Launch App   [ST] Settings   [B] Back"
        elif app.mode == "launch":
            legend = "[D-Pad] Browse   [A] Launch / Switch   [SEL / B] Back to Open Apps"
        else:
            legend = "[Up/Dn] Select   [A / Left / Right] Toggle or Cycle   [ST / B] Save & Back"
        r.draw_text(legend, SCREEN_W // 2, SCREEN_H - 24, r.f_micro, C_TEXT_SUB, align="center")

    def _draw_toast(self, app, now: float):
        if not app.toast_msg or now >= app.toast_until:
            return
        r = app.gfx
        tw, _ = r.measure_text(r.f_bold, app.toast_msg)
        pw = max(180, tw + 36)
        px = (SCREEN_W - pw) // 2
        py = 64
        r.fill_rect(px, py, pw, 30, (12, 26, 48, 240))
        r.draw_rect(px, py, pw, 30, C_ACCENT, 1)
        r.draw_text(app.toast_msg, SCREEN_W // 2, py + 7, r.f_bold, C_TEXT, align="center")
