#!/usr/bin/env python3
"""
Windows 3.1 Cooperative Multitasking Kernel (KRNL386) & USER Window Manager.
Supports spawning multiple concurrent app processes, per-task message queues,
timers, Z-order window stacking, minimize/maximize/restore, move/resize,
shared clipboard, and INI profile persistence.
"""

import collections
import json
import os
import time

SCREEN_W = 640
SCREEN_H = 480

# Classic Win16 Window Message Constants
WM_CREATE       = 0x0001
WM_DESTROY      = 0x0002
WM_SIZE         = 0x0005
WM_ACTIVATE     = 0x0006
WM_PAINT        = 0x000F
WM_CLOSE        = 0x0010
WM_QUIT         = 0x0012
WM_KEYDOWN      = 0x0100
WM_CHAR         = 0x0102
WM_COMMAND      = 0x0111
WM_TIMER        = 0x0113
WM_MOUSEMOVE    = 0x0200
WM_LBUTTONDOWN  = 0x0201
WM_LBUTTONUP    = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONDOWN  = 0x0204
WM_RBUTTONUP    = 0x0205
WM_MOUSEWHEEL   = 0x020A

# Window Style Flags
WS_OVERLAPPED   = 0x0001
WS_CAPTION      = 0x0002
WS_SYSMENU      = 0x0004
WS_THICKFRAME   = 0x0008  # Resizable border
WS_MINIMIZEBOX  = 0x0010
WS_MAXIMIZEBOX  = 0x0020
WS_MENUBAR      = 0x0040
WS_DEFAULT      = WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_THICKFRAME | WS_MINIMIZEBOX | WS_MAXIMIZEBOX
WS_FIXED        = WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX

TITLE_H = 20
MENU_H  = 18
BORDER_W = 3


class Window:
    """Win16 HWND object managed by the USER window manager."""

    def __init__(self, hwnd: int, task, title: str, x: int, y: int, w: int, h: int,
                 style: int = WS_DEFAULT, icon: str = "app", min_w: int = 160, min_h: int = 100):
        self.hwnd = hwnd
        self.task = task
        self.title = title
        self.x = int(x)
        self.y = int(y)
        self.w = int(w)
        self.h = int(h)
        self.style = style
        self.icon = icon
        self.min_w = min_w
        self.min_h = min_h

        self.visible = True
        self.minimized = False
        self.maximized = False
        self.restore_rect = (self.x, self.y, self.w, self.h)
        self.min_pos = (0, 0)  # Assigned by desktop icon arranger when minimized
        self.menus = []        # list of (label, [(cmd_id, item_label), ...])
        self.active_menu = -1  # open menu bar dropdown index, or -2 for System Menu
        self.dirty = True

    def has_menubar(self) -> bool:
        return bool(self.menus)

    def frame_rect(self) -> tuple[int, int, int, int]:
        if self.maximized:
            return (0, 0, SCREEN_W, SCREEN_H)
        return (self.x, self.y, self.w, self.h)

    def client_rect(self) -> tuple[int, int, int, int]:
        fx, fy, fw, fh = self.frame_rect()
        bw = 1 if self.maximized else BORDER_W
        top = bw + TITLE_H + (MENU_H if self.has_menubar() else 0)
        return (fx + bw, fy + top, max(16, fw - bw * 2), max(16, fh - top - bw))

    def title_rect(self) -> tuple[int, int, int, int]:
        fx, fy, fw, _ = self.frame_rect()
        bw = 1 if self.maximized else BORDER_W
        return (fx + bw, fy + bw, fw - bw * 2, TITLE_H)

    def menubar_rect(self) -> tuple[int, int, int, int]:
        fx, fy, fw, _ = self.frame_rect()
        bw = 1 if self.maximized else BORDER_W
        return (fx + bw, fy + bw + TITLE_H, fw - bw * 2, MENU_H)

    def hit_test_frame(self, mx: int, my: int) -> str:
        """Classic Win16 WM_NCHITTEST returning area string."""
        if self.minimized:
            ix, iy = self.min_pos
            if ix <= mx < ix + 64 and iy <= my < iy + 48:
                return "MINICON"
            return "NONE"

        fx, fy, fw, fh = self.frame_rect()
        if not (fx <= mx < fx + fw and fy <= my < fy + fh):
            return "NONE"

        bw = 1 if self.maximized else BORDER_W
        # Resize borders when not maximized and WS_THICKFRAME
        if not self.maximized and (self.style & WS_THICKFRAME):
            edge = 5
            on_l = (mx - fx) < edge
            on_r = (fx + fw - 1 - mx) < edge
            on_t = (my - fy) < edge
            on_b = (fy + fh - 1 - my) < edge
            if on_b and on_r:
                return "BOTTOMRIGHT"
            if on_b and on_l:
                return "BOTTOMLEFT"
            if on_t and on_r:
                return "TOPRIGHT"
            if on_t and on_l:
                return "TOPLEFT"
            if on_r:
                return "RIGHT"
            if on_l:
                return "LEFT"
            if on_b:
                return "BOTTOM"
            if on_t:
                return "TOP"

        # Title bar buttons & caption
        tx, ty, tw, th = self.title_rect()
        if tx <= mx < tx + tw and ty <= my < ty + th:
            if (self.style & WS_SYSMENU) and mx < tx + TITLE_H:
                return "SYSMENU"
            rx = tx + tw
            if self.style & WS_MAXIMIZEBOX:
                rx -= TITLE_H
                if mx >= rx:
                    return "MAXBUTTON"
            if self.style & WS_MINIMIZEBOX:
                rx -= TITLE_H
                if mx >= rx:
                    return "MINBUTTON"
            return "CAPTION"

        if self.has_menubar():
            mbx, mby, mbw, mbh = self.menubar_rect()
            if mbx <= mx < mbx + mbw and mby <= my < mby + mbh:
                return "MENUBAR"

        return "CLIENT"


