#!/usr/bin/env python3
"""Windows 3.1 Program Manager (PROGMAN.EXE)."""

from gdi import (
    WIN_BLACK, WIN_WHITE, WIN_GRAY, WIN_LTGRAY, WIN_DKGRAY, WIN_TEAL,
    WIN_NAVY, WIN_BLUE, WIN_CYAN, WIN_GREEN, WIN_LIME, WIN_RED, WIN_MAROON,
    WIN_YELLOW, WIN_PURPLE, VGA_PALETTE_16,
)
from kernel import (
    Win31App, WS_DEFAULT, WS_FIXED, WM_COMMAND, WM_KEYDOWN, WM_CHAR,
    WM_LBUTTONDOWN, WM_LBUTTONUP, WM_LBUTTONDBLCLK, WM_RBUTTONDOWN,
    WM_MOUSEMOVE, WM_MOUSEWHEEL, WM_TIMER, WM_CLOSE,
)
from apps.registry import Win31AppRegistry


# ---------------------------------------------------------------------------
# 1. PROGRAM MANAGER (PROGMAN.EXE)
# ---------------------------------------------------------------------------
PROGMAN_GROUPS = [
    ("Games", [
        ("ski", "SkiFree", "ski"),
        ("mine", "Minesweeper", "mine"),
    ]),
    ("Main", [
        ("fileman", "File Manager", "fileman"),
        ("control", "Control Panel", "control"),
        ("dos", "MS-DOS Prompt", "dos"),
        ("kernel", "Kernel Monitor", "kernel"),
    ]),
    ("Accessories", [
        ("notepad", "Notepad", "notepad"),
        ("paint", "Paintbrush", "paint"),
        ("calc", "Calculator", "calc"),
        ("clock", "Clock", "clock"),
    ]),
]


