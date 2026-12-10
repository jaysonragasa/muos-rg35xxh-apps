#!/usr/bin/env python3
"""Windows 3.1 Main System Apps: File Manager, Control Panel, MS-DOS Prompt, Kernel Monitor."""

import os
import subprocess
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
# 7. FILE MANAGER (WINFILE.EXE) — Real /mnt/mmc split-pane Win 3.1 browser!
# ---------------------------------------------------------------------------
@Win31AppRegistry.register('fileman', 'winfile')
class FileManagerApp(Win31App):
    APP_NAME = "File Manager"
    EXE_NAME = "WINFILE.EXE"
    ICON = "fileman"

    def on_create(self, args=None):
        self.cur_dir = "/mnt/mmc" if os.path.isdir("/mnt/mmc") else "/"
        win = self.kernel.create_window(
            self.task, f"File Manager - [{self.cur_dir}]", w=420, h=268,
            style=WS_DEFAULT, icon="fileman", min_w=260, min_h=160,
        )
        self.hwnd = win.hwnd
        win.menus = [
            ("File", [("up", "Parent Directory"), ("open_np", "Open in Notepad"), ("exit", "Exit")]),
            ("Disk", [("mmc", "C: (/mnt/mmc)"), ("root", "R: (/)")]),
        ]
        self.subdirs = []
        self.files = []
        self.sel_file = 0
        self.scroll = 0
        self.dir_hits = []
        self.file_hits = []
        self._load(self.cur_dir)

    def _load(self, path):
        self.cur_dir = path
        self.subdirs = []
        self.files = []
        try:
            for e in sorted(os.scandir(path), key=lambda x: (not x.is_dir(), x.name.lower())):
                if e.name.startswith("."):
                    continue
                if e.is_dir():
                    self.subdirs.append(e.name)
                else:
                    try:
                        sz = e.stat().st_size
                    except OSError:
                        sz = 0
                    self.files.append((e.name, sz))
        except OSError:
            pass
        self.sel_file = 0
        self.scroll = 0
        win = self.kernel.windows.get(self.hwnd)
        if win:
            win.title = f"File Manager - [{self.cur_dir}]"

    def on_message(self, hwnd, msg, wparam=0, lparam=None):
        if msg == WM_CLOSE:
            self.kernel.destroy_window(hwnd)
        elif msg == WM_COMMAND:
            if wparam == "up":
                self._load(os.path.dirname(self.cur_dir.rstrip("/")) or "/")
            elif wparam == "mmc":
                self._load("/mnt/mmc" if os.path.isdir("/mnt/mmc") else "/")
            elif wparam == "root":
                self._load("/")
            elif wparam == "open_np" and 0 <= self.sel_file < len(self.files):
                self.kernel.spawn("notepad", os.path.join(self.cur_dir, self.files[self.sel_file][0]))
            elif wparam == "exit":
                self.kernel.destroy_window(hwnd)
        elif msg == WM_LBUTTONDOWN and lparam:
            mx, my = lparam
            for x1, y1, x2, y2, d in self.dir_hits:
                if x1 <= mx < x2 and y1 <= my < y2:
                    if d == "..":
                        self._load(os.path.dirname(self.cur_dir.rstrip("/")) or "/")
                    else:
                        self._load(os.path.join(self.cur_dir, d))
                    return
            for x1, y1, x2, y2, idx in self.file_hits:
                if x1 <= mx < x2 and y1 <= my < y2:
                    self.sel_file = idx
                    return
        elif msg == WM_LBUTTONDBLCLK and lparam:
            mx, my = lparam
            for x1, y1, x2, y2, idx in self.file_hits:
                if x1 <= mx < x2 and y1 <= my < y2:
                    self.kernel.spawn("notepad", os.path.join(self.cur_dir, self.files[idx][0]))
                    return
        elif msg == WM_MOUSEWHEEL:
            self.scroll = max(0, min(max(0, len(self.files) - 6), self.scroll - wparam * 2))

    def on_paint(self, gdi, rect):
        cx, cy, cw, ch = rect
        gdi.set_clip(rect)
        gdi.fill_rect(cx, cy, cw, ch, WIN_WHITE)
        split = min(155, cw // 3)
        gdi.draw_line(cx + split, cy, cx + split, cy + ch, WIN_BLACK)
        gdi.draw_line(cx + split + 1, cy, cx + split + 1, cy + ch, WIN_DKGRAY)

        # Left Directory Pane
        self.dir_hits = []
        vis = max(1, (ch - 8) // 17)
        dlist = [".."] + self.subdirs
        for i, d in enumerate(dlist[:vis]):
            ry = cy + 4 + i * 17
            gdi.fill_rect(cx + 6, ry + 3, 12, 9, WIN_YELLOW)
            gdi.draw_rect(cx + 6, ry + 3, 12, 9, WIN_BLACK)
            gdi.draw_text(d, cx + 22, ry + 1, gdi.font_small, WIN_BLACK, max_w=split - 26)
            self.dir_hits.append((cx + 2, ry, cx + split - 2, ry + 17, d))

        # Right File Pane
        self.file_hits = []
        rx = cx + split + 6
        rw = cw - split - 10
        for i in range(vis):
            idx = self.scroll + i
            if idx >= len(self.files):
                break
            fn, sz = self.files[idx]
            ry = cy + 4 + i * 17
            sel = (idx == self.sel_file)
            if sel:
                gdi.fill_rect(rx - 2, ry, rw, 16, WIN_NAVY)
            col = WIN_WHITE if sel else WIN_BLACK
            gdi.draw_text(fn, rx + 2, ry + 1, gdi.font_small, col, max_w=rw - 54)
            gdi.draw_text(f"{sz}B" if sz < 1024 else f"{sz // 1024}K", rx + rw - 4, ry + 1, gdi.font_small, col, align="right")
            self.file_hits.append((rx - 2, ry, rx + rw, ry + 17, idx))
        gdi.set_clip(None)


# ---------------------------------------------------------------------------
# 8. CONTROL PANEL (CONTROL.EXE) — Live Desktop Color/Wallpaper + Mouse Speed!
# ---------------------------------------------------------------------------
WIN31_THEMES = [
    ("Teal Classic",  [0, 128, 128]),
    ("Win31 Pattern", [0, 118, 132]),
    ("Navy Blue",     [0, 48, 112]),
    ("Forest Green",  [24, 96, 64]),
    ("Royal Plum",    [88, 36, 98]),
    ("Slate Gray",    [96, 108, 124]),
]


@Win31AppRegistry.register('control')
class ControlPanelApp(Win31App):
    APP_NAME = "Control Panel"
    EXE_NAME = "CONTROL.EXE"
    ICON = "control"

    def on_create(self, args=None):
        win = self.kernel.create_window(
            self.task, "Control Panel", w=310, h=208, style=WS_FIXED, icon="control", min_w=300, min_h=200,
        )
        self.hwnd = win.hwnd
        self.hits = []

    def on_message(self, hwnd, msg, wparam=0, lparam=None):
        if msg == WM_CLOSE:
            self.kernel.destroy_window(hwnd)
        elif msg == WM_LBUTTONDOWN and lparam:
            mx, my = lparam
            for x1, y1, x2, y2, kind, val in self.hits:
                if x1 <= mx < x2 and y1 <= my < y2:
                    if kind == "theme":
                        name, rgb = val
                        self.kernel.profile["wallpaper"] = name
                        self.kernel.profile["desktop_color"] = rgb
                        self.kernel.save_profile()
                    elif kind == "speed":
                        self.kernel.profile["mouse_speed"] = val
                        self.kernel.save_profile()
                    return

    def on_paint(self, gdi, rect):
        cx, cy, cw, ch = rect
        gdi.set_clip(rect)
        gdi.fill_rect(cx, cy, cw, ch, WIN_GRAY)
        self.hits = []

        gdi.draw_text("Desktop Wallpaper & Color:", cx + 10, cy + 8, gdi.font_sys, WIN_BLACK)
        cur_wp = self.kernel.profile.get("wallpaper", "Teal Classic")
        for i, (name, rgb) in enumerate(WIN31_THEMES):
            r, c = i // 2, i % 2
            bx = cx + 10 + c * 144
            by = cy + 28 + r * 30
            act = (name == cur_wp)
            gdi.draw_button_3d(bx, by, 136, 24, name, pressed=act, font=gdi.font_small)
            gdi.fill_rect(bx + 6, by + 6, 12, 12, tuple(rgb))
            gdi.draw_rect(bx + 6, by + 6, 12, 12, WIN_BLACK)
            self.hits.append((bx, by, bx + 136, by + 24, "theme", (name, rgb)))

        gdi.draw_text("Pointer Speed (Hold B+Stick = Slow):", cx + 10, cy + 124, gdi.font_sys, WIN_BLACK)
        cur_spd = float(self.kernel.profile.get("mouse_speed", 1.0))
        for i, (lbl, val) in enumerate((("Slow", 0.7), ("Normal", 1.0), ("Fast", 1.4))):
            bx = cx + 10 + i * 96
            by = cy + 144
            gdi.draw_button_3d(bx, by, 88, 24, lbl, pressed=abs(cur_spd - val) < 0.1, font=gdi.font_sys)
            self.hits.append((bx, by, bx + 88, by + 24, "speed", val))
        gdi.set_clip(None)


# ---------------------------------------------------------------------------
# 9. MS-DOS PROMPT (COMMAND.COM) — Live DOS + Anbernic Shell!
# ---------------------------------------------------------------------------
@Win31AppRegistry.register('dos', 'command')
class DosPromptApp(Win31App):
    APP_NAME = "MS-DOS Prompt"
    EXE_NAME = "COMMAND.COM"
    ICON = "dos"

    def on_create(self, args=None):
        win = self.kernel.create_window(
            self.task, "MS-DOS Prompt", w=410, h=244, style=WS_DEFAULT, icon="dos", min_w=260, min_h=140,
        )
        self.hwnd = win.hwnd
        win.menus = [
            ("DOS", [
                ("cmd_ver", "VER"),
                ("cmd_mem", "MEM"),
                ("cmd_tasks", "TASKS"),
                ("cmd_dir", "DIR"),
                ("cmd_ski", "START SKI"),
                ("osk", "Keyboard (SELECT)"),
            ]),
        ]
        self.out_lines = [
            "Microsoft(R) MS-DOS(R) Version 6.22",
            "   (C)Copyright Microsoft Corp 1981-1994.",
            "Type HELP, DIR, MEM, TASKS, START SKI, or any Linux cmd.",
            "",
        ]
        self.inp = ""

    def run_cmd(self, cmd: str):
        cmd = cmd.strip()
        self.out_lines.append(f"C:\\WINDOWS>{cmd}")
        low = cmd.lower()
        if not cmd:
            pass
        elif low == "cls":
            self.out_lines = []
        elif low == "exit":
            self.kernel.destroy_window(self.hwnd)
            return
        elif low == "ver":
            self.out_lines.append("MS-DOS 6.22 / Windows 3.1 KRNL386 Enhanced Mode")
        elif low == "help":
            self.out_lines.extend([
                "Built-in: VER, MEM, TASKS, DIR, CLS, START <APP>, EXIT",
                "Apps: SKI, MINE, NOTEPAD, CALC, CLOCK, PAINT, KERNEL",
            ])
        elif low == "mem":
            used = sum(t.mem_kb for t in self.kernel.tasks.values())
            self.out_lines.append(f"640K Base | 16384K Extended | {used}K Used by {len(self.kernel.tasks)} tasks")
        elif low == "tasks":
            for t in self.kernel.tasks.values():
                self.out_lines.append(f"PID {t.pid}  {t.exe_name:<12}  {t.state:<7}  {t.mem_kb}KB  {t.msg_count} msgs")
        elif low.startswith("start "):
            target = low.split(" ", 1)[1].strip()
            t = self.kernel.spawn(target)
            self.out_lines.append(f"Spawned {t.exe_name} (PID {t.pid})" if t else f"Bad command or file name: {target}")
        elif low == "dir":
            try:
                names = sorted(os.listdir("/mnt/mmc"))[:12]
                for nm in names:
                    self.out_lines.append(f"  {nm}")
            except OSError:
                self.out_lines.append("Drive C: not ready")
        else:
            try:
                p = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=3, cwd="/mnt/mmc")
                txt = (p.stdout + p.stderr).strip()
                for ln in (txt.splitlines() if txt else ["(ok)"])[:14]:
                    self.out_lines.append(ln[:64])
            except Exception as exc:
                self.out_lines.append(f"Error: {exc}")
        self.out_lines = self.out_lines[-120:]

    def on_message(self, hwnd, msg, wparam=0, lparam=None):
        if msg == WM_CLOSE:
            self.kernel.destroy_window(hwnd)
        elif msg == WM_COMMAND:
            if wparam == "cmd_ver":
                self.run_cmd("VER")
            elif wparam == "cmd_mem":
                self.run_cmd("MEM")
            elif wparam == "cmd_tasks":
                self.run_cmd("TASKS")
            elif wparam == "cmd_dir":
                self.run_cmd("DIR")
            elif wparam == "cmd_ski":
                self.run_cmd("START SKI")
            elif wparam == "osk":
                cb = self.kernel.shell_hooks.get("toggle_inline_osk")
                if cb:
                    cb()
        elif msg == WM_CHAR and isinstance(wparam, str):
            self.inp += wparam
        elif msg == WM_KEYDOWN:
            if wparam == "ENTER":
                c = self.inp
                self.inp = ""
                self.run_cmd(c)
            elif wparam == "BACKSPACE":
                self.inp = self.inp[:-1]

    def on_paint(self, gdi, rect):
        cx, cy, cw, ch = rect
        gdi.set_clip(rect)
        gdi.fill_rect(cx, cy, cw, ch, WIN_BLACK)
        vis = max(1, (ch - 10) // 14)
        cur = "_" if int(time.time() * 2.2) % 2 == 0 else ""
        all_l = self.out_lines + [f"C:\\WINDOWS>{self.inp}{cur}"]
        shown = all_l[-vis:]
        for i, ln in enumerate(shown):
            gdi.draw_text(ln, cx + 6, cy + 4 + i * 14, gdi.font_mono, WIN_LTGRAY, max_w=cw - 12)
        gdi.set_clip(None)


# ---------------------------------------------------------------------------
# 10. KERNEL MONITOR (KRNL386.EXE) — Live Multitasking Kernel Inspector!
# ---------------------------------------------------------------------------
@Win31AppRegistry.register('kernel', 'krnl386')
class KernelMonitorApp(Win31App):
    APP_NAME = "KRNL386 Kernel Monitor"
    EXE_NAME = "KRNL386.EXE"
    ICON = "kernel"

    def on_create(self, args=None):
        win = self.kernel.create_window(
            self.task, "KRNL386 — 386 Enhanced Mode Kernel",
            x=150, y=132, w=442, h=256,
            style=WS_DEFAULT, icon="kernel", min_w=340, min_h=180,
        )
        self.hwnd = win.hwnd
        self.sel_pid = None
        self.row_hits = []
        self.btn_hits = []

    def on_message(self, hwnd, msg, wparam=0, lparam=None):
        if msg == WM_CLOSE:
            self.kernel.destroy_window(hwnd)
        elif msg == WM_LBUTTONDOWN and lparam:
            mx, my = lparam
            for x1, y1, x2, y2, pid in self.row_hits:
                if x1 <= mx < x2 and y1 <= my < y2:
                    self.sel_pid = pid
                    return
            for x1, y1, x2, y2, act in self.btn_hits:
                if x1 <= mx < x2 and y1 <= my < y2:
                    if act == "switch" and self.sel_pid in self.kernel.tasks:
                        t = self.kernel.tasks[self.sel_pid]
                        if t.hwnds:
                            self.kernel.focus_window(t.hwnds[0])
                    elif act == "kill" and self.sel_pid in self.kernel.tasks:
                        self.kernel.kill_task(self.sel_pid)
                    elif act == "spawn_ski":
                        self.kernel.spawn("ski")
                    elif act == "spawn_np":
                        self.kernel.spawn("notepad")
                    elif act == "tile":
                        self.kernel.tile_windows()
                    return

    def on_paint(self, gdi, rect):
        cx, cy, cw, ch = rect
        gdi.set_clip(rect)
        gdi.fill_rect(cx, cy, cw, ch, WIN_GRAY)

        # Kernel Telemetry Header
        up = int(time.time() - self.kernel.boot_time)
        mem = sum(t.mem_kb for t in self.kernel.tasks.values())
        hdr = f"Tasks: {len(self.kernel.tasks)} | Windows: {len(self.kernel.windows)} | Mem: {mem}KB | Msgs: {self.kernel.total_msgs_dispatched} | Up: {up}s"
        gdi.draw_bevel(cx + 6, cy + 6, cw - 12, 22, raised=False, fill=WIN_WHITE, thickness=1)
        gdi.draw_text(hdr, cx + 12, cy + 11, gdi.font_small, WIN_NAVY, max_w=cw - 24)

        # Process Table
        tx, ty, tw, th = cx + 6, cy + 34, cw - 12, max(60, ch - 72)
        gdi.fill_rect(tx, ty, tw, th, WIN_WHITE)
        gdi.draw_rect(tx, ty, tw, th, WIN_BLACK)
        gdi.fill_rect(tx + 1, ty + 1, tw - 2, 16, WIN_NAVY)
        gdi.draw_text("PID   EXE           STATE   MEM    MSGS   CPU(ms)", tx + 6, ty + 3, gdi.font_mono, WIN_WHITE)

        self.row_hits = []
        tasks = list(self.kernel.tasks.values())
        vis = max(1, (th - 20) // 16)
        for i, t in enumerate(tasks[:vis]):
            ry = ty + 19 + i * 16
            sel = (t.pid == self.sel_pid)
            if sel:
                gdi.fill_rect(tx + 1, ry, tw - 2, 15, WIN_NAVY)
            col = WIN_WHITE if sel else WIN_BLACK
            line = f"{t.pid:<5d} {t.exe_name:<13} {t.state:<7} {t.mem_kb:>4d}K  {t.msg_count:>5d}  {t.cpu_ms:>6.1f}"
            gdi.draw_text(line, tx + 6, ry + 1, gdi.font_mono, col, max_w=tw - 10)
            self.row_hits.append((tx + 1, ry, tx + tw - 1, ry + 16, t.pid))

        # Action Buttons
        self.btn_hits = []
        by = cy + ch - 30
        bx = cx + 6
        for act, lbl, bw in (
            ("switch", "Switch To", 76),
            ("kill", "End Task", 72),
            ("spawn_ski", "+ SkiFree", 78),
            ("spawn_np", "+ Notepad", 82),
            ("tile", "Tile All", 68),
        ):
            gdi.draw_button_3d(bx, by, bw, 24, lbl, font=gdi.font_sbold,
                               text_col=WIN_MAROON if act == "kill" else WIN_BLACK)
            self.btn_hits.append((bx, by, bx + bw, by + 24, act))
            bx += bw + 6
        gdi.set_clip(None)
