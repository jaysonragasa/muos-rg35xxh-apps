#!/usr/bin/env python3
"""
Microsoft Windows 3.1 Class-A Clone for Anbernic RG35XX H (muOS / 640x480).
Runs a real cooperative multitasking kernel (KRNL386), authentic 1992 VGA USER/GDI
window manager, multi-instance classic apps, and Microsoft SkiFree!
"""

import ctypes
import os
import signal
import sys
import time

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from gdi import (
    Win31GDI, SDL_Event, sdl,
    WIN_BLACK, WIN_WHITE, WIN_GRAY, WIN_LTGRAY, WIN_DKGRAY, WIN_TEAL,
    WIN_NAVY, WIN_BLUE, WIN_CYAN, WIN_GREEN, WIN_RED, WIN_YELLOW, WIN_MAROON,
)
from kernel import (
    Win31Kernel, SCREEN_W, SCREEN_H,
    WM_COMMAND, WM_KEYDOWN, WM_CHAR, WM_CLOSE,
    WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP, WM_LBUTTONDBLCLK,
    WM_RBUTTONDOWN, WM_MOUSEWHEEL,
)
from apps import register_all_apps

INI_PATH = os.path.join(APP_DIR, "win31_ini.json")

# RG35XX H muOS-Keys button indices
BTN_VOL_DOWN = 1
BTN_VOL_UP   = 2
BTN_A        = 3
BTN_B        = 4
BTN_Y        = 5
BTN_X        = 6
BTN_L1       = 7
BTN_R1       = 8
BTN_SELECT   = 9
BTN_START    = 10
BTN_F        = 11
BTN_L3       = 12
BTN_L2       = 13
BTN_R2       = 14
BTN_R3       = 15

OSK_ABC = [
    list("1234567890"),
    list("qwertyuiop"),
    list("asdfghjkl."),
    list("zxcvbnm_-/"),
    ["CAPS", "SYM", "SPACE", "BKSP", "ENTER"],
]
OSK_SYM = [
    list("1234567890"),
    list("{}[]()\"':;"),
    list(",.=+-_/\\|~"),
    list("!@#$%^&*<>"),
    ["ABC", "CLEAR", "SPACE", "BKSP", "ENTER"],
]


