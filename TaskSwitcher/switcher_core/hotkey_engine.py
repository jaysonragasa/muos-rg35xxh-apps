#!/usr/bin/env python3
"""Linux evdev Global Hotkey Detector & Active Foreground Process Inspector (SRP)."""

import glob
import os
import select
import signal
import struct
import time

from switcher_core.constants import (
    APPS_ROOT,
    KNOWN_APPS,
    MEDIA_PAUSE_COMBO,
)

# Linux struct input_event on 64-bit ARM64: timeval (16B) + type (2B) + code (2B) + value (4B) = 24 bytes
EV_FMT = "<qqHHi"
EV_SIZE = struct.calcsize(EV_FMT)
EV_KEY = 1

# Map known foreground binaries -> (task_id, display_name, kind, act, uses_sigusr1)
MUOS_SYSTEM_PROCS = {
    "muxfrontend": ("sys::launcher", "MustardOS Home", "system", "launcher", False),
    "muxlaunch":   ("sys::launcher", "MustardOS Home", "system", "launcher", False),
    "muxapp":      ("sys::launcher", "MustardOS Home", "system", "appmenu",  False),
    "muxplore":    ("sys::explore",  "muOS Games",     "system", "explore",  False),
    "muxconfig":   ("sys::config",   "muOS Settings",  "system", "config",   False),
    "muxoption":   ("sys::explore",  "muOS Games",     "system", "explore",  False),
    "muxcollect":  ("sys::explore",  "muOS Games",     "system", "explore",  False),
    "muxhistory":  ("sys::explore",  "muOS Games",     "system", "explore",  False),
}


def inspect_foreground_app() -> dict | None:
    """
    Scan /proc for the currently running foreground application or muOS menu.
    Returns dict with keys: pid, id, name, kind, folder, act, sigusr1, is_switcher, is_retroarch
    """
    script_map = {}
    for app_name, meta in KNOWN_APPS.items():
        script_map[meta["script"]] = (app_name, meta)

    found_switcher = False
    found_retroarch = None
    found_custom = None
    found_muos = None

    try:
        entries = os.listdir("/proc")
    except OSError:
        return None

    for pid_s in entries:
        if not pid_s.isdigit():
            continue
        pid = int(pid_s)
        if pid == os.getpid():
            continue
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                raw = f.read()
        except OSError:
            continue
        if not raw:
            continue
        parts = [p.decode("utf-8", "ignore") for p in raw.split(b"\x00") if p]
        if not parts:
            continue
        cmd0 = os.path.basename(parts[0])
        joined = " ".join(parts)

        # Ignore our own daemon or switcher UI
        if "task_daemon.py" in joined:
            continue
        if "switcher_ui.py" in joined or "boot_manager.py" in joined:
            found_switcher = True
            continue

        if cmd0 == "retroarch" or "retroarch" in cmd0.lower():
            found_retroarch = {
                "pid": pid,
                "id": "game::retroarch",
                "name": "RetroArch Game",
                "kind": "game",
                "folder": "",
                "act": "explore",
                "sigusr1": False,
                "is_retroarch": True,
            }
            continue

        # Match known Python/custom muOS apps (prefer child app over parent Win8 if both exist!)
        matched_app = None
        for scr, (app_name, meta) in script_map.items():
            if scr in joined:
                matched_app = {
                    "pid": pid,
                    "id": f"app::{app_name}",
                    "name": app_name,
                    "kind": "app",
                    "folder": os.path.join(APPS_ROOT, app_name),
                    "act": "app",
                    "sigusr1": bool(meta.get("sigusr1", False)),
                    "is_retroarch": False,
                }
                break

        # Also catch any generic custom app launched from /mnt/mmc/MUOS/application/<Name>/
        if matched_app is None and APPS_ROOT in joined:
            for p in parts:
                if p.startswith(APPS_ROOT + "/"):
                    rel = p[len(APPS_ROOT) + 1 :]
                    app_folder_name = rel.split("/", 1)[0]
                    if app_folder_name and app_folder_name != "Task Switcher":
                        matched_app = {
                            "pid": pid,
                            "id": f"app::{app_folder_name}",
                            "name": app_folder_name,
                            "kind": "app",
                            "folder": os.path.join(APPS_ROOT, app_folder_name),
                            "act": "app",
                            "sigusr1": False,
                            "is_retroarch": False,
                        }
                        break

        if matched_app is not None:
            # If Win8 spawned another custom app, prioritize the child app!
            if found_custom is None or found_custom["name"] == "MuOS Live Tiles":
                found_custom = matched_app
            continue

        if cmd0 in MUOS_SYSTEM_PROCS:
            tid, nm, kind, act, s1 = MUOS_SYSTEM_PROCS[cmd0]
            found_muos = {
                "pid": pid,
                "id": tid,
                "name": nm,
                "kind": kind,
                "folder": "",
                "act": act,
                "sigusr1": s1,
                "is_retroarch": False,
            }

    if found_switcher:
        return {"is_switcher": True}
    if found_retroarch:
        return found_retroarch
    if found_custom:
        return found_custom
    if found_muos:
        return found_muos
    return None


