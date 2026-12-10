#!/usr/bin/env python3
"""
NTOSKRNL / DWM — Windows 8 Cooperative Multitasking Kernel & Window Manager Foundation.

Prepares Windows 8 Metro for a true multi-window / Snap / Desktop system (just like KRNL386
in our Windows 3.1 clone, modernized for Windows 8 NT 6.2):
  - Process Control Blocks (PCB) with PID, name, priority, state (Running / Suspended / System),
    CPU tick accounting, memory estimate, and per-process IPC message queue
  - Desktop Window Manager (DWM) Window objects with HWND, z-order, rect, mode
    ('fullscreen' | 'snapped_left' | 'snapped_right' | 'floating' | 'minimized'), and focus
  - Background task keep-alive (switch between running apps via Alt-Tab / App Switcher!)
  - Live telemetry snapshot for Windows 8 Task Manager
"""

import collections
import time

# Window layout states (ready for multi-window & Metro Snap)
WIN_FULLSCREEN    = "fullscreen"
WIN_SNAPPED_LEFT  = "snapped_left"
WIN_SNAPPED_RIGHT = "snapped_right"
WIN_FLOATING      = "floating"
WIN_MINIMIZED     = "minimized"

# Process states
PROC_SYSTEM    = "System"
PROC_RUNNING   = "Running"
PROC_SUSPENDED = "Suspended"


class NTWindow:
    """DWM-managed window surface handle."""

    def __init__(self, hwnd: int, pid: int, app_id: str, title: str,
                 rect: tuple[int, int, int, int] = (0, 0, 640, 480),
                 mode: str = WIN_FULLSCREEN):
        self.hwnd = hwnd
        self.pid = pid
        self.app_id = app_id
        self.title = title
        self.rect = list(rect)       # [x, y, w, h]
        self.mode = mode
        self.z_order = 0
        self.visible = True
        self.opacity = 1.0
        self.created_at = time.time()


class NTProcess:
    """Kernel Process Control Block (PCB) for a Windows 8 app or system service."""

    def __init__(self, pid: int, app_id: str, name: str,
                 state: str = PROC_RUNNING, priority: int = 8,
                 mem_kb: int = 2048, is_system: bool = False):
        self.pid = pid
        self.app_id = app_id
        self.name = name
        self.state = state
        self.priority = priority
        self.mem_kb = mem_kb
        self.is_system = is_system
        self.hwnd: int | None = None
        self.cpu_ms = 0.0
        self.cpu_recent_ms = 0.0
        self.ticks = 0
        self.started_at = time.time()
        self.last_active = self.started_at
        self.msg_queue = collections.deque(maxlen=64)

    def post_message(self, msg_type: str, payload=None):
        self.msg_queue.append((msg_type, payload, time.time()))

    def drain_messages(self) -> list:
        out = list(self.msg_queue)
        self.msg_queue.clear()
        return out