class Win31App:
    """Base class for all Windows 3.1 applications running inside Win31Kernel."""

    APP_NAME = "WinApp"
    EXE_NAME = "APP.EXE"
    ICON = "app"

    def __init__(self, kernel, task):
        self.kernel = kernel
        self.task = task
        self.hwnd = None

    def on_create(self, args=None):
        """Called once when the kernel spawns the task."""
        pass

    def on_message(self, hwnd: int, msg: int, wparam=0, lparam=None):
        """Win16 WndProc message handler."""
        if msg == WM_CLOSE:
            self.kernel.destroy_window(hwnd)

    def on_tick(self, dt: float):
        """Cooperative scheduler time slice (called every frame while task is alive)."""
        pass

    def on_paint(self, gdi, rect: tuple[int, int, int, int]):
        """Paint the client area inside rect=(x, y, w, h)."""
        pass


class Task:
    """KRNL386 Process / Task Control Block (TCB)."""

    def __init__(self, pid: int, app_cls, exe_name: str, name: str, kernel):
        self.pid = pid
        self.exe_name = exe_name
        self.name = name
        self.state = "READY"  # READY | RUNNING | SLEEPING | TERMINATED
        self.created_at = time.time()
        self.cpu_ms = 0.0
        self.msg_count = 0
        self.mem_kb = 64
        self.msg_queue = collections.deque(maxlen=256)
        self.hwnds = []
        self.app = app_cls(kernel, self)