@Win31AppRegistry.register('progman')
class ProgramManagerApp(Win31App):
    APP_NAME = "Program Manager"
    EXE_NAME = "PROGMAN.EXE"
    ICON = "progman"

    def on_create(self, args=None):
        win = self.kernel.create_window(
            self.task, "Program Manager",
            x=18, y=14, w=410, h=290,
            style=WS_DEFAULT, icon="progman", min_w=260, min_h=180,
        )
        self.hwnd = win.hwnd
        win.menus = [
            ("File", [
                ("launch_ski", "Launch SkiFree"),
                ("run", "Run..."),
                ("---", "---"),
                ("exit_win", "Exit Windows..."),
            ]),
            ("Window", [
                ("cascade", "Cascade"),
                ("tile", "Tile"),
                ("arrange", "Arrange Icons"),
                ("---", "---"),
                ("tasklist", "Task List..."),
                ("grp_0", "1  Games"),
                ("grp_1", "2  Main"),
                ("grp_2", "3  Accessories"),
            ]),
            ("Help", [
                ("controls", "Controls Guide"),
                ("about", "About Win3.1.Clone..."),
            ]),
        ]
        self.group_idx = 0
        self.sel_idx = 0
        self.icon_hits = []
        self.tab_hits = []

    def _launch_selected(self):
        items = PROGMAN_GROUPS[self.group_idx][1]
        if 0 <= self.sel_idx < len(items):
            app_key = items[self.sel_idx][0]
            self.kernel.spawn(app_key)

    def on_message(self, hwnd, msg, wparam=0, lparam=None):
        if msg == WM_CLOSE:
            cb = self.kernel.shell_hooks.get("confirm_exit")
            if cb:
                cb()
            else:
                self.kernel.running = False
            return
        if msg == WM_COMMAND:
            if wparam == "launch_ski":
                self.kernel.spawn("ski")
            elif wparam == "run":
                cb = self.kernel.shell_hooks.get("open_run")
                if cb:
                    cb()
            elif wparam == "exit_win":
                cb = self.kernel.shell_hooks.get("confirm_exit")
                if cb:
                    cb()
            elif wparam == "cascade":
                self.kernel.cascade_windows()
            elif wparam == "tile":
                self.kernel.tile_windows()
            elif wparam == "arrange":
                self.kernel.arrange_minimized_icons()
            elif wparam == "tasklist":
                cb = self.kernel.shell_hooks.get("open_tasklist")
                if cb:
                    cb()
            elif wparam in ("grp_0", "grp_1", "grp_2"):
                self.group_idx = int(wparam[-1])
                self.sel_idx = 0
            elif wparam == "controls":
                cb = self.kernel.shell_hooks.get("open_help")
                if cb:
                    cb()
            elif wparam == "about":
                cb = self.kernel.shell_hooks.get("open_about")
                if cb:
                    cb()
            return

        if msg == WM_LBUTTONDOWN and lparam:
            mx, my = lparam
            for x1, y1, x2, y2, gi in self.tab_hits:
                if x1 <= mx < x2 and y1 <= my < y2:
                    self.group_idx = gi
                    self.sel_idx = 0
                    return
            for x1, y1, x2, y2, idx in self.icon_hits:
                if x1 <= mx < x2 and y1 <= my < y2:
                    self.sel_idx = idx
                    return
        elif msg == WM_LBUTTONDBLCLK and lparam:
            mx, my = lparam
            for x1, y1, x2, y2, idx in self.icon_hits:
                if x1 <= mx < x2 and y1 <= my < y2:
                    self.sel_idx = idx
                    self._launch_selected()
                    return
        elif msg == WM_KEYDOWN:
            items = PROGMAN_GROUPS[self.group_idx][1]
            if wparam == "RIGHT":
                self.sel_idx = (self.sel_idx + 1) % len(items)
            elif wparam == "LEFT":
                self.sel_idx = (self.sel_idx - 1) % len(items)
            elif wparam == "DOWN":
                self.group_idx = (self.group_idx + 1) % len(PROGMAN_GROUPS)
                self.sel_idx = 0
            elif wparam == "UP":
                self.group_idx = (self.group_idx - 1) % len(PROGMAN_GROUPS)
                self.sel_idx = 0
            elif wparam in ("A", "ENTER", "SPACE"):
                self._launch_selected()

    def on_paint(self, gdi, rect):
        cx, cy, cw, ch = rect
        gdi.set_clip(rect)
        gdi.fill_rect(cx, cy, cw, ch, WIN_GRAY)

        # Inner MDI Group Window (classic Win 3.1 child window inside Program Manager!)
        gx, gy, gw, gh = cx + 8, cy + 8, cw - 16, ch - 44
        gdi.fill_rect(gx, gy, gw, gh, WIN_WHITE)
        gdi.draw_rect(gx, gy, gw, gh, WIN_BLACK)
        # Child group navy titlebar
        gname, items = PROGMAN_GROUPS[self.group_idx]
        gdi.fill_rect(gx + 1, gy + 1, gw - 2, 18, WIN_NAVY)
        gdi.draw_text(gname, gx + gw // 2, gy + 10, gdi.font_sys, WIN_WHITE, align="center_both")
        gdi.draw_line(gx, gy + 19, gx + gw - 1, gy + 19, WIN_BLACK)

        self.icon_hits = []
        col_w = 88
        row_h = 66
        cols = max(1, (gw - 16) // col_w)
        for idx, (key, lbl, ic) in enumerate(items):
            r, c = idx // cols, idx % cols
            ix = gx + 14 + c * col_w
            iy = gy + 28 + r * row_h
            sel = (idx == self.sel_idx)
            gdi.draw_icon(ic, ix + 18, iy, 32)
            tw, _ = gdi.measure_text(lbl, gdi.font_small)
            lx = ix + 34
            ly = iy + 37
            if sel:
                gdi.fill_rect(lx - tw // 2 - 3, ly - 1, tw + 6, 15, WIN_NAVY)
                gdi.draw_text(lbl, lx, ly + 6, gdi.font_small, WIN_WHITE, align="center_both")
            else:
                gdi.draw_text(lbl, lx, ly + 6, gdi.font_small, WIN_BLACK, align="center_both")
            self.icon_hits.append((ix, iy, ix + 70, iy + 54, idx))

        # Bottom Group Minimized Icon Strip (classic Win 3.1 Program Group icons!)
        self.tab_hits = []
        ty = cy + ch - 30
        tx = cx + 10
        for gi, (gn, _) in enumerate(PROGMAN_GROUPS):
            bw = 96
            act = (gi == self.group_idx)
            gdi.draw_button_3d(tx, ty, bw, 24, gn, pressed=act, font=gdi.font_sys,
                               text_col=WIN_NAVY if act else WIN_BLACK)
            self.tab_hits.append((tx, ty, tx + bw, ty + 24, gi))
            tx += bw + 6

        gdi.draw_text("Dbl-Click Icon", cx + cw - 10, ty + 12, gdi.font_small, WIN_DKGRAY, align="right")
        gdi.set_clip(None)