class NTKernel:
    """Windows 8 NT 6.2 Cooperative Kernel + Desktop Window Manager (DWM)."""

    def __init__(self):
        self._next_pid = 4
        self._next_hwnd = 0x1000
        self.procs: dict[int, NTProcess] = {}
        self.windows: dict[int, NTWindow] = {}
        self.z_stack: list[int] = []  # bottom -> top HWNDs
        self.focused_hwnd: int | None = None
        self.boot_time = time.time()
        self.total_ticks = 0
        self.context_switches = 0
        self._window_timers: list[tuple[float, callable]] = []

        # Spawn foundational Windows 8 NT system processes (mirroring real Win8!)
        self.pid_system = self._spawn_system("ntoskrnl", "System (ntoskrnl.exe)", 12800, priority=15)
        self.pid_dwm    = self._spawn_system("dwm",      "Desktop Window Manager (dwm.exe)", 18400, priority=13)
        self.pid_shell  = self._spawn_system("explorer", "Start Shell (explorer.exe)", 14200, priority=10)
        self.pid_feeds  = self._spawn_system("feeds",    "Live Tile Broker (RuntimeBroker.exe)", 6400, priority=7)

    def _spawn_system(self, app_id: str, name: str, mem_kb: int, priority: int = 10) -> int:
        pid = self._next_pid
        self._next_pid += 4
        p = NTProcess(pid, app_id, name, state=PROC_SYSTEM, priority=priority, mem_kb=mem_kb, is_system=True)
        self.procs[pid] = p
        return pid

    def find_by_app_id(self, app_id: str) -> NTProcess | None:
        for p in self.procs.values():
            if p.app_id == app_id:
                return p
        return None

    def launch_or_focus(self, app_id: str, title: str, mem_kb: int = 4096,
                        mode: str = WIN_FULLSCREEN, rect=(0, 0, 640, 480)) -> NTProcess:
        """Spawn a new NTProcess + DWM NTWindow, or resume & focus an already-running app."""
        existing = self.find_by_app_id(app_id)
        if existing and not existing.is_system:
            existing.state = PROC_RUNNING
            existing.last_active = time.time()
            if existing.hwnd and existing.hwnd in self.windows:
                self.focus_window(existing.hwnd)
            self.context_switches += 1
            return existing

        pid = self._next_pid
        self._next_pid += 4
        proc = NTProcess(pid, app_id, title, state=PROC_RUNNING, priority=8, mem_kb=mem_kb, is_system=False)
        hwnd = self._next_hwnd
        self._next_hwnd += 16
        win = NTWindow(hwnd, pid, app_id, title, rect=rect, mode=mode)
        proc.hwnd = hwnd

        self.procs[pid] = proc
        self.windows[hwnd] = win
        self.z_stack.append(hwnd)
        self._recalc_z()
        self.focus_window(hwnd)
        self.context_switches += 1
        return proc

    def suspend_app(self, app_id: str):
        """Windows 8 Metro suspend: keeps app state & HWND alive in background for instant resume!"""
        p = self.find_by_app_id(app_id)
        if p and not p.is_system:
            p.state = PROC_SUSPENDED
            if p.hwnd and p.hwnd in self.windows:
                self.windows[p.hwnd].visible = False
            if self.focused_hwnd == p.hwnd:
                self.focused_hwnd = None
            self.context_switches += 1

    def terminate_pid(self, pid: int) -> bool:
        p = self.procs.get(pid)
        if not p or p.is_system:
            return False
        if p.hwnd in self.windows:
            if p.hwnd in self.z_stack:
                self.z_stack.remove(p.hwnd)
            if self.focused_hwnd == p.hwnd:
                self.focused_hwnd = self.z_stack[-1] if self.z_stack else None
            del self.windows[p.hwnd]
        del self.procs[pid]
        self._recalc_z()
        self.context_switches += 1
        return True

    def focus_window(self, hwnd: int):
        if hwnd not in self.windows:
            return
        # Suspend other fullscreen Metro windows cleanly
        w = self.windows[hwnd]
        w.visible = True
        if w.mode == WIN_FULLSCREEN:
            for oh, ow in self.windows.items():
                if oh != hwnd and ow.mode == WIN_FULLSCREEN:
                    ow.visible = False
                    op = self.procs.get(ow.pid)
                    if op and not op.is_system:
                        op.state = PROC_SUSPENDED
        if hwnd in self.z_stack:
            self.z_stack.remove(hwnd)
        self.z_stack.append(hwnd)
        self.focused_hwnd = hwnd
        p = self.procs.get(w.pid)
        if p and not p.is_system:
            p.state = PROC_RUNNING
            p.last_active = time.time()
        self._recalc_z()

    def _recalc_z(self):
        for zi, h in enumerate(self.z_stack):
            if h in self.windows:
                self.windows[h].z_order = zi

    def running_app_ids(self) -> list[str]:
        """Return active user Metro app IDs ordered most-recently-used first (for Win8 App Switcher!)."""
        apps = [p for p in self.procs.values() if not p.is_system and p.app_id != "screensaver"]
        apps.sort(key=lambda p: p.last_active, reverse=True)
        return [p.app_id for p in apps]

    def tick(self, dt: float, active_app_id: str | None, render_ms: float = 0.0):
        """Cooperative scheduler slice: accounts CPU time across NTOSKRNL, DWM, Shell, and active app."""
        self.total_ticks += 1
        # Decay recent CPU exponentially
        decay = max(0.0, 1.0 - dt * 1.5)
        for p in self.procs.values():
            p.cpu_recent_ms *= decay

        # Account frame work cleanly
        dwm_ms = render_ms * 0.45
        fg_ms = render_ms * 0.45
        sys_ms = max(0.05, render_ms * 0.10)

        if self.pid_system in self.procs:
            self.procs[self.pid_system].cpu_ms += sys_ms
            self.procs[self.pid_system].cpu_recent_ms += sys_ms
            self.procs[self.pid_system].ticks += 1
        if self.pid_dwm in self.procs:
            self.procs[self.pid_dwm].cpu_ms += dwm_ms
            self.procs[self.pid_dwm].cpu_recent_ms += dwm_ms
            self.procs[self.pid_dwm].ticks += 1

        target_pid = self.pid_shell
        if active_app_id:
            ap = self.find_by_app_id(active_app_id)
            if ap:
                target_pid = ap.pid
        if target_pid in self.procs:
            tp = self.procs[target_pid]
            tp.cpu_ms += fg_ms
            tp.cpu_recent_ms += fg_ms
            tp.ticks += 1

    def snapshot_procs(self) -> list[dict]:
        out = []
        for p in self.procs.values():
            w = self.windows.get(p.hwnd) if p.hwnd else None
            out.append({
                "pid": p.pid,
                "app_id": p.app_id,
                "name": p.name,
                "state": p.state,
                "priority": p.priority,
                "hwnd": f"0x{p.hwnd:04X}" if p.hwnd else "—",
                "mode": w.mode if w else "kernel",
                "mem_mb": p.mem_kb / 1024.0,
                "cpu_ms": p.cpu_ms,
                "cpu_recent": min(99.9, p.cpu_recent_ms * 3.5),
                "is_system": p.is_system,
            })
        out.sort(key=lambda r: (0 if r["state"] == PROC_RUNNING else (1 if r["state"] == PROC_SYSTEM else 2),
                                -r["cpu_recent"], r["pid"]))
        return out