class Win31Desktop:
    """Main Windows 3.1 Desktop Shell, Input Router, Dialogs, and Compositor."""

    def __init__(self, skip_splash: bool = False):
        self.gdi = Win31GDI(SCREEN_W, SCREEN_H)
        self.kernel = Win31Kernel(INI_PATH)
        self.joy = sdl.SDL_JoystickOpen(0) if sdl.SDL_NumJoysticks() > 0 else None
        self.joy_axes = sdl.SDL_JoystickNumAxes(self.joy) if self.joy else 0

        # Register all launchable Win 3.1 applications (Open/Closed via Win31AppRegistry)
        register_all_apps(self.kernel)

        # Mouse & Left Stick Cursor (with B + Stick Slow Precision Mode!)
        self.mx = float(SCREEN_W // 2)
        self.my = float(SCREEN_H // 2)
        self.mouse_slow = False
        self.btn_held = {}
        self.b_used_as_mod = False
        self.dpad_dir = (0, 0)
        self.dpad_next_rep = 0.0
        self.rstick_next_scroll = 0.0
        self.last_frame_t = time.time()

        # Window move / resize drag state
        self.drag_win = None   # {"hwnd", "mode", "sx", "sy", "ox", "oy", "ow", "oh"}
        self.last_click_t = 0.0
        self.last_click_key = None
        self.dropdown_hits = []

        # Shell Overlays: None | "tasklist" | "about" | "help" | "exit"
        self.overlay = None
        self.overlay_hits = []
        self.tl_sel = 0

        # Compact Bottom Docked OSK (40% default = 192px, resizable via top gripper!)
        self.osk_open = False
        self.osk_inline = True
        self.osk_title = ""
        self.osk_text = ""
        self.osk_cb = None
        self.osk_caps = False
        self.osk_sym = False
        self.osk_row = 1
        self.osk_col = 0
        self.osk_h = 192
        self.osk_dragging = False
        self.osk_hits = []

        self.toast_msg = ""
        self.toast_until = 0.0
        self.splash_until = 0.0 if skip_splash else (time.time() + 1.2)

        # Wire shell hooks so Win31Apps can invoke OSK, Run, Task List, Exit, etc.
        self.kernel.shell_hooks = {
            "toast": self.show_toast,
            "open_tasklist": self.open_tasklist,
            "open_about": lambda: self._set_overlay("about"),
            "open_help": lambda: self._set_overlay("help"),
            "confirm_exit": lambda: self._set_overlay("exit"),
            "open_run": self.open_run_dialog,
            "prompt_osk": self.open_prompt_osk,
            "toggle_inline_osk": self.toggle_inline_osk,
            "is_r2_held": lambda: bool(self.btn_held.get(BTN_R2)),
        }

        # Boot default Windows 3.1 desktop: Program Manager + live ticking Clock!
        self.kernel.spawn("progman")
        self.kernel.spawn("clock")
        # Focus Program Manager on startup
        for t in self.kernel.tasks.values():
            if t.exe_name == "PROGMAN.EXE" and t.hwnds:
                self.kernel.focus_window(t.hwnds[0])
                break

    def show_toast(self, msg: str, dur: float = 2.0):
        self.toast_msg = msg
        self.toast_until = time.time() + dur

    def _set_overlay(self, name):
        self.overlay = name
        self.tl_sel = 0

    def open_tasklist(self):
        self.overlay = "tasklist"
        self.tl_sel = 0

    def open_run_dialog(self):
        def _run(cmd: str):
            cmd = cmd.strip().lower()
            if not cmd:
                return
            t = self.kernel.spawn(cmd)
            if t:
                self.show_toast(f"Launched {t.exe_name} (PID {t.pid})")
            else:
                self.show_toast(f"Cannot find '{cmd}' (try: ski, mine, notepad, calc, clock, kernel)")
        self.open_prompt_osk("Run Application (ski/mine/notepad/calc/clock/dos/kernel)", "ski", _run)

    def open_prompt_osk(self, title: str, initial: str, cb):
        self.osk_open = True
        self.osk_inline = False
        self.osk_title = title
        self.osk_text = initial
        self.osk_cb = cb
        self.osk_caps = False
        self.osk_sym = False
        sdl.SDL_StartTextInput()

    def toggle_inline_osk(self):
        if self.osk_open:
            self.osk_open = False
            self.osk_cb = None
            sdl.SDL_StopTextInput()
        else:
            self.osk_open = True
            self.osk_inline = True
            self.osk_title = "Win 3.1 Keyboard"
            self.osk_cb = None
            sdl.SDL_StartTextInput()

    # -----------------------------------------------------------------------
    # Mouse & Window Manager Interaction
    # -----------------------------------------------------------------------
    def _is_dbl(self, key) -> bool:
        now = time.time()
        ok = (self.last_click_key == key and (now - self.last_click_t) <= 0.45)
        if ok:
            self.last_click_key = None
            self.last_click_t = 0.0
        else:
            self.last_click_key = key
            self.last_click_t = now
        return ok

    def _cursor_shape(self) -> str:
        if self.osk_dragging:
            return "vres"
        if self.osk_open and abs(self.my - (SCREEN_H - self.osk_h + 4)) <= 8:
            return "vres"
        if self.drag_win:
            m = self.drag_win["mode"]
            if m in ("LEFT", "RIGHT"):
                return "hres"
            if m in ("TOP", "BOTTOM", "BOTTOMRIGHT", "BOTTOMLEFT", "TOPRIGHT", "TOPLEFT"):
                return "vres"
            return "arrow"
        if self.overlay is None:
            w, ht = self.kernel.window_at(int(self.mx), int(self.my))
            if w and ht in ("LEFT", "RIGHT"):
                return "hres"
            if w and ht in ("TOP", "BOTTOM", "BOTTOMRIGHT", "BOTTOMLEFT", "TOPRIGHT", "TOPLEFT"):
                return "vres"
        return "arrow"

    def _on_mouse_move(self, x: float, y: float):
        self.mx = max(0.0, min(SCREEN_W - 1.0, float(x)))
        self.my = max(0.0, min(SCREEN_H - 1.0, float(y)))
        ix, iy = int(self.mx), int(self.my)

        if self.osk_dragging:
            self.osk_h = max(144, min(340, SCREEN_H - iy))
            return

        if self.drag_win:
            dw = self.drag_win
            win = self.kernel.windows.get(dw["hwnd"])
            if not win:
                self.drag_win = None
                return
            dx = ix - dw["sx"]
            dy = iy - dw["sy"]
            m = dw["mode"]
            if m == "CAPTION":
                win.x = max(-win.w + 60, min(SCREEN_W - 40, dw["ox"] + dx))
                win.y = max(0, min(SCREEN_H - 26, dw["oy"] + dy))
            else:
                nx, ny, nw, nh = dw["ox"], dw["oy"], dw["ow"], dw["oh"]
                if "RIGHT" in m:
                    nw = max(win.min_w, min(SCREEN_W - nx, dw["ow"] + dx))
                if "BOTTOM" in m:
                    nh = max(win.min_h, min(SCREEN_H - ny, dw["oh"] + dy))
                if "LEFT" in m:
                    new_w = max(win.min_w, dw["ow"] - dx)
                    nx = dw["ox"] + (dw["ow"] - new_w)
                    nw = new_w
                if "TOP" in m:
                    new_h = max(win.min_h, dw["oh"] - dy)
                    ny = max(0, dw["oy"] + (dw["oh"] - new_h))
                    nh = new_h
                win.x, win.y, win.w, win.h = nx, ny, nw, nh
            return

        if self.overlay is None and not (self.osk_open and iy >= SCREEN_H - self.osk_h):
            w, ht = self.kernel.window_at(ix, iy)
            if w and ht == "CLIENT":
                self.kernel.send_message(w.hwnd, WM_MOUSEMOVE, 0, (ix, iy))

    def _on_mouse_up(self, mbtn: int, mx: int, my: int):
        if mbtn == 1 and self.osk_dragging:
            self.osk_dragging = False
            return
        if mbtn == 1 and self.drag_win:
            self.drag_win = None
            return
        if self.overlay is None and self.kernel.active_hwnd in self.kernel.windows:
            self.kernel.send_message(self.kernel.active_hwnd, WM_LBUTTONUP, mbtn, (mx, my))

    def _on_mouse_down(self, mbtn: int, mx: int, my: int):
        if time.time() < self.splash_until:
            self.splash_until = 0.0
            return

        # 1. Docked OSK hits (top priority when open!)
        if self.osk_open and my >= SCREEN_H - self.osk_h - 4:
            for x1, y1, x2, y2, kind, val in reversed(self.osk_hits):
                if x1 <= mx < x2 and y1 <= my < y2:
                    if kind == "osk_grip" and mbtn == 1:
                        self.osk_dragging = True
                    elif kind == "osk_close":
                        self.osk_open = False
                        self.osk_cb = None
                        sdl.SDL_StopTextInput()
                    elif kind == "osk_key" and mbtn == 1:
                        self.osk_row, self.osk_col = val
                        self._osk_activate_key()
                    return
            return

        # 2. Shell modal overlays (Task List / About / Help / Exit)
        if self.overlay is not None:
            for x1, y1, x2, y2, kind, val in reversed(self.overlay_hits):
                if x1 <= mx < x2 and y1 <= my < y2:
                    self._handle_overlay_click(kind, val)
                    return
            return

        # 3. Active window dropdown menu hits
        act = self.kernel.windows.get(self.kernel.active_hwnd)
        if act and act.active_menu != -1:
            for x1, y1, x2, y2, cid in self.dropdown_hits:
                if x1 <= mx < x2 and y1 <= my < y2:
                    act.active_menu = -1
                    self._exec_window_cmd(act, cid)
                    return
            act.active_menu = -1

        # 4. Window Manager hit-testing
        win, ht = self.kernel.window_at(mx, my)
        if win is None or ht == "DESKTOP":
            if mbtn == 1 and self._is_dbl("desktop"):
                self.open_tasklist()
            elif mbtn == 3:
                self.open_tasklist()
            return

        if ht == "MINICON":
            if mbtn == 1 and self._is_dbl(("min", win.hwnd)):
                self.kernel.restore_window(win.hwnd)
            elif mbtn == 3:
                self.kernel.restore_window(win.hwnd)
            return

        self.kernel.focus_window(win.hwnd)

        if ht == "SYSMENU":
            if mbtn == 1 and self._is_dbl(("sys", win.hwnd)):
                self.kernel.send_message(win.hwnd, WM_CLOSE, 0, None)
            else:
                win.active_menu = -2 if win.active_menu != -2 else -1
            return
        if ht == "MINBUTTON" and mbtn == 1:
            self.kernel.minimize_window(win.hwnd)
            return
        if ht == "MAXBUTTON" and mbtn == 1:
            self.kernel.maximize_window(win.hwnd)
            return
        if ht == "CAPTION" and mbtn == 1:
            if self._is_dbl(("cap", win.hwnd)):
                self.kernel.maximize_window(win.hwnd)
            elif not win.maximized:
                self.drag_win = {
                    "hwnd": win.hwnd, "mode": "CAPTION",
                    "sx": mx, "sy": my, "ox": win.x, "oy": win.y, "ow": win.w, "oh": win.h,
                }
            return
        if ht in ("LEFT", "RIGHT", "TOP", "BOTTOM", "TOPLEFT", "TOPRIGHT", "BOTTOMLEFT", "BOTTOMRIGHT") and mbtn == 1:
            self.drag_win = {
                "hwnd": win.hwnd, "mode": ht,
                "sx": mx, "sy": my, "ox": win.x, "oy": win.y, "ow": win.w, "oh": win.h,
            }
            return
        if ht == "MENUBAR" and mbtn == 1:
            mbx, _, _, _ = win.menubar_rect()
            cx = mbx + 4
            for i, (mlbl, _) in enumerate(win.menus):
                mw, _ = self.gdi.measure_text(mlbl, self.gdi.font_body)
                pw = mw + 12
                if cx <= mx < cx + pw:
                    win.active_menu = i if win.active_menu != i else -1
                    return
                cx += pw
            return
        if ht == "CLIENT":
            if mbtn == 3:
                self.kernel.send_message(win.hwnd, WM_RBUTTONDOWN, 0, (mx, my))
            elif mbtn == 1:
                if self._is_dbl(("cli", win.hwnd, mx // 14, my // 14)):
                    self.kernel.send_message(win.hwnd, WM_LBUTTONDBLCLK, 0, (mx, my))
                else:
                    self.kernel.send_message(win.hwnd, WM_LBUTTONDOWN, 0, (mx, my))

    def _exec_window_cmd(self, win, cid: str):
        if cid == "sys_restore":
            self.kernel.restore_window(win.hwnd)
        elif cid == "sys_minimize":
            self.kernel.minimize_window(win.hwnd)
        elif cid == "sys_maximize":
            self.kernel.maximize_window(win.hwnd)
        elif cid == "sys_close":
            self.kernel.send_message(win.hwnd, WM_CLOSE, 0, None)
        else:
            self.kernel.send_message(win.hwnd, WM_COMMAND, cid, None)

    def _handle_overlay_click(self, kind: str, val):
        if self.overlay == "tasklist":
            tasks = list(self.kernel.tasks.values())
            if kind == "tl_row":
                self.tl_sel = val
            elif kind == "tl_btn":
                if val == "switch" and 0 <= self.tl_sel < len(tasks):
                    t = tasks[self.tl_sel]
                    self.overlay = None
                    if t.hwnds:
                        self.kernel.focus_window(t.hwnds[0])
                elif val == "end" and 0 <= self.tl_sel < len(tasks):
                    self.kernel.kill_task(tasks[self.tl_sel].pid)
                    self.tl_sel = max(0, min(self.tl_sel, len(self.kernel.tasks) - 1))
                elif val == "cascade":
                    self.overlay = None
                    self.kernel.cascade_windows()
                elif val == "tile":
                    self.overlay = None
                    self.kernel.tile_windows()
                elif val == "arrange":
                    self.overlay = None
                    self.kernel.arrange_minimized_icons()
                elif val == "kernel":
                    self.overlay = None
                    self.kernel.spawn("kernel")
                elif val == "cancel":
                    self.overlay = None
                elif val == "exit":
                    self.overlay = "exit"
        elif self.overlay == "exit":
            if kind == "exit_ok":
                self.kernel.running = False
            elif kind == "exit_cancel":
                self.overlay = None
        elif self.overlay in ("about", "help"):
            if kind == "ov_close":
                self.overlay = None

    def _osk_activate_key(self):
        rows = OSK_SYM if self.osk_sym else OSK_ABC
        ch = rows[self.osk_row][self.osk_col]
        if ch == "CAPS":
            self.osk_caps = not self.osk_caps
        elif ch in ("SYM", "ABC"):
            self.osk_sym = not self.osk_sym
            nr = OSK_SYM if self.osk_sym else OSK_ABC
            self.osk_row = min(self.osk_row, len(nr) - 1)
            self.osk_col = min(self.osk_col, len(nr[self.osk_row]) - 1)
        elif ch == "CLEAR":
            self.osk_text = ""
        elif ch == "SPACE":
            if self.osk_inline:
                if self.kernel.active_hwnd in self.kernel.windows:
                    self.kernel.send_message(self.kernel.active_hwnd, WM_CHAR, " ", None)
            else:
                self.osk_text += " "
        elif ch == "BKSP":
            if self.osk_inline:
                if self.kernel.active_hwnd in self.kernel.windows:
                    self.kernel.send_message(self.kernel.active_hwnd, WM_KEYDOWN, "BACKSPACE", None)
            else:
                self.osk_text = self.osk_text[:-1]
        elif ch == "ENTER":
            if self.osk_inline:
                if self.kernel.active_hwnd in self.kernel.windows:
                    self.kernel.send_message(self.kernel.active_hwnd, WM_KEYDOWN, "ENTER", None)
            else:
                cb, txt = self.osk_cb, self.osk_text
                self.osk_open = False
                self.osk_cb = None
                sdl.SDL_StopTextInput()
                if cb:
                    cb(txt)
        else:
            out = ch.upper() if (self.osk_caps and not self.osk_sym) else ch
            if self.osk_inline:
                if self.kernel.active_hwnd in self.kernel.windows:
                    self.kernel.send_message(self.kernel.active_hwnd, WM_CHAR, out, None)
            else:
                if len(self.osk_text) < 80:
                    self.osk_text += out

    # -----------------------------------------------------------------------
    # Hardware Input Polling (Mouse + Stick + B+Stick Slow + D-Pad + Keyboard)
    # -----------------------------------------------------------------------
    def poll_inputs(self):
        now = time.time()
        dt = max(0.001, min(0.06, now - self.last_frame_t))
        self.last_frame_t = now

        ev = SDL_Event()
        while sdl.SDL_PollEvent(ctypes.byref(ev)):
            etype = int.from_bytes(ev.raw[0:4], "little")
            if etype == 0x100:
                self.kernel.running = False
            elif etype == 0x400:  # SDL_MOUSEMOTION
                mx = int.from_bytes(ev.raw[20:24], "little", signed=True)
                my = int.from_bytes(ev.raw[24:28], "little", signed=True)
                self._on_mouse_move(mx, my)
            elif etype == 0x401:  # SDL_MOUSEBUTTONDOWN
                mbtn = int(ev.raw[16])
                mx = int.from_bytes(ev.raw[20:24], "little", signed=True)
                my = int.from_bytes(ev.raw[24:28], "little", signed=True)
                self._on_mouse_move(mx, my)
                self._on_mouse_down(mbtn, mx, my)
            elif etype == 0x402:  # SDL_MOUSEBUTTONUP
                mbtn = int(ev.raw[16])
                mx = int.from_bytes(ev.raw[20:24], "little", signed=True)
                my = int.from_bytes(ev.raw[24:28], "little", signed=True)
                self._on_mouse_up(mbtn, mx, my)
            elif etype == 0x403:  # SDL_MOUSEWHEEL
                wy = int.from_bytes(ev.raw[20:24], "little", signed=True)
                if int.from_bytes(ev.raw[24:28], "little") == 1:
                    wy = -wy
                if wy != 0 and self.kernel.active_hwnd in self.kernel.windows:
                    self.kernel.send_message(self.kernel.active_hwnd, WM_MOUSEWHEEL, wy, None)
            elif etype == 0x303:  # SDL_TEXTINPUT
                txt = bytes(ev.raw[12:44]).split(b"\x00", 1)[0].decode("utf-8", "ignore")
                if txt:
                    if self.osk_open and not self.osk_inline:
                        self.osk_text += txt
                    elif self.kernel.active_hwnd in self.kernel.windows:
                        self.kernel.send_message(self.kernel.active_hwnd, WM_CHAR, txt, None)
            elif etype == 0x300:  # SDL_KEYDOWN
                sym = int.from_bytes(ev.raw[20:24], "little")
                if time.time() < self.splash_until:
                    self.splash_until = 0.0
                    continue
                if sym == 27:  # ESC
                    if self.osk_open:
                        self.osk_open = False
                    elif self.overlay:
                        self.overlay = None
                elif sym == 13:
                    if self.osk_open and not self.osk_inline:
                        cb, txt = self.osk_cb, self.osk_text
                        self.osk_open = False
                        self.osk_cb = None
                        if cb:
                            cb(txt)
                    elif self.kernel.active_hwnd in self.kernel.windows:
                        self.kernel.send_message(self.kernel.active_hwnd, WM_KEYDOWN, "ENTER", None)
                elif sym == 8:
                    if self.osk_open and not self.osk_inline:
                        self.osk_text = self.osk_text[:-1]
                    elif self.kernel.active_hwnd in self.kernel.windows:
                        self.kernel.send_message(self.kernel.active_hwnd, WM_KEYDOWN, "BACKSPACE", None)
                elif sym == 1073741906:
                    self._dispatch_dpad(0, -1)
                elif sym == 1073741905:
                    self._dispatch_dpad(0, 1)
                elif sym == 1073741904:
                    self._dispatch_dpad(-1, 0)
                elif sym == 1073741903:
                    self._dispatch_dpad(1, 0)
                elif sym == 32:
                    if self.kernel.active_hwnd in self.kernel.windows:
                        self.kernel.send_message(self.kernel.active_hwnd, WM_KEYDOWN, "SPACE", None)
                elif sym == ord("f"):
                    if self.kernel.active_hwnd in self.kernel.windows:
                        self.kernel.send_message(self.kernel.active_hwnd, WM_KEYDOWN, "F", None)
            elif etype == 0x603:  # SDL_JOYBUTTONDOWN
                btn = int(ev.raw[12])
                self.btn_held[btn] = True
                if time.time() < self.splash_until:
                    self.splash_until = 0.0
                    continue
                if (self.btn_held.get(BTN_F) and btn == BTN_START) or (self.btn_held.get(BTN_START) and btn == BTN_F):
                    self.kernel.running = False
                    continue
                if btn == BTN_B:
                    self.b_used_as_mod = False
                elif btn in (BTN_A, BTN_L3):
                    if self.btn_held.get(BTN_B):
                        self.b_used_as_mod = True
                    self._on_mouse_down(1, int(self.mx), int(self.my))
                elif btn == BTN_X:
                    if self.btn_held.get(BTN_B):
                        self.b_used_as_mod = True
                    self._on_mouse_down(3, int(self.mx), int(self.my))
                elif btn == BTN_Y:
                    if self.osk_open:
                        if self.osk_inline:
                            if self.kernel.active_hwnd in self.kernel.windows:
                                self.kernel.send_message(self.kernel.active_hwnd, WM_KEYDOWN, "BACKSPACE", None)
                        else:
                            self.osk_text = self.osk_text[:-1]
                    elif self.kernel.active_hwnd in self.kernel.windows:
                        self.kernel.send_message(self.kernel.active_hwnd, WM_KEYDOWN, "Y", None)
                elif btn == BTN_L1:
                    if self.osk_open:
                        self.osk_sym = not self.osk_sym
                    else:
                        self.kernel.cycle_focus(-1)
                elif btn == BTN_R1:
                    if self.osk_open:
                        self.osk_sym = not self.osk_sym
                    else:
                        self.kernel.cycle_focus(+1)
                elif btn == BTN_START:
                    if self.osk_open and not self.osk_inline:
                        cb, txt = self.osk_cb, self.osk_text
                        self.osk_open = False
                        self.osk_cb = None
                        if cb:
                            cb(txt)
                    elif self.overlay == "tasklist":
                        self.overlay = None
                    else:
                        self.open_tasklist()
                elif btn == BTN_SELECT:
                    self.toggle_inline_osk()
            elif etype == 0x604:  # SDL_JOYBUTTONUP
                btn = int(ev.raw[12])
                self.btn_held[btn] = False
                if btn == BTN_B:
                    was_mod = self.b_used_as_mod
                    self.b_used_as_mod = False
                    self.mouse_slow = False
                    if not was_mod:
                        if self.osk_open:
                            self.osk_open = False
                            self.osk_cb = None
                            sdl.SDL_StopTextInput()
                        elif self.overlay:
                            self.overlay = None
                        elif self.kernel.active_hwnd in self.kernel.windows:
                            act = self.kernel.windows[self.kernel.active_hwnd]
                            if act.active_menu != -1:
                                act.active_menu = -1
                elif btn in (BTN_A, BTN_L3):
                    self._on_mouse_up(1, int(self.mx), int(self.my))

        # ---- D-Pad & Left/Right Analog Sticks ----
        dx, dy = 0, 0
        b_held = bool(self.btn_held.get(BTN_B))
        if self.joy:
            hat = sdl.SDL_JoystickGetHat(self.joy, 0)
            if hat & 1:
                dy = -1
            elif hat & 4:
                dy = 1
            elif hat & 8:
                dx = -1
            elif hat & 2:
                dx = 1

            # Left Stick -> Windows 3.1 Mouse Pointer (Hold B + Stick = Slow Precision!)
            if self.joy_axes >= 2:
                ax0 = sdl.SDL_JoystickGetAxis(self.joy, 0)
                ax1 = sdl.SDL_JoystickGetAxis(self.joy, 1)
                dz = 4500.0
                mag = (ax0 * ax0 + ax1 * ax1) ** 0.5
                if mag > dz:
                    norm = min(1.0, (mag - dz) / (32767.0 - dz))
                    ux, uy = ax0 / mag, ax1 / mag
                    spd_mult = float(self.kernel.profile.get("mouse_speed", 1.0))
                    if b_held:
                        self.b_used_as_mod = True
                        self.mouse_slow = True
                        spd = 80.0 * (norm ** 1.15)
                    else:
                        self.mouse_slow = False
                        spd = 360.0 * spd_mult * (norm ** 1.4)
                    self._on_mouse_move(self.mx + ux * spd * dt, self.my + uy * spd * dt)
                else:
                    self.mouse_slow = bool(b_held and self.b_used_as_mod)

            # Right Stick -> Scroll Wheel
            if self.joy_axes >= 4:
                ry_ax = sdl.SDL_JoystickGetAxis(self.joy, 3)
                if abs(ry_ax) > 13000 and now >= self.rstick_next_scroll:
                    step = 1 if ry_ax < 0 else -1
                    if self.kernel.active_hwnd in self.kernel.windows:
                        self.kernel.send_message(self.kernel.active_hwnd, WM_MOUSEWHEEL, step, None)
                    self.rstick_next_scroll = now + 0.09

        cur = (dx, dy)
        if cur != (0, 0):
            if cur != self.dpad_dir:
                self.dpad_dir = cur
                self.dpad_next_rep = now + 0.24
                self._dispatch_dpad(dx, dy)
            elif now >= self.dpad_next_rep:
                self.dpad_next_rep = now + 0.085
                self._dispatch_dpad(dx, dy)
        else:
            self.dpad_dir = (0, 0)

        return dt

    def _dispatch_dpad(self, dx: int, dy: int):
        if self.osk_open:
            rows = OSK_SYM if self.osk_sym else OSK_ABC
            if dy:
                self.osk_row = (self.osk_row + dy) % len(rows)
                self.osk_col = min(self.osk_col, len(rows[self.osk_row]) - 1)
            elif dx:
                self.osk_col = (self.osk_col + dx) % len(rows[self.osk_row])
            return
        if self.overlay == "tasklist":
            n = len(self.kernel.tasks)
            if n > 0 and dy:
                self.tl_sel = (self.tl_sel + dy) % n
            return
        if self.overlay is not None:
            return
        if self.kernel.active_hwnd in self.kernel.windows:
            key = "UP" if dy < 0 else ("DOWN" if dy > 0 else ("LEFT" if dx < 0 else "RIGHT"))
            self.kernel.send_message(self.kernel.active_hwnd, WM_KEYDOWN, key, None)

    # -----------------------------------------------------------------------
    # Compositor & Rendering (Splash, Desktop, Windows, Overlays, OSK, Cursor)
    # -----------------------------------------------------------------------
    def draw_boot_splash(self):
        g = self.gdi
        g.fill_rect(0, 0, SCREEN_W, SCREEN_H, WIN_NAVY)
        g.fill_rect(12, 12, SCREEN_W - 24, SCREEN_H - 24, WIN_TEAL)
        g.draw_rect(12, 12, SCREEN_W - 24, SCREEN_H - 24, WIN_WHITE)

        # Iconic 4-pane Windows 3.1 Waving Flag
        fx, fy = 266, 118
        for i, col in enumerate((WIN_RED, WIN_GREEN, WIN_BLUE, WIN_YELLOW)):
            px = fx + (i % 2) * 56 + (4 if i >= 2 else 0)
            py = fy + (i // 2) * 44
            g.fill_rect(px, py, 48, 38, col)
            g.draw_rect(px, py, 48, 38, WIN_BLACK)
            # Trailing iconic flying pixels on left
            g.fill_rect(px - 14, py + 6, 8, 8, col)
            g.fill_rect(px - 24, py + 14, 6, 6, col)

        g.draw_text("Retro Desktop", SCREEN_W // 2, 236, g.font_h1, WIN_WHITE, align="center")
        g.draw_text("Win3.1.Clone", SCREEN_W // 2, 260, g.font_big, WIN_WHITE, align="center")
        g.draw_text("386 Enhanced Mode  •  KRNL386 Cooperative Kernel", SCREEN_W // 2, 304,
                    g.font_sys, WIN_YELLOW, align="center")
        g.draw_text("Anbernic RG35XX H Edition  (640x480 VGA)", SCREEN_W // 2, 330,
                    g.font_small, WIN_LTGRAY, align="center")

    def draw_desktop_bg(self):
        g = self.gdi
        col = tuple(self.kernel.profile.get("desktop_color", [0, 128, 128]))
        g.fill_rect(0, 0, SCREEN_W, SCREEN_H, col)
        if self.kernel.profile.get("wallpaper") == "Win31 Pattern":
            # Subtle retro Win 3.1 diagonal hatch pattern
            pcol = (max(0, col[0] - 14), max(0, col[1] - 14), max(0, col[2] - 14))
            for y in range(0, SCREEN_H, 16):
                for x in range(0, SCREEN_W, 16):
                    g.fill_rect(x, y, 2, 2, pcol)
                    g.fill_rect(x + 8, y + 8, 2, 2, pcol)

    def draw_minimized_icons(self):
        g = self.gdi
        for h in self.kernel.z_order:
            w = self.kernel.windows.get(h)
            if not w or not w.minimized:
                continue
            ix, iy = w.min_pos
            g.draw_icon(w.icon, ix + 16, iy, 32)
            lbl = g.truncate_text(w.title, g.font_small, 68)
            tw, _ = g.measure_text(lbl, g.font_small)
            g.fill_rect(ix + 32 - tw // 2 - 2, iy + 34, tw + 4, 13, WIN_NAVY)
            g.draw_text(lbl, ix + 32, iy + 40, g.font_small, WIN_WHITE, align="center_both")

    def draw_overlays(self):
        g = self.gdi
        self.overlay_hits = []
        if self.overlay == "tasklist":
            mw, mh = 340, 268
            mx, my = (SCREEN_W - mw) // 2, (SCREEN_H - mh) // 2
            g.fill_rect(mx + 4, my + 4, mw, mh, WIN_BLACK, 120)
            g.fill_rect(mx, my, mw, mh, WIN_GRAY)
            g.draw_rect(mx, my, mw, mh, WIN_BLACK)
            g.fill_rect(mx + 2, my + 2, mw - 4, 20, WIN_NAVY)
            g.draw_text("Task List — KRNL386", mx + mw // 2, my + 12, g.font_sys, WIN_WHITE, align="center_both")

            # Active tasks list
            lx, ly, lw, lh = mx + 10, my + 30, mw - 20, 140
            g.fill_rect(lx, ly, lw, lh, WIN_WHITE)
            g.draw_rect(lx, ly, lw, lh, WIN_BLACK)
            tasks = list(self.kernel.tasks.values())
            for i, t in enumerate(tasks[:8]):
                ry = ly + 2 + i * 17
                sel = (i == self.tl_sel)
                if sel:
                    g.fill_rect(lx + 1, ry, lw - 2, 16, WIN_NAVY)
                title = self.kernel.windows[t.hwnds[0]].title if t.hwnds and t.hwnds[0] in self.kernel.windows else t.name
                g.draw_text(f"[{t.pid}] {title}", lx + 6, ry + 2, g.font_body, WIN_WHITE if sel else WIN_BLACK, max_w=lw - 12)
                self.overlay_hits.append((lx + 1, ry, lx + lw - 1, ry + 17, "tl_row", i))

            # Classic Win 3.1 Task List action buttons (2 rows of 4)
            btn_rows = [
                [("switch", "Switch To"), ("end", "End Task"), ("cascade", "Cascade"), ("tile", "Tile")],
                [("arrange", "Arrange"), ("kernel", "KRNL386"), ("exit", "Exit Win"), ("cancel", "Cancel")],
            ]
            for r_i, row in enumerate(btn_rows):
                by = my + 180 + r_i * 34
                for c_i, (act, lbl) in enumerate(row):
                    bx = mx + 10 + c_i * 82
                    g.draw_button_3d(bx, by, 76, 26, lbl, default=(act == "switch"),
                                     font=gdi_font(g, act), text_col=WIN_MAROON if act in ("end", "exit") else WIN_BLACK)
                    self.overlay_hits.append((bx, by, bx + 76, by + 26, "tl_btn", act))

        elif self.overlay == "exit":
            mw, mh = 290, 126
            mx, my = (SCREEN_W - mw) // 2, (SCREEN_H - mh) // 2
            g.fill_rect(mx + 4, my + 4, mw, mh, WIN_BLACK, 120)
            g.fill_rect(mx, my, mw, mh, WIN_GRAY)
            g.draw_rect(mx, my, mw, mh, WIN_BLACK)
            g.fill_rect(mx + 2, my + 2, mw - 4, 20, WIN_NAVY)
            g.draw_text("Exit Win3.1.Clone", mx + mw // 2, my + 12, g.font_sys, WIN_WHITE, align="center_both")
            g.draw_text("This will end your Win3.1.Clone session.", mx + mw // 2, my + 52,
                        g.font_body, WIN_BLACK, align="center_both")
            g.draw_button_3d(mx + 48, my + 82, 86, 26, "OK", default=True)
            self.overlay_hits.append((mx + 48, my + 82, mx + 134, my + 108, "exit_ok", None))
            g.draw_button_3d(mx + 156, my + 82, 86, 26, "Cancel")
            self.overlay_hits.append((mx + 156, my + 82, mx + 242, my + 108, "exit_cancel", None))

        elif self.overlay == "about":
            mw, mh = 340, 184
            mx, my = (SCREEN_W - mw) // 2, (SCREEN_H - mh) // 2
            g.fill_rect(mx + 4, my + 4, mw, mh, WIN_BLACK, 120)
            g.fill_rect(mx, my, mw, mh, WIN_GRAY)
            g.draw_rect(mx, my, mw, mh, WIN_BLACK)
            g.fill_rect(mx + 2, my + 2, mw - 4, 20, WIN_NAVY)
            g.draw_text("About Win3.1.Clone", mx + mw // 2, my + 12, g.font_sys, WIN_WHITE, align="center_both")
            mem = sum(t.mem_kb for t in self.kernel.tasks.values())
            lines = [
                "Win3.1.Clone (1992 VGA Desktop Clone)",
                "386 Enhanced Mode — KRNL386 Cooperative Kernel",
                f"Active Tasks: {len(self.kernel.tasks)}   Open Windows: {len(self.kernel.windows)}",
                f"Memory Used: {mem} KB   Messages: {self.kernel.total_msgs_dispatched}",
                "Includes SkiFree (SKI.EXE) & Classic Desktop Suite",
            ]
            for i, ln in enumerate(lines):
                g.draw_text(ln, mx + 16, my + 34 + i * 20, g.font_sys if i == 0 else g.font_small, WIN_BLACK)
            g.draw_button_3d(mx + mw // 2 - 44, my + mh - 36, 88, 24, "OK", default=True)
            self.overlay_hits.append((mx + mw // 2 - 44, my + mh - 36, mx + mw // 2 + 44, my + mh - 12, "ov_close", None))

        elif self.overlay == "help":
            mw, mh = 430, 274
            mx, my = (SCREEN_W - mw) // 2, (SCREEN_H - mh) // 2
            g.fill_rect(mx + 4, my + 4, mw, mh, WIN_BLACK, 120)
            g.fill_rect(mx, my, mw, mh, WIN_GRAY)
            g.draw_rect(mx, my, mw, mh, WIN_BLACK)
            g.fill_rect(mx + 2, my + 2, mw - 4, 20, WIN_NAVY)
            g.draw_text("Win3.1.Clone — Controls Guide", mx + mw // 2, my + 12, g.font_sys, WIN_WHITE, align="center_both")
            help_lines = [
                ("Left Stick / Mouse", "Move pointer; drag Title Bars & Window Borders"),
                ("B + Left Stick", "Slow Precision Mouse Mode (~4.5x slower)"),
                ("A / L3 / Left Click", "Click, Double-Click icons, Jump in SkiFree"),
                ("X / Right Click", "Right-Click (Flag in Minesweeper, Task List)"),
                ("D-Pad", "Steer SkiFree, move Minesweeper / Notepad cursor"),
                ("R2 / F Key", "SkiFree Fast Mode (Outrun the 2000m Yeti!)"),
                ("L1 / R1", "Alt+Tab cycle between all running Windows apps"),
                ("START", "Open Win 3.1 Task List (Switch/Cascade/Tile/Exit)"),
                ("SELECT", "Toggle bottom resizable On-Screen Keyboard"),
                ("F + START", "Instant Quit back to muOS"),
            ]
            for i, (k, d) in enumerate(help_lines):
                ry = my + 30 + i * 20
                g.draw_text(k, mx + 12, ry, g.font_sbold, WIN_NAVY)
                g.draw_text(d, mx + 144, ry, g.font_small, WIN_BLACK, max_w=mw - 154)
            g.draw_button_3d(mx + mw // 2 - 44, my + mh - 34, 88, 24, "OK", default=True)
            self.overlay_hits.append((mx + mw // 2 - 44, my + mh - 34, mx + mw // 2 + 44, my + mh - 10, "ov_close", None))

    def draw_osk(self):
        if not self.osk_open:
            return
        g = self.gdi
        self.osk_hits = []
        mh = max(144, min(340, self.osk_h))
        my = SCREEN_H - mh
        g.fill_rect(0, my, SCREEN_W, mh, WIN_GRAY)
        g.draw_rect(0, my, SCREEN_W, mh, WIN_BLACK)

        # Top resizable splitter gripper bar
        grip_h = 18
        g.fill_rect(1, my + 1, SCREEN_W - 2, grip_h, WIN_NAVY)
        g.fill_rect((SCREEN_W - 50) // 2, my + 7, 50, 4, WIN_WHITE)
        mode_s = "SYM" if self.osk_sym else ("CAPS" if self.osk_caps else "abc")
        g.draw_text(f"{self.osk_title} [{mode_s}]", 8, my + 3, g.font_sbold, WIN_WHITE)
        g.draw_button_3d(SCREEN_W - 22, my + 2, 18, 14, "x", font=g.font_sbold)
        self.osk_hits.append((0, my - 4, SCREEN_W - 24, my + grip_h + 2, "osk_grip", None))
        self.osk_hits.append((SCREEN_W - 24, my, SCREEN_W, my + grip_h, "osk_close", None))

        ky = my + grip_h + 4
        if not self.osk_inline:
            g.fill_rect(8, ky, SCREEN_W - 16, 22, WIN_WHITE)
            g.draw_rect(8, ky, SCREEN_W - 16, 22, WIN_BLACK)
            cur = "_" if int(time.time() * 2) % 2 == 0 else ""
            g.draw_text(self.osk_text + cur, 14, ky + 4, g.font_mono, WIN_BLACK, max_w=SCREEN_W - 28)
            ky += 26

        rows = OSK_SYM if self.osk_sym else OSK_ABC
        avail_h = max(80, SCREEN_H - ky - 4)
        kh = max(16, (avail_h - 12) // len(rows))
        for r_i, row in enumerate(rows):
            cols = len(row)
            kw = (SCREEN_W - 16 - (cols - 1) * 3) // cols
            ry = ky + r_i * (kh + 3)
            for c_i, ch in enumerate(row):
                kx = 8 + c_i * (kw + 3)
                sel = (r_i == self.osk_row and c_i == self.osk_col)
                disp = ch.upper() if (self.osk_caps and not self.osk_sym and len(ch) == 1) else ch
                g.draw_button_3d(kx, ry, kw, kh, disp, pressed=sel,
                                 font=g.font_sys if kh >= 22 else g.font_sbold,
                                 text_col=WIN_NAVY if sel else (WIN_GREEN if ch == "ENTER" else WIN_BLACK))
                self.osk_hits.append((kx, ry, kx + kw, ry + kh, "osk_key", (r_i, c_i)))

    def render(self):
        g = self.gdi
        if time.time() < self.splash_until:
            self.draw_boot_splash()
            g.present()
            return

        self.draw_desktop_bg()
        self.draw_minimized_icons()

        # Paint every open window in strict Z-order (bottom -> top)!
        for h in list(self.kernel.z_order):
            win = self.kernel.windows.get(h)
            if not win or not win.visible or win.minimized:
                continue
            active = (h == self.kernel.active_hwnd)
            g.draw_window_frame(win, active)
            cr = win.client_rect()
            win.task.app.on_paint(g, cr)

        # Draw active window's open dropdown menu on top of all windows
        self.dropdown_hits = []
        act = self.kernel.windows.get(self.kernel.active_hwnd)
        if act and not act.minimized and act.active_menu != -1:
            self.dropdown_hits = g.draw_window_dropdown(act)

        if self.overlay is not None:
            self.draw_overlays()

        if self.osk_open:
            self.draw_osk()

        if time.time() < self.toast_until and self.toast_msg:
            tw, _ = g.measure_text(self.toast_msg, g.font_sys)
            pw = min(SCREEN_W - 24, tw + 20)
            px = (SCREEN_W - pw) // 2
            py = SCREEN_H - 34
            g.fill_rect(px, py, pw, 22, WIN_YELLOW)
            g.draw_rect(px, py, pw, 22, WIN_BLACK)
            g.draw_text(self.toast_msg, SCREEN_W // 2, py + 11, g.font_sys, WIN_BLACK, align="center_both")

        g.draw_cursor(int(self.mx), int(self.my), shape=self._cursor_shape(), slow=self.mouse_slow)
        g.present()

    def run(self):
        def _sig(_s, _f):
            self.kernel.running = False
        signal.signal(signal.SIGTERM, _sig)
        signal.signal(signal.SIGINT, _sig)
        try:
            while self.kernel.running:
                t0 = time.time()
                dt = self.poll_inputs()
                self.kernel.tick(dt)
                self.render()
                el = time.time() - t0
                if el < 0.020:
                    time.sleep(0.020 - el)
        finally:
            self.cleanup()

    def cleanup(self):
        self.kernel.save_profile()
        if self.joy:
            sdl.SDL_JoystickClose(self.joy)
            self.joy = None
        self.gdi.cleanup()


def gdi_font(g, act):
    return g.font_sbold


def main():
    desktop = Win31Desktop()
    desktop.run()


if __name__ == "__main__":
    main()
