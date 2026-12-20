#!/usr/bin/env python3
"""
muOS ALT+TAB Task Switcher Background Hotkey Daemon (0% Idle CPU).

Listens passively on /dev/input/event* for the configured global combo (default: MENU + R1),
records the foreground app in MRU order, triggers graceful display handoff (keeping background
PH Radio / Earth Radio / Bluetooth Audio alive!), and supports MENU + Y instant Play/Pause.
"""

import os
import signal
import sys
import time

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from switcher_core.constants import CONFIG_PATH, DAEMON_PID_PATH
from switcher_core.hotkey_engine import (
    EvdevComboDetector,
    inspect_foreground_app,
    yield_foreground_process,
)
from switcher_core.registry import LiveAudioProbeRegistry
from switcher_core.state_store import SwitcherStateStore, ensure_runtime_dir


def _write_pid():
    ensure_runtime_dir()
    try:
        with open(DAEMON_PID_PATH, "w", encoding="utf-8") as f:
            f.write(f"{os.getpid()}\n")
    except OSError:
        pass


def _clear_pid():
    try:
        if os.path.isfile(DAEMON_PID_PATH):
            with open(DAEMON_PID_PATH, "r", encoding="utf-8") as f:
                if f.read().strip() == str(os.getpid()):
                    os.remove(DAEMON_PID_PATH)
    except OSError:
        pass


class TaskSwitcherDaemon:
    def __init__(self):
        self.running = True
        self.store = SwitcherStateStore()
        self.cfg = self.store.load_config()
        self._cfg_mtime = self._get_cfg_mtime()
        _, _, combo = self.store.get_hotkey_combo(self.cfg)
        self.detector = EvdevComboDetector(combo)
        self._ra_first_tap_ts = 0.0

    def _get_cfg_mtime(self) -> float:
        try:
            return os.path.getmtime(CONFIG_PATH)
        except OSError:
            return 0.0

    def _maybe_reload_config(self):
        mt = self._get_cfg_mtime()
        if mt != self._cfg_mtime:
            self._cfg_mtime = mt
            self.cfg = self.store.load_config()
            _, _, combo = self.store.get_hotkey_combo(self.cfg)
            self.detector.set_combo(combo)

    def _handle_media_pause(self):
        active = LiveAudioProbeRegistry.active_streams()
        if active:
            probe, _ = active[0]
            probe.toggle_pause()

    def _handle_switch(self):
        if not self.cfg.get("daemon_enabled", True):
            return
        fg = inspect_foreground_app()
        if fg is None:
            return
        if fg.get("is_switcher"):
            return

        # Protect RetroArch gameplay from accidental single-tap exits
        if fg.get("is_retroarch") and self.cfg.get("protect_retroarch", True):
            now = time.time()
            if (now - self._ra_first_tap_ts) > 2.2:
                self._ra_first_tap_ts = now
                return
            self._ra_first_tap_ts = 0.0

        # Record foreground app at front of MRU task deck
        if not fg.get("is_retroarch"):
            self.store.record_task(
                task_id=fg["id"],
                name=fg["name"],
                kind=fg["kind"],
                folder=fg.get("folder", ""),
                act=fg.get("act", "app"),
                promote_front=True,
            )
            self.store.set_current_app(fg)

        self.store.write_trigger(fg)
        yield_foreground_process(fg)

    def run(self):
        def _stop(_sig, _frame):
            self.running = False

        signal.signal(signal.SIGTERM, _stop)
        signal.signal(signal.SIGINT, _stop)
        _write_pid()

        try:
            while self.running:
                self._maybe_reload_config()
                ev = self.detector.poll(
                    timeout=1.5,
                    media_enabled=bool(self.cfg.get("media_hotkey_enabled", True)),
                )
                if ev == "switch":
                    self._handle_switch()
                elif ev == "media_pause":
                    self._handle_media_pause()
        finally:
            self.detector.close_devices()
            _clear_pid()


def main():
    TaskSwitcherDaemon().run()


if __name__ == "__main__":
    main()
