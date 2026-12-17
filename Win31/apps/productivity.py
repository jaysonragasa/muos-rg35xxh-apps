#!/usr/bin/env python3
"""Windows 3.1 Accessories: Notepad, Calculator, Clock, Paintbrush."""

import math
import os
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


# ---------------------------------------------------------------------------
# 3. NOTEPAD (NOTEPAD.EXE) — Multi-instance real text editor + Clipboard!
# ---------------------------------------------------------------------------
@Win31AppRegistry.register('notepad')
class NotepadApp(Win31App):
    APP_NAME = "Notepad"
    EXE_NAME = "NOTEPAD.EXE"
    ICON = "notepad"

    def on_create(self, args=None):
        self.path = args if isinstance(args, str) and os.path.isfile(args) else ""
        title = f"Notepad - {os.path.basename(self.path) if self.path else '(Untitled)'}"
        win = self.kernel.create_window(
            self.task, title, w=340, h=236, style=WS_DEFAULT, icon="notepad", min_w=200, min_h=120,
        )
        self.hwnd = win.hwnd
        win.menus = [
            ("File", [
                ("new", "New"),
                ("save", "Save"),
                ("save_as", "Save As..."),
                ("---", "---"),
                ("exit", "Exit"),
            ]),
            ("Edit", [
                ("copy", "Copy Line"),
                ("paste", "Paste"),
                ("time", "Time/Date   F5"),
                ("osk", "On-Screen Keyboard"),
            ]),
        ]
        self.lines = [""]
        self.cur_line = 0
        self.cur_col = 0
        self.scroll = 0
        self.dirty = False
        if self.path:
            self._load_file(self.path)
        else:
            self.lines = [
                "Welcome to Win3.1.Clone Notepad!",
                "Press SELECT for On-Screen Keyboard,",
                "or type with a USB keyboard.",
                "",
            ]
            self.cur_line = 3

    def _load_file(self, path):
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                txt = f.read(128 * 1024).replace("\r\n", "\n")
            self.lines = txt.split("\n") or [""]
            self.path = path
            self.dirty = False
            self.cur_line = 0
            self.cur_col = 0
            win = self.kernel.windows.get(self.hwnd)
            if win:
                win.title = f"Notepad - {os.path.basename(path)}"
        except OSError:
            pass

    def _save_file(self, path=None):
        p = path or self.path
        if not p:
            p = f"/mnt/mmc/win31_note_{self.task.pid}.txt"
        try:
            with open(p, "w", encoding="utf-8", newline="\n") as f:
                f.write("\n".join(self.lines) + "\n")
            self.path = p
            self.dirty = False
            win = self.kernel.windows.get(self.hwnd)
            if win:
                win.title = f"Notepad - {os.path.basename(p)}"
            toast = self.kernel.shell_hooks.get("toast")
            if toast:
                toast(f"Saved {os.path.basename(p)}")
        except OSError as exc:
            toast = self.kernel.shell_hooks.get("toast")
            if toast:
                toast(f"Save error: {exc}")

    def insert_text(self, s: str):
        ln = self.lines[self.cur_line]
        self.lines[self.cur_line] = ln[:self.cur_col] + s + ln[self.cur_col:]
        self.cur_col += len(s)
        self.dirty = True

    def on_message(self, hwnd, msg, wparam=0, lparam=None):
        if msg == WM_CLOSE:
            self.kernel.destroy_window(hwnd)
            return
        if msg == WM_COMMAND:
            if wparam == "new":
                self.lines = [""]
                self.cur_line = 0
                self.cur_col = 0
                self.path = ""
                self.dirty = False
                self.kernel.windows[hwnd].title = "Notepad - (Untitled)"
            elif wparam == "save":
                self._save_file()
            elif wparam == "save_as":
                cb = self.kernel.shell_hooks.get("prompt_osk")
                if cb:
                    cb("Save Notepad As", self.path or "/mnt/mmc/note.txt", lambda v: self._save_file(v.strip()))
            elif wparam == "copy":
                self.kernel.clipboard_text = self.lines[self.cur_line]
                toast = self.kernel.shell_hooks.get("toast")
                if toast:
                    toast("Copied line to Win3.1 Clipboard")
            elif wparam == "paste":
                if self.kernel.clipboard_text:
                    self.insert_text(self.kernel.clipboard_text.replace("\n", " "))
            elif wparam == "time":
                self.insert_text(time.strftime("%H:%M %Y-%m-%d"))
            elif wparam == "osk":
                cb = self.kernel.shell_hooks.get("toggle_inline_osk")
                if cb:
                    cb()
            elif wparam == "exit":
                self.kernel.destroy_window(hwnd)
            return

        if msg == WM_CHAR and isinstance(wparam, str):
            self.insert_text(wparam)
        elif msg == WM_KEYDOWN:
            if wparam == "ENTER":
                ln = self.lines[self.cur_line]
                self.lines[self.cur_line] = ln[:self.cur_col]
                self.lines.insert(self.cur_line + 1, ln[self.cur_col:])
                self.cur_line += 1
                self.cur_col = 0
                self.dirty = True
            elif wparam == "BACKSPACE":
                if self.cur_col > 0:
                    ln = self.lines[self.cur_line]
                    self.lines[self.cur_line] = ln[:self.cur_col - 1] + ln[self.cur_col:]
                    self.cur_col -= 1
                    self.dirty = True
                elif self.cur_line > 0:
                    prev = self.lines[self.cur_line - 1]
                    self.cur_col = len(prev)
                    self.lines[self.cur_line - 1] = prev + self.lines[self.cur_line]
                    del self.lines[self.cur_line]
                    self.cur_line -= 1
                    self.dirty = True
            elif wparam == "UP" and self.cur_line > 0:
                self.cur_line -= 1
                self.cur_col = min(self.cur_col, len(self.lines[self.cur_line]))
            elif wparam == "DOWN" and self.cur_line + 1 < len(self.lines):
                self.cur_line += 1
                self.cur_col = min(self.cur_col, len(self.lines[self.cur_line]))
            elif wparam == "LEFT" and self.cur_col > 0:
                self.cur_col -= 1
            elif wparam == "RIGHT" and self.cur_col < len(self.lines[self.cur_line]):
                self.cur_col += 1
        elif msg == WM_LBUTTONDOWN and lparam:
            win = self.kernel.windows.get(self.hwnd)
            if win:
                cx, cy, _, _ = win.client_rect()
                mx, my = lparam
                li = self.scroll + max(0, (my - cy - 4) // 15)
                if 0 <= li < len(self.lines):
                    self.cur_line = li
                    self.cur_col = max(0, min(len(self.lines[li]), (mx - cx - 6) // 7))
        elif msg == WM_MOUSEWHEEL:
            self.scroll = max(0, min(max(0, len(self.lines) - 6), self.scroll - wparam * 2))

    def on_paint(self, gdi, rect):
        cx, cy, cw, ch = rect
        gdi.set_clip(rect)
        gdi.fill_rect(cx, cy, cw, ch, WIN_WHITE)
        vis = max(1, (ch - 8) // 15)
        if self.cur_line < self.scroll:
            self.scroll = self.cur_line
        elif self.cur_line >= self.scroll + vis:
            self.scroll = self.cur_line - vis + 1
        for i in range(vis):
            idx = self.scroll + i
            if idx >= len(self.lines):
                break
            ry = cy + 4 + i * 15
            gdi.draw_text(self.lines[idx], cx + 6, ry, gdi.font_mono, WIN_BLACK)
            if idx == self.cur_line and self.kernel.active_hwnd == self.hwnd and int(time.time() * 2.2) % 2 == 0:
                px = cx + 6 + self.cur_col * 7
                gdi.fill_rect(px, ry, 2, 13, WIN_BLACK)
        gdi.set_clip(None)


# ---------------------------------------------------------------------------
# 4. CALCULATOR (CALC.EXE)
# ---------------------------------------------------------------------------
CALC_ROWS = [
    [("MC", WIN_RED), ("7", WIN_BLUE), ("8", WIN_BLUE), ("9", WIN_BLUE), ("/", WIN_RED), ("sqrt", WIN_BLUE)],
    [("MR", WIN_RED), ("4", WIN_BLUE), ("5", WIN_BLUE), ("6", WIN_BLUE), ("*", WIN_RED), ("%", WIN_BLUE)],
    [("MS", WIN_RED), ("1", WIN_BLUE), ("2", WIN_BLUE), ("3", WIN_BLUE), ("-", WIN_RED), ("1/x", WIN_BLUE)],
    [("M+", WIN_RED), ("0", WIN_BLUE), ("+/-", WIN_BLUE), (".", WIN_BLUE), ("+", WIN_RED), ("=", WIN_RED)],
]


@Win31AppRegistry.register('calc')
class CalculatorApp(Win31App):
    APP_NAME = "Calculator"
    EXE_NAME = "CALC.EXE"
    ICON = "calc"

    def on_create(self, args=None):
        win = self.kernel.create_window(
            self.task, "Calculator", w=234, h=222, style=WS_FIXED, icon="calc", min_w=234, min_h=222,
        )
        self.hwnd = win.hwnd
        win.menus = [
            ("Edit", [("copy", "Copy"), ("paste", "Paste")]),
        ]
        self.disp = "0"
        self.acc = 0.0
        self.op = ""
        self.new_num = True
        self.mem = 0.0
        self.btn_hits = []

    def _press(self, k: str):
        try:
            cur = float(self.disp)
        except ValueError:
            cur = 0.0
        if k in "0123456789":
            self.disp = k if (self.new_num or self.disp == "0") else (self.disp + k)[:14]
            self.new_num = False
        elif k == ".":
            if self.new_num:
                self.disp = "0."
                self.new_num = False
            elif "." not in self.disp:
                self.disp += "."
        elif k == "C":
            self.disp, self.acc, self.op, self.new_num = "0", 0.0, "", True
        elif k == "CE":
            self.disp, self.new_num = "0", True
        elif k == "Back":
            self.disp = self.disp[:-1] if len(self.disp) > 1 else "0"
        elif k == "+/-":
            self.disp = str(-cur).rstrip("0").rstrip(".") or "0"
        elif k == "sqrt":
            self.disp = f"{math.sqrt(max(0.0, cur)):.8g}"
            self.new_num = True
        elif k == "1/x":
            self.disp = f"{1.0 / cur:.8g}" if cur != 0 else "Err"
            self.new_num = True
        elif k == "%":
            self.disp = f"{self.acc * cur / 100.0:.8g}"
            self.new_num = True
        elif k == "MC":
            self.mem = 0.0
        elif k == "MR":
            self.disp = f"{self.mem:.8g}"
            self.new_num = True
        elif k == "MS":
            self.mem = cur
            self.new_num = True
        elif k == "M+":
            self.mem += cur
            self.new_num = True
        elif k in ("+", "-", "*", "/", "="):
            if self.op and not self.new_num:
                if self.op == "+":
                    self.acc += cur
                elif self.op == "-":
                    self.acc -= cur
                elif self.op == "*":
                    self.acc *= cur
                elif self.op == "/":
                    self.acc = self.acc / cur if cur != 0 else 0.0
                self.disp = f"{self.acc:.10g}"
            else:
                self.acc = cur
            self.op = "" if k == "=" else k
            self.new_num = True

    def on_message(self, hwnd, msg, wparam=0, lparam=None):
        if msg == WM_CLOSE:
            self.kernel.destroy_window(hwnd)
        elif msg == WM_COMMAND:
            if wparam == "copy":
                self.kernel.clipboard_text = self.disp
            elif wparam == "paste":
                try:
                    self.disp = f"{float(self.kernel.clipboard_text):.10g}"
                except ValueError:
                    pass
        elif msg == WM_LBUTTONDOWN and lparam:
            mx, my = lparam
            for x1, y1, x2, y2, k in self.btn_hits:
                if x1 <= mx < x2 and y1 <= my < y2:
                    self._press(k)
                    return
        elif msg == WM_CHAR and isinstance(wparam, str):
            if wparam in "0123456789.+-*/=":
                self._press(wparam)
        elif msg == WM_KEYDOWN:
            if wparam == "ENTER":
                self._press("=")
            elif wparam == "BACKSPACE":
                self._press("Back")

    def on_paint(self, gdi, rect):
        cx, cy, cw, ch = rect
        gdi.set_clip(rect)
        gdi.fill_rect(cx, cy, cw, ch, WIN_GRAY)
        # Numeric readout box
        gdi.fill_rect(cx + 8, cy + 8, cw - 16, 24, WIN_WHITE)
        gdi.draw_rect(cx + 8, cy + 8, cw - 16, 24, WIN_BLACK)
        gdi.draw_text(self.disp, cx + cw - 14, cy + 20, gdi.font_sys, WIN_BLACK, align="right")

        self.btn_hits = []
        # Memory badge + Back / CE / C row
        gdi.draw_bevel(cx + 8, cy + 38, 30, 22, raised=False, fill=WIN_GRAY, thickness=1)
        if self.mem != 0.0:
            gdi.draw_text("M", cx + 23, cy + 49, gdi.font_sys, WIN_BLACK, align="center_both")
        for idx, (lbl, bx, bw) in enumerate((("Back", cx + 46, 56), ("CE", cx + 106, 54), ("C", cx + 164, 54))):
            gdi.draw_button_3d(bx, cy + 38, bw, 22, lbl, font=gdi.font_sbold, text_col=WIN_MAROON)
            self.btn_hits.append((bx, cy + 38, bx + bw, cy + 60, lbl))

        # 4x6 Grid
        for r_i, row in enumerate(CALC_ROWS):
            ry = cy + 66 + r_i * 27
            for c_i, (lbl, col) in enumerate(row):
                rx = cx + 8 + c_i * 36
                gdi.draw_button_3d(rx, ry, 32, 23, lbl, font=gdi.font_sbold, text_col=col)
                self.btn_hits.append((rx, ry, rx + 32, ry + 23, lbl))
        gdi.set_clip(None)


# ---------------------------------------------------------------------------
# 5. CLOCK (CLOCK.EXE) — Live Analog & Digital ticking via KRNL386 WM_TIMER!
# ---------------------------------------------------------------------------
@Win31AppRegistry.register('clock')
class ClockApp(Win31App):
    APP_NAME = "Clock"
    EXE_NAME = "CLOCK.EXE"
    ICON = "clock"

    def on_create(self, args=None):
        win = self.kernel.create_window(
            self.task, "Clock", x=454, y=16, w=170, h=190,
            style=WS_DEFAULT, icon="clock", min_w=130, min_h=130,
        )
        self.hwnd = win.hwnd
        win.menus = [
            ("Settings", [
                ("analog", "Analog"),
                ("digital", "Digital"),
                ("seconds", "Toggle Seconds"),
            ]),
        ]
        self.analog = True
        self.show_secs = True
        self.now_t = time.localtime()
        self.kernel.set_timer(self.hwnd, 1, 250)

    def on_message(self, hwnd, msg, wparam=0, lparam=None):
        if msg == WM_CLOSE:
            self.kernel.destroy_window(hwnd)
        elif msg == WM_TIMER:
            self.now_t = time.localtime()
        elif msg == WM_COMMAND:
            if wparam == "analog":
                self.analog = True
            elif wparam == "digital":
                self.analog = False
            elif wparam == "seconds":
                self.show_secs = not self.show_secs

    def on_paint(self, gdi, rect):
        cx, cy, cw, ch = rect
        gdi.set_clip(rect)
        gdi.fill_rect(cx, cy, cw, ch, WIN_GRAY)
        t = self.now_t
        if not self.analog:
            fmt = "%H:%M:%S" if self.show_secs else "%H:%M"
            gdi.draw_text(time.strftime(fmt, t), cx + cw // 2, cy + ch // 2 - 8,
                          gdi.font_big, WIN_NAVY, align="center_both")
            gdi.draw_text(time.strftime("%a %b %d, %Y", t), cx + cw // 2, cy + ch // 2 + 18,
                          gdi.font_small, WIN_BLACK, align="center_both")
        else:
            ox, oy = cx + cw // 2, cy + ch // 2
            rad = max(24, min(cw, ch) // 2 - 12)
            # Hour tick squares (classic Win 3.1 Teal/Blue markers!)
            for h in range(12):
                ang = math.radians(h * 30 - 90)
                tx = int(ox + math.cos(ang) * rad)
                ty = int(oy + math.sin(ang) * rad)
                if h % 3 == 0:
                    gdi.fill_rect(tx - 3, ty - 3, 6, 6, WIN_TEAL)
                    gdi.draw_rect(tx - 3, ty - 3, 6, 6, WIN_BLACK)
                else:
                    gdi.fill_rect(tx - 2, ty - 2, 4, 4, WIN_TEAL)
            hr = (t.tm_hour % 12) + t.tm_min / 60.0
            mn = t.tm_min + t.tm_sec / 60.0
            ha = math.radians(hr * 30 - 90)
            ma = math.radians(mn * 6 - 90)
            sa = math.radians(t.tm_sec * 6 - 90)
            gdi.draw_line(ox, oy, int(ox + math.cos(ha) * rad * 0.55), int(oy + math.sin(ha) * rad * 0.55), WIN_NAVY)
            gdi.draw_line(ox + 1, oy, int(ox + math.cos(ha) * rad * 0.55) + 1, int(oy + math.sin(ha) * rad * 0.55), WIN_NAVY)
            gdi.draw_line(ox, oy, int(ox + math.cos(ma) * rad * 0.80), int(oy + math.sin(ma) * rad * 0.80), WIN_BLACK)
            if self.show_secs:
                gdi.draw_line(ox, oy, int(ox + math.cos(sa) * rad * 0.86), int(oy + math.sin(sa) * rad * 0.86), WIN_RED)
            gdi.fill_circle(ox, oy, 3, WIN_BLACK)
        gdi.set_clip(None)


# ---------------------------------------------------------------------------
# 6. PAINTBRUSH (PBRUSH.EXE) — Classic 16-Color VGA Win 3.1 Paint!
# ---------------------------------------------------------------------------
@Win31AppRegistry.register('paint', 'pbrush')
class PaintbrushApp(Win31App):
    APP_NAME = "Paintbrush"
    EXE_NAME = "PBRUSH.EXE"
    ICON = "paint"

    def on_create(self, args=None):
        win = self.kernel.create_window(
            self.task, "Paintbrush - (Untitled)", w=390, h=280,
            style=WS_DEFAULT, icon="paint", min_w=240, min_h=180,
        )
        self.hwnd = win.hwnd
        win.menus = [
            ("File", [("new", "New Canvas"), ("exit", "Exit")]),
            ("Options", [("sz2", "Brush 2px"), ("sz5", "Brush 5px"), ("sz10", "Brush 10px")]),
        ]
        self.color = WIN_BLACK
        self.size = 4
        self.strokes = []  # list of (color, size, [(x, y), ...])
        self.drawing = False
        self.pal_hits = []

    def on_message(self, hwnd, msg, wparam=0, lparam=None):
        if msg == WM_CLOSE:
            self.kernel.destroy_window(hwnd)
        elif msg == WM_COMMAND:
            if wparam == "new":
                self.strokes.clear()
            elif wparam == "sz2":
                self.size = 2
            elif wparam == "sz5":
                self.size = 5
            elif wparam == "sz10":
                self.size = 10
            elif wparam == "exit":
                self.kernel.destroy_window(hwnd)
        elif msg == WM_LBUTTONDOWN and lparam:
            mx, my = lparam
            for x1, y1, x2, y2, col in self.pal_hits:
                if x1 <= mx < x2 and y1 <= my < y2:
                    self.color = col
                    return
            win = self.kernel.windows.get(self.hwnd)
            if win:
                cx, cy, cw, ch = win.client_rect()
                if cx <= mx < cx + cw and cy <= my < cy + ch - 26:
                    self.drawing = True
                    self.strokes.append((self.color, self.size, [(mx - cx, my - cy)]))
        elif msg == WM_MOUSEMOVE and lparam and self.drawing and self.strokes:
            win = self.kernel.windows.get(self.hwnd)
            if win:
                cx, cy, cw, ch = win.client_rect()
                mx, my = lparam
                if cx <= mx < cx + cw and cy <= my < cy + ch - 26:
                    self.strokes[-1][2].append((mx - cx, my - cy))
        elif msg == WM_LBUTTONUP:
            self.drawing = False

    def on_paint(self, gdi, rect):
        cx, cy, cw, ch = rect
        gdi.set_clip(rect)
        canv_h = max(20, ch - 26)
        gdi.fill_rect(cx, cy, cw, canv_h, WIN_WHITE)
        for col, sz, pts in self.strokes:
            for i, (px, py) in enumerate(pts):
                gdi.fill_circle(cx + px, cy + py, max(1, sz // 2), col)
                if i > 0:
                    lx, ly = pts[i - 1]
                    gdi.draw_line(cx + lx, cy + ly, cx + px, cy + py, col)

        # Bottom classic 16-color VGA Palette
        py = cy + canv_h
        gdi.fill_rect(cx, py, cw, 26, WIN_GRAY)
        gdi.draw_line(cx, py, cx + cw, py, WIN_BLACK)
        gdi.fill_rect(cx + 4, py + 4, 22, 18, self.color)
        gdi.draw_rect(cx + 4, py + 4, 22, 18, WIN_BLACK)
        self.pal_hits = []
        sw = max(12, min(20, (cw - 34) // 16))
        for i, col in enumerate(VGA_PALETTE_16):
            sx = cx + 30 + i * sw
            gdi.fill_rect(sx, py + 4, sw - 2, 18, col)
            gdi.draw_rect(sx, py + 4, sw - 2, 18, WIN_BLACK)
            self.pal_hits.append((sx, py + 4, sx + sw - 2, py + 22, col))
        gdi.set_clip(None)


