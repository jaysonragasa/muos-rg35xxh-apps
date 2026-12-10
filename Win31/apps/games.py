#!/usr/bin/env python3
"""Windows 3.1 Classic Games: Minesweeper (WINMINE.EXE) + SkiFree registration."""

import random
import time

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

from skifree import SkiFreeApp

Win31AppRegistry.register("ski", "skifree")(SkiFreeApp)


# ---------------------------------------------------------------------------
# 2. MINESWEEPER (WINMINE.EXE)
# ---------------------------------------------------------------------------
MINE_NUM_COLS = {
    1: WIN_BLUE, 2: WIN_GREEN, 3: WIN_RED, 4: WIN_NAVY,
    5: WIN_MAROON, 6: WIN_TEAL, 7: WIN_BLACK, 8: WIN_DKGRAY,
}


@Win31AppRegistry.register('mine', 'winmine')
class MinesweeperApp(Win31App):
    APP_NAME = "Minesweeper"
    EXE_NAME = "WINMINE.EXE"
    ICON = "mine"

    def on_create(self, args=None):
        self.cols, self.rows, self.n_mines = 9, 9, 10
        win = self.kernel.create_window(
            self.task, "Minesweeper",
            x=210, y=56, w=206, h=256,
            style=WS_FIXED, icon="mine", min_w=190, min_h=240,
        )
        self.hwnd = win.hwnd
        win.menus = [
            ("Game", [
                ("new", "New   F2"),
                ("---", "---"),
                ("beg", "Beginner (9x9)"),
                ("int", "Intermediate (14x11)"),
                ("---", "---"),
                ("exit", "Exit"),
            ]),
        ]
        self.reset_board()

    def reset_board(self):
        self.mines = set()
        self.revealed = set()
        self.flags = set()
        self.state = "ready"  # ready | playing | won | lost
        self.start_t = 0.0
        self.elapsed = 0
        self.hit_boom = None
        self.cur_r, self.cur_c = 0, 0
        self.cell_sz = 18
        win = self.kernel.windows.get(self.hwnd)
        if win:
            win.w = self.cols * self.cell_sz + 30
            win.h = self.rows * self.cell_sz + 94

    def _place_mines(self, safe_r, safe_c):
        cells = [(r, c) for r in range(self.rows) for c in range(self.cols) if (r, c) != (safe_r, safe_c)]
        self.mines = set(random.sample(cells, min(self.n_mines, len(cells))))

    def _adj(self, r, c):
        cnt = 0
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if (dr or dc) and (r + dr, c + dc) in self.mines:
                    cnt += 1
        return cnt

    def _reveal(self, r, c):
        if self.state in ("won", "lost") or (r, c) in self.flags or (r, c) in self.revealed:
            return
        if self.state == "ready":
            self._place_mines(r, c)
            self.state = "playing"
            self.start_t = time.time()
        if (r, c) in self.mines:
            self.hit_boom = (r, c)
            self.state = "lost"
            return
        stack = [(r, c)]
        while stack:
            cr, cc = stack.pop()
            if (cr, cc) in self.revealed or (cr, cc) in self.flags:
                continue
            self.revealed.add((cr, cc))
            if self._adj(cr, cc) == 0:
                for dr in (-1, 0, 1):
                    for dc in (-1, 0, 1):
                        nr, nc = cr + dr, cc + dc
                        if 0 <= nr < self.rows and 0 <= nc < self.cols and (nr, nc) not in self.revealed:
                            stack.append((nr, nc))
        if len(self.revealed) == self.rows * self.cols - len(self.mines):
            self.state = "won"

    def _toggle_flag(self, r, c):
        if self.state in ("won", "lost") or (r, c) in self.revealed:
            return
        if (r, c) in self.flags:
            self.flags.remove((r, c))
        else:
            self.flags.add((r, c))

    def on_tick(self, dt):
        if self.state == "playing":
            self.elapsed = min(999, int(time.time() - self.start_t))

    def on_message(self, hwnd, msg, wparam=0, lparam=None):
        if msg == WM_CLOSE:
            self.kernel.destroy_window(hwnd)
            return
        if msg == WM_COMMAND:
            if wparam == "new":
                self.reset_board()
            elif wparam == "beg":
                self.cols, self.rows, self.n_mines = 9, 9, 10
                self.reset_board()
            elif wparam == "int":
                self.cols, self.rows, self.n_mines = 14, 11, 24
                self.reset_board()
            elif wparam == "exit":
                self.kernel.destroy_window(hwnd)
            return
        win = self.kernel.windows.get(self.hwnd)
        if not win:
            return
        cx, cy, cw, _ = win.client_rect()
        if msg in (WM_LBUTTONDOWN, WM_RBUTTONDOWN) and lparam:
            mx, my = lparam
            # Smiley reset button
            sx = cx + cw // 2 - 12
            if sx <= mx < sx + 24 and cy + 8 <= my < cy + 32:
                self.reset_board()
                return
            bx, by = cx + 11, cy + 44
            c = (mx - bx) // self.cell_sz
            r = (my - by) // self.cell_sz
            if 0 <= r < self.rows and 0 <= c < self.cols:
                self.cur_r, self.cur_c = r, c
                if msg == WM_RBUTTONDOWN:
                    self._toggle_flag(r, c)
                else:
                    self._reveal(r, c)
        elif msg == WM_KEYDOWN:
            if wparam == "UP":
                self.cur_r = (self.cur_r - 1) % self.rows
            elif wparam == "DOWN":
                self.cur_r = (self.cur_r + 1) % self.rows
            elif wparam == "LEFT":
                self.cur_c = (self.cur_c - 1) % self.cols
            elif wparam == "RIGHT":
                self.cur_c = (self.cur_c + 1) % self.cols
            elif wparam in ("A", "SPACE"):
                self._reveal(self.cur_r, self.cur_c)
            elif wparam == "Y":
                self._toggle_flag(self.cur_r, self.cur_c)
            elif wparam == "F2":
                self.reset_board()

    def on_paint(self, gdi, rect):
        cx, cy, cw, ch = rect
        gdi.set_clip(rect)
        gdi.draw_bevel(cx, cy, cw, ch, raised=True, fill=WIN_GRAY, thickness=2)

        # Header panel (mine counter, smiley face, timer)
        gdi.draw_bevel(cx + 8, cy + 6, cw - 16, 30, raised=False, fill=WIN_GRAY, thickness=2)
        rem = max(-99, self.n_mines - len(self.flags))
        gdi.fill_rect(cx + 14, cy + 10, 38, 22, WIN_BLACK)
        gdi.draw_text(f"{rem:03d}", cx + 33, cy + 21, gdi.font_sys, WIN_RED, align="center_both")
        gdi.fill_rect(cx + cw - 52, cy + 10, 38, 22, WIN_BLACK)
        gdi.draw_text(f"{self.elapsed:03d}", cx + cw - 33, cy + 21, gdi.font_sys, WIN_RED, align="center_both")

        # Classic Yellow Smiley button
        sx = cx + cw // 2 - 12
        gdi.draw_button_3d(sx, cy + 9, 24, 24, "")
        gdi.fill_circle(sx + 12, cy + 21, 7, WIN_YELLOW)
        gdi.draw_circle(sx + 12, cy + 21, 7, WIN_BLACK)
        face = "X" if self.state == "lost" else ("B" if self.state == "won" else ":")
        gdi.draw_text(":)" if self.state in ("ready", "playing") else ("B)" if self.state == "won" else "X("),
                      sx + 12, cy + 21, gdi.font_sbold, WIN_BLACK, align="center_both")

        # Grid
        bx, by = cx + 11, cy + 44
        sz = self.cell_sz
        gdi.draw_bevel(bx - 2, by - 2, self.cols * sz + 4, self.rows * sz + 4, raised=False, fill=WIN_GRAY, thickness=2)
        for r in range(self.rows):
            for c in range(self.cols):
                x, y = bx + c * sz, by + r * sz
                if (r, c) in self.revealed:
                    gdi.fill_rect(x, y, sz, sz, WIN_GRAY)
                    gdi.draw_rect(x, y, sz, sz, WIN_DKGRAY)
                    cnt = self._adj(r, c)
                    if cnt > 0:
                        gdi.draw_text(str(cnt), x + sz // 2, y + sz // 2, gdi.font_sys,
                                      MINE_NUM_COLS.get(cnt, WIN_BLACK), align="center_both")
                elif self.state == "lost" and (r, c) in self.mines:
                    gdi.fill_rect(x, y, sz, sz, WIN_RED if (r, c) == self.hit_boom else WIN_GRAY)
                    gdi.draw_rect(x, y, sz, sz, WIN_DKGRAY)
                    gdi.fill_circle(x + sz // 2, y + sz // 2, 4, WIN_BLACK)
                else:
                    gdi.draw_bevel(x, y, sz, sz, raised=True, fill=WIN_GRAY, thickness=2)
                    if (r, c) in self.flags:
                        gdi.draw_text("P", x + sz // 2, y + sz // 2, gdi.font_sbold, WIN_RED, align="center_both")
                if r == self.cur_r and c == self.cur_c and self.kernel.active_hwnd == self.hwnd:
                    gdi.draw_rect(x + 1, y + 1, sz - 2, sz - 2, WIN_NAVY)
        gdi.set_clip(None)