def yield_foreground_process(fg: dict) -> bool:
    """
    Ask the foreground app cleanly to release the display.
    - Background-aware apps (PH Radio, Earth Radio, BT Audio): SIGUSR1 (keeps audio alive!)
    - Stock muOS frontend (muxfrontend): SIGTERM + wait + touch /tmp/safe_quit so EXEC_MUX() never hangs!
    - Other apps: SIGTERM + brief wait for clean DRM release.
    """
    pid = fg.get("pid")
    if not pid:
        return False
    sig = signal.SIGUSR1 if fg.get("sigusr1") else signal.SIGTERM
    try:
        os.kill(pid, sig)
    except (ProcessLookupError, PermissionError):
        return False

    # Wait up to 1.5s for the foreground process to exit & release KMS/DRM master cleanly
    deadline = time.time() + 1.5
    while time.time() < deadline:
        try:
            os.kill(pid, 0)
            time.sleep(0.025)
        except ProcessLookupError:
            break
        except PermissionError:
            break

    # CRITICAL for muOS EXEC_MUX(): func.sh waits in `while [ ! -f /tmp/safe_quit ]`!
    if fg.get("kind") == "system":
        try:
            with open("/tmp/safe_quit", "w", encoding="utf-8") as f:
                f.write("1\n")
        except OSError:
            pass
    return True


class EvdevComboDetector:
    """Zero-CPU blocking multi-device Linux evdev hotkey combo detector."""

    def __init__(self, combo: tuple[int, ...], media_combo: tuple[int, ...] = MEDIA_PAUSE_COMBO):
        self.combo = set(combo)
        self.media_combo = set(media_combo)
        self.held: set[int] = set()
        self.fds: list[int] = []
        self._last_fire_ts = 0.0
        self._last_media_ts = 0.0
        self._last_scan_ts = 0.0
        self.open_devices()

    def set_combo(self, combo: tuple[int, ...]):
        self.combo = set(combo)

    def open_devices(self):
        self.close_devices()
        for path in sorted(glob.glob("/dev/input/event*")):
            try:
                fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
                self.fds.append(fd)
            except OSError:
                continue
        self._last_scan_ts = time.time()

    def close_devices(self):
        for fd in self.fds:
            try:
                os.close(fd)
            except OSError:
                pass
        self.fds.clear()
        self.held.clear()

    def poll(self, timeout: float = 1.5, media_enabled: bool = True) -> str | None:
        """Block up to `timeout` seconds with ~0% CPU; returns 'switch', 'media_pause', or None."""
        now = time.time()
        if not self.fds and (now - self._last_scan_ts) > 3.0:
            self.open_devices()
            if not self.fds:
                time.sleep(min(timeout, 1.0))
                return None

        try:
            readable, _, _ = select.select(self.fds, [], [], timeout)
        except (OSError, ValueError):
            self.open_devices()
            return None

        fired: str | None = None
        for fd in readable:
            try:
                buf = os.read(fd, EV_SIZE * 32)
            except BlockingIOError:
                continue
            except OSError:
                self.open_devices()
                return None

            n = len(buf)
            for off in range(0, n - EV_SIZE + 1, EV_SIZE):
                _sec, _usec, etype, code, val = struct.unpack_from(EV_FMT, buf, off)
                if etype != EV_KEY:
                    continue
                if val == 1:
                    self.held.add(code)
                    ev = self._check_triggers(media_enabled)
                    if ev:
                        fired = ev
                elif val == 0:
                    self.held.discard(code)
        return fired

    def _check_triggers(self, media_enabled: bool) -> str | None:
        now = time.time()
        if self.combo and self.combo.issubset(self.held):
            if (now - self._last_fire_ts) >= 0.95:
                self._last_fire_ts = now
                return "switch"
        if media_enabled and self.media_combo and self.media_combo.issubset(self.held):
            if (now - self._last_media_ts) >= 0.65:
                self._last_media_ts = now
                return "media_pause"
        return None