class Win31Kernel:
    """
    Windows 3.1 386 Enhanced Mode Kernel + USER Window Manager.
    Handles process lifecycle, cooperative scheduling, message dispatch,
    timers, window Z-order, minimized desktop icons, clipboard, and WIN.INI.
    """

    def __init__(self, ini_path: str):
        self.ini_path = ini_path
        self.boot_time = time.time()
        self.next_pid = 100
        self.next_hwnd = 1000
        self.tasks = {}          # pid -> Task
        self.windows = {}        # hwnd -> Window
        self.z_order = []        # bottom -> top list of hwnds
        self.active_hwnd = None
        self.timers = {}         # (hwnd, tid) -> {"interval": sec, "next": ts}
        self.clipboard_text = ""
        self.total_msgs_dispatched = 0
        self.app_registry = {}   # key -> app_cls
        self.running = True
        self.cascade_step = 0

        # Shell callbacks wired by win31.py (OSK, confirmation, toast, etc.)
        self.shell_hooks = {}

        # WIN.INI profile settings
        self.profile = {
            "desktop_color": [0, 128, 128],
            "wallpaper": "Teal Classic",
            "mouse_speed": 1.0,
            "slow_factor": 0.22,
            "sound": True,
        }
        self.load_profile()

    def load_profile(self):
        if not os.path.exists(self.ini_path):
            return
        try:
            with open(self.ini_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                self.profile.update(data)
        except Exception:
            pass

    def save_profile(self):
        try:
            tmp = self.ini_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.profile, f, indent=2)
            os.replace(tmp, self.ini_path)
        except Exception:
            pass

    def register_app(self, key: str, app_cls):
        self.app_registry[key.lower()] = app_cls

    # ---- Process & Window Lifecycle ----
    def spawn(self, app_key_or_cls, args=None) -> Task | None:
        if isinstance(app_key_or_cls, str):
            cls = self.app_registry.get(app_key_or_cls.lower())
            if cls is None:
                return None
        else:
            cls = app_key_or_cls

        pid = self.next_pid
        self.next_pid += 1
        task = Task(pid, cls, getattr(cls, "EXE_NAME", "APP.EXE"), getattr(cls, "APP_NAME", "App"), self)
        self.tasks[pid] = task
        task.state = "RUNNING"
        t0 = time.perf_counter()
        try:
            task.app.on_create(args)
        except Exception as exc:
            print(f"[KRNL386] Exception in {task.exe_name}.on_create: {exc}")
            self.kill_task(pid)
            return None
        task.cpu_ms += (time.perf_counter() - t0) * 1000.0
        task.state = "READY"
        return task

    def create_window(self, task: Task, title: str, x: int = None, y: int = None,
                      w: int = 360, h: int = 240, style: int = WS_DEFAULT,
                      icon: str = "app", min_w: int = 160, min_h: int = 100) -> Window:
        if x is None or y is None:
            off = (self.cascade_step % 7) * 22
            self.cascade_step += 1
            x = 24 + off if x is None else x
            y = 18 + off if y is None else y
        x = max(0, min(SCREEN_W - 80, int(x)))
        y = max(0, min(SCREEN_H - 60, int(y)))
        hwnd = self.next_hwnd
        self.next_hwnd += 1
        win = Window(hwnd, task, title, x, y, w, h, style=style, icon=icon, min_w=min_w, min_h=min_h)
        self.windows[hwnd] = win
        self.z_order.append(hwnd)
        task.hwnds.append(hwnd)
        task.mem_kb += 48 + (w * h) // 4096
        self.focus_window(hwnd)
        self.post_message(hwnd, WM_CREATE, 0, None)
        return win

    def focus_window(self, hwnd: int):
        if hwnd not in self.windows:
            return
        win = self.windows[hwnd]
        if win.minimized:
            self.restore_window(hwnd)
        if hwnd in self.z_order:
            self.z_order.remove(hwnd)
        self.z_order.append(hwnd)
        prev = self.active_hwnd
        if prev != hwnd:
            if prev in self.windows:
                self.windows[prev].active_menu = -1
                self.send_message(prev, WM_ACTIVATE, 0, hwnd)
            self.active_hwnd = hwnd
            self.send_message(hwnd, WM_ACTIVATE, 1, prev)

    def minimize_window(self, hwnd: int):
        win = self.windows.get(hwnd)
        if not win or win.minimized:
            return
        win.active_menu = -1
        win.minimized = True
        self.arrange_minimized_icons()
        if self.active_hwnd == hwnd:
            self._focus_next_visible()

    def maximize_window(self, hwnd: int):
        win = self.windows.get(hwnd)
        if not win or not (win.style & WS_MAXIMIZEBOX):
            return
        win.active_menu = -1
        if win.minimized:
            win.minimized = False
        if win.maximized:
            win.maximized = False
            win.x, win.y, win.w, win.h = win.restore_rect
        else:
            win.restore_rect = (win.x, win.y, win.w, win.h)
            win.maximized = True
        self.focus_window(hwnd)
        cr = win.client_rect()
        self.send_message(hwnd, WM_SIZE, cr[2], cr[3])

    def restore_window(self, hwnd: int):
        win = self.windows.get(hwnd)
        if not win:
            return
        win.active_menu = -1
        was_min = win.minimized
        win.minimized = False
        if not was_min and win.maximized:
            win.maximized = False
            win.x, win.y, win.w, win.h = win.restore_rect
        self.arrange_minimized_icons()
        self.focus_window(hwnd)
        cr = win.client_rect()
        self.send_message(hwnd, WM_SIZE, cr[2], cr[3])

    def arrange_minimized_icons(self):
        mins = [self.windows[h] for h in self.z_order if h in self.windows and self.windows[h].minimized]
        col_w = 72
        for i, w in enumerate(mins):
            row = i // 8
            col = i % 8
            w.min_pos = (12 + col * col_w, SCREEN_H - 54 - row * 54)

    def cascade_windows(self):
        vis = [self.windows[h] for h in self.z_order if h in self.windows and not self.windows[h].minimized]
        for i, w in enumerate(vis):
            w.maximized = False
            w.x = 16 + (i % 7) * 24
            w.y = 14 + (i % 7) * 22
            if w.style & WS_THICKFRAME:
                w.w = min(460, SCREEN_W - w.x - 16)
                w.h = min(310, SCREEN_H - w.y - 48)
            cr = w.client_rect()
            self.send_message(w.hwnd, WM_SIZE, cr[2], cr[3])

    def tile_windows(self):
        vis = [self.windows[h] for h in self.z_order if h in self.windows and not self.windows[h].minimized]
        n = len(vis)
        if n == 0:
            return
        cols = 1 if n == 1 else (2 if n <= 4 else 3)
        rows = (n + cols - 1) // cols
        usable_h = SCREEN_H - (56 if any(w.minimized for w in self.windows.values()) else 0)
        cw = SCREEN_W // cols
        ch = usable_h // rows
        for i, w in enumerate(vis):
            r, c = i // cols, i % cols
            w.maximized = False
            w.x = c * cw
            w.y = r * ch
            if w.style & WS_THICKFRAME:
                w.w = cw
                w.h = ch
            cr = w.client_rect()
            self.send_message(w.hwnd, WM_SIZE, cr[2], cr[3])

    def cycle_focus(self, delta: int = 1):
        if len(self.z_order) < 2:
            if self.z_order:
                self.focus_window(self.z_order[-1])
            return
        # Cycle through all windows in PID order so Alt+Tab is deterministic
        ordered = sorted(self.windows.keys())
        if self.active_hwnd in ordered:
            idx = (ordered.index(self.active_hwnd) + delta) % len(ordered)
        else:
            idx = 0
        self.focus_window(ordered[idx])

    def _focus_next_visible(self):
        for h in reversed(self.z_order):
            if h in self.windows and not self.windows[h].minimized:
                self.focus_window(h)
                return
        self.active_hwnd = None

    def destroy_window(self, hwnd: int):
        win = self.windows.get(hwnd)
        if not win:
            return
        self.send_message(hwnd, WM_DESTROY, 0, None)
        # Clear timers owned by hwnd
        for k in [k for k in self.timers if k[0] == hwnd]:
            del self.timers[k]
        if hwnd in self.z_order:
            self.z_order.remove(hwnd)
        if hwnd in self.windows:
            del self.windows[hwnd]
        task = win.task
        if hwnd in task.hwnds:
            task.hwnds.remove(hwnd)
        if not task.hwnds:
            task.state = "TERMINATED"
            self.tasks.pop(task.pid, None)
        self.arrange_minimized_icons()
        if self.active_hwnd == hwnd:
            self._focus_next_visible()

    def kill_task(self, pid: int):
        task = self.tasks.get(pid)
        if not task:
            return
        for h in list(task.hwnds):
            self.destroy_window(h)
        task.state = "TERMINATED"
        self.tasks.pop(pid, None)

    # ---- Messaging & Timers ----
    def post_message(self, hwnd: int, msg: int, wparam=0, lparam=None):
        win = self.windows.get(hwnd)
        if win and win.task.state != "TERMINATED":
            win.task.msg_queue.append((hwnd, msg, wparam, lparam))

    def send_message(self, hwnd: int, msg: int, wparam=0, lparam=None):
        win = self.windows.get(hwnd)
        if not win or win.task.state == "TERMINATED":
            return None
        t0 = time.perf_counter()
        win.task.state = "RUNNING"
        win.task.msg_count += 1
        self.total_msgs_dispatched += 1
        try:
            return win.task.app.on_message(hwnd, msg, wparam, lparam)
        except Exception as exc:
            print(f"[KRNL386] Msg {hex(msg)} err in {win.task.exe_name}: {exc}")
            return None
        finally:
            win.task.cpu_ms += (time.perf_counter() - t0) * 1000.0
            if win.task.state != "TERMINATED":
                win.task.state = "READY"

    def set_timer(self, hwnd: int, timer_id: int, interval_ms: int):
        sec = max(0.015, interval_ms / 1000.0)
        self.timers[(hwnd, timer_id)] = {"interval": sec, "next": time.time() + sec}

    def kill_timer(self, hwnd: int, timer_id: int):
        self.timers.pop((hwnd, timer_id), None)

    def window_at(self, mx: int, my: int) -> tuple[Window | None, str]:
        """Hit-test top-down through Z-order (open windows first, then minimized icons)."""
        for h in reversed(self.z_order):
            w = self.windows.get(h)
            if not w or not w.visible or w.minimized:
                continue
            ht = w.hit_test_frame(mx, my)
            if ht != "NONE":
                return w, ht
        for h in reversed(self.z_order):
            w = self.windows.get(h)
            if not w or not w.visible or not w.minimized:
                continue
            ht = w.hit_test_frame(mx, my)
            if ht != "NONE":
                return w, ht
        return None, "DESKTOP"

    # ---- Cooperative Multitasking Scheduler Tick ----
    def tick(self, dt: float):
        now = time.time()
        # 1. Fire expired timers
        for (hwnd, tid), td in list(self.timers.items()):
            if hwnd not in self.windows:
                self.timers.pop((hwnd, tid), None)
                continue
            if now >= td["next"]:
                td["next"] = now + td["interval"]
                self.post_message(hwnd, WM_TIMER, tid, None)

        # 2. Pump queued messages cooperatively (bounded slice per task)
        for pid in list(self.tasks.keys()):
            task = self.tasks.get(pid)
            if not task or task.state == "TERMINATED":
                continue
            slice_msgs = 0
            while task.msg_queue and slice_msgs < 16:
                hwnd, msg, wp, lp = task.msg_queue.popleft()
                if hwnd in self.windows:
                    self.send_message(hwnd, msg, wp, lp)
                slice_msgs += 1

        # 3. Run cooperative on_tick() slices for every live process
        for pid in list(self.tasks.keys()):
            task = self.tasks.get(pid)
            if not task or task.state == "TERMINATED":
                continue
            t0 = time.perf_counter()
            task.state = "RUNNING"
            try:
                task.app.on_tick(dt)
            except Exception as exc:
                print(f"[KRNL386] Tick err in {task.exe_name}: {exc}")
            task.cpu_ms += (time.perf_counter() - t0) * 1000.0
            if task.state != "TERMINATED":
                task.state = "READY"
