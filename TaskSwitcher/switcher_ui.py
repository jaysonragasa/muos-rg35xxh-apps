#!/usr/bin/env python3
"""
muOS ALT+TAB Task Switcher UI (60 FPS SDL2 Card Carousel + Quick Media Controls + Quick Launch).

Usage:
  python3 switcher_ui.py               # Invoked by hotkey router (pre-selects previous app!)
  python3 switcher_ui.py --standalone  # Opened directly from muOS Applications menu
"""

import ctypes
import os
import signal
import subprocess
import sys
import time

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from switcher_core.constants import (
    BTN_A,
    BTN_B,
    BTN_F,
    BTN_L1,
    BTN_L2,
    BTN_R1,
    BTN_R2,
    BTN_SELECT,
    BTN_START,
    BTN_X,
    BTN_Y,
    DAEMON_LOG_PATH,
    DAEMON_PID_PATH,
    HOTKEY_PRESETS,
    SYSTEM_DESTINATIONS,
)
from switcher_core.registry import (
    LiveAudioProbeRegistry,
    build_switcher_cards,
    discover_installed_apps,
)
from switcher_core.renderer import SDL_Event, SwitcherRenderer, sdl
from switcher_core.state_store import SwitcherStateStore
from switcher_core.views import SwitcherViews


def is_daemon_running() -> bool:
    try:
        if os.path.isfile(DAEMON_PID_PATH):
            pid = int(open(DAEMON_PID_PATH, "r", encoding="utf-8").read().strip())
            os.kill(pid, 0)
            return True
    except Exception:
        pass
    try:
        r = subprocess.run(["pgrep", "-f", "task_daemon.py"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1.0)
        return r.returncode == 0
    except Exception:
        return False


def ensure_daemon_state(enabled: bool) -> bool:
    running = is_daemon_running()
    if enabled and not running:
        daemon_py = os.path.join(APP_DIR, "task_daemon.py")
        if os.path.isfile(daemon_py):
            try:
                os.makedirs(os.path.dirname(DAEMON_LOG_PATH), exist_ok=True)
                log_f = open(DAEMON_LOG_PATH, "a", encoding="utf-8")
                subprocess.Popen(
                    [sys.executable, daemon_py],
                    cwd=APP_DIR,
                    stdout=subprocess.DEVNULL,
                    stderr=log_f,
                    start_new_session=True,
                )
                time.sleep(0.15)
            except Exception:
                pass
        return is_daemon_running()
    elif not enabled and running:
        try:
            subprocess.run(["pkill", "-f", "task_daemon.py"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1.5)
            time.sleep(0.1)
        except Exception:
            pass
        return is_daemon_running()
    return running


class TaskSwitcherApp:
    def __init__(self, standalone: bool = False):
        self.standalone = standalone
        self.store = SwitcherStateStore()
        self.cfg = self.store.load_config()
        self.triggered_by_hotkey = not standalone
        # Consume any pending trigger so we don't loop back into switcher
        trig = self.store.consume_trigger()
        self.source_app = (trig or {}).get("source") or self.store.get_current_app()

        # Ensure background daemon matches saved config
        self.daemon_alive = ensure_daemon_state(bool(self.cfg.get("daemon_enabled", True)))

        self.gfx = SwitcherRenderer()
        self.views = SwitcherViews()
        self.joy = sdl.SDL_JoystickOpen(0) if sdl.SDL_NumJoysticks() > 0 else None

        self.running = True
        self.mode = "cards"  # cards | launch | settings
        self.cards, self.active_audio = build_switcher_cards(self.store)

        # Like real ALT+TAB: if triggered via hotkey and >=2 cards exist, pre-select the PREVIOUS app (idx 1)!
        self.sel_idx = 1 if (self.triggered_by_hotkey and len(self.cards) >= 2) else 0
        self.scroll_pos = float(self.sel_idx)

        self.launch_items = discover_installed_apps() + [dict(d) for d in SYSTEM_DESTINATIONS]
        self.launch_idx = 0
        self.settings_idx = 0

        self.toast_msg = ""
        self.toast_until = 0.0
        self.dpad_prev = (0, 0)
        self.dpad_next_rep = 0.0
        self.last_audio_poll = time.time()
        self._chosen = False

    def show_toast(self, msg: str, dur: float = 2.0):
        self.toast_msg = msg
        self.toast_until = time.time() + dur

    def _refresh_cards(self):
        cur_id = self.cards[self.sel_idx]["id"] if self.cards and 0 <= self.sel_idx < len(self.cards) else None
        self.cards, self.active_audio = build_switcher_cards(self.store)
        if not self.cards:
            self.sel_idx = 0
        elif cur_id:
            found = next((i for i, c in enumerate(self.cards) if c["id"] == cur_id), None)
            self.sel_idx = found if found is not None else min(self.sel_idx, len(self.cards) - 1)
        else:
            self.sel_idx = min(self.sel_idx, len(self.cards) - 1)

    def _switch_to_target(self, item: dict):
        kind = item.get("kind", "app")
        if kind == "app":
            folder = item.get("folder", "")
            if not folder or not os.path.isdir(folder):
                self.show_toast(f"App folder missing: {item.get('name', '')}")
                return
            self.store.record_task(
                task_id=item["id"],
                name=item["name"],
                kind="app",
                folder=folder,
                act="app",
                subtitle=item.get("subtitle", ""),
                bg_active=bool(item.get("bg_active", False)),
                promote_front=True,
            )
            self.store.set_current_app(item)
            self.store.write_route_target("app", folder)
        else:
            act = item.get("act", "launcher")
            self.store.record_task(
                task_id=item["id"],
                name=item["name"],
                kind="system",
                act=act,
                subtitle=item.get("subtitle", ""),
                promote_front=True,
            )
            self.store.set_current_app(item)
            self.store.write_route_target(act, "")

        self._chosen = True
        self.running = False

    def _cancel_and_return(self):
        """Return to the app we came from (or exit to muOS app menu if opened standalone)."""
        if self.triggered_by_hotkey and self.source_app:
            src = self.source_app
            if src.get("kind") == "app" and src.get("folder") and os.path.isdir(src["folder"]):
                self.store.write_route_target("app", src["folder"])
                self._chosen = True
            elif src.get("act"):
                self.store.write_route_target(src["act"], "")
                self._chosen = True
        self.running = False

    def _close_selected_card(self):
        if not self.cards or not (0 <= self.sel_idx < len(self.cards)):
            return
        card = self.cards[self.sel_idx]
        if card.get("kind") == "system":
            self.show_toast("System menu cannot be closed")
            return
        probe_id = card.get("audio_probe", "")
        if probe_id:
            probe = LiveAudioProbeRegistry.get(probe_id)
            if probe:
                probe.stop_background()
        # Clean thumbnail if present
        th = card.get("thumb", "")
        if th and os.path.isfile(th):
            try:
                os.remove(th)
            except OSError:
                pass
        self.store.remove_task(card["id"])
        self.show_toast(f"Closed {card['name']}")
        self._refresh_cards()

    def _toggle_active_audio(self):
        if not self.active_audio:
            self.show_toast("No background audio active")
            return
        probe, ast = self.active_audio[0]
        if probe.toggle_pause():
            self.show_toast(f"{probe.app_name}: {'Paused' if ast['playing'] else 'Playing'}", 1.5)
            time.sleep(0.08)
            self._refresh_cards()

    def settings_rows(self) -> list[tuple[str, str, str, str]]:
        _, hk_lbl, _ = self.store.get_hotkey_combo(self.cfg)
        d_on = bool(self.cfg.get("daemon_enabled", True))
        m_on = bool(self.cfg.get("media_hotkey_enabled", True))
        r_on = bool(self.cfg.get("protect_retroarch", True))
        return [
            (
                "daemon",
                "Global ALT+TAB Hotkey Daemon",
                f"ON ({'RUNNING' if self.daemon_alive else 'STARTING'})" if d_on else "OFF",
                "Listens globally with 0% idle CPU across muOS & apps",
            ),
            (
                "hotkey",
                "ALT+TAB Hotkey Combo",
                hk_lbl,
                "Press this button combo anywhere to open Task Switcher",
            ),
            (
                "media_hk",
                "Quick Media Pause Hotkey (MENU + Y)",
                "ON" if m_on else "OFF",
                "Play/Pause background radio or BT audio without switching",
            ),
            (
                "ra_guard",
                "RetroArch Double-Tap Guard",
                "ON" if r_on else "OFF",
                "Require double-pressing hotkey inside games to prevent accidents",
            ),
        ]

    def _apply_setting(self, delta: int = 1):
        rows = self.settings_rows()
        key = rows[self.settings_idx][0]
        if key == "daemon":
            new_val = not bool(self.cfg.get("daemon_enabled", True))
            self.cfg["daemon_enabled"] = new_val
            self.store.save_config(self.cfg)
            self.daemon_alive = ensure_daemon_state(new_val)
            self.show_toast(f"Global Hotkey Daemon: {'ON' if new_val else 'OFF'}")
        elif key == "hotkey":
            cur_id = self.cfg.get("hotkey_preset", "menu_r1")
            idx = next((i for i, p in enumerate(HOTKEY_PRESETS) if p[0] == cur_id), 0)
            nxt = HOTKEY_PRESETS[(idx + delta) % len(HOTKEY_PRESETS)]
            self.cfg["hotkey_preset"] = nxt[0]
            self.store.save_config(self.cfg)
            self.show_toast(f"Hotkey set to: {nxt[1]}")
        elif key == "media_hk":
            self.cfg["media_hotkey_enabled"] = not bool(self.cfg.get("media_hotkey_enabled", True))
            self.store.save_config(self.cfg)
            self.show_toast(f"MENU+Y Media Pause: {'ON' if self.cfg['media_hotkey_enabled'] else 'OFF'}")
        elif key == "ra_guard":
            self.cfg["protect_retroarch"] = not bool(self.cfg.get("protect_retroarch", True))
            self.store.save_config(self.cfg)
            self.show_toast(f"RetroArch Guard: {'ON' if self.cfg['protect_retroarch'] else 'OFF'}")

    def _on_dir(self, dx: int, dy: int):
        if self.mode == "cards":
            if dx != 0 and self.cards:
                self.sel_idx = (self.sel_idx + dx) % len(self.cards)
        elif self.mode == "launch":
            n = len(self.launch_items)
            if n == 0:
                return
            if dx != 0:
                self.launch_idx = (self.launch_idx + dx) % n
            elif dy != 0:
                self.launch_idx = max(0, min(n - 1, self.launch_idx + dy * 2))
        elif self.mode == "settings":
            n = len(self.settings_rows())
            if dy != 0:
                self.settings_idx = (self.settings_idx + dy) % n
            elif dx != 0:
                self._apply_setting(dx)

    def _on_button(self, btn: int):
        if self.mode == "cards":
            if btn in (BTN_L1, BTN_L2):
                self._on_dir(-1, 0)
            elif btn in (BTN_R1, BTN_R2):
                self._on_dir(1, 0)
            elif btn == BTN_A and self.cards:
                self._switch_to_target(self.cards[self.sel_idx])
            elif btn == BTN_X:
                self._close_selected_card()
            elif btn == BTN_Y:
                self._toggle_active_audio()
            elif btn == BTN_SELECT:
                self.mode = "launch"
            elif btn == BTN_START:
                self.mode = "settings"
            elif btn in (BTN_B, BTN_F):
                self._cancel_and_return()

        elif self.mode == "launch":
            if btn in (BTN_B, BTN_SELECT):
                self.mode = "cards"
            elif btn == BTN_A and self.launch_items:
                self._switch_to_target(self.launch_items[self.launch_idx])

        elif self.mode == "settings":
            if btn in (BTN_B, BTN_START):
                self.mode = "cards"
            elif btn == BTN_A:
                self._apply_setting(1)

    def _poll_inputs(self):
        ev = SDL_Event()
        while sdl.SDL_PollEvent(ctypes.byref(ev)):
            etype = int.from_bytes(ev.raw[0:4], "little")
            if etype == 0x100:
                self.running = False
            elif etype == 0x603:  # SDL_JOYBUTTONDOWN
                self._on_button(int(ev.raw[12]))
            elif etype == 0x300:  # Keyboard fallback
                sym = int.from_bytes(ev.raw[20:24], "little")
                if sym == 27:
                    self._on_button(BTN_B)
                elif sym in (13, 32):
                    self._on_button(BTN_A)
                elif sym == 1073741904:
                    self._on_dir(-1, 0)
                elif sym == 1073741903:
                    self._on_dir(1, 0)
                elif sym == 1073741906:
                    self._on_dir(0, -1)
                elif sym == 1073741905:
                    self._on_dir(0, 1)

        if self.joy:
            hat = sdl.SDL_JoystickGetHat(self.joy, 0)
            dx = -1 if (hat & 8) else (1 if (hat & 2) else 0)
            dy = -1 if (hat & 1) else (1 if (hat & 4) else 0)
            if dx == 0 and dy == 0:
                ax0 = sdl.SDL_JoystickGetAxis(self.joy, 0)
                ax1 = sdl.SDL_JoystickGetAxis(self.joy, 1)
                if abs(ax0) > 16000:
                    dx = 1 if ax0 > 0 else -1
                elif abs(ax1) > 16000:
                    dy = 1 if ax1 > 0 else -1

            now = time.time()
            cur = (dx, dy)
            if cur != (0, 0):
                if cur != self.dpad_prev:
                    self.dpad_prev = cur
                    self.dpad_next_rep = now + 0.28
                    self._on_dir(dx, dy)
                elif now >= self.dpad_next_rep:
                    self.dpad_next_rep = now + 0.11
                    self._on_dir(dx, dy)
            else:
                self.dpad_prev = (0, 0)

    def run(self):
        def _stop(_sig, _frame):
            self.running = False

        signal.signal(signal.SIGTERM, _stop)
        signal.signal(signal.SIGINT, _stop)

        try:
            while self.running:
                t0 = time.perf_counter()
                self._poll_inputs()
                if not self.running:
                    break

                # Smooth carousel glide
                diff = float(self.sel_idx) - self.scroll_pos
                if abs(diff) < 0.004:
                    self.scroll_pos = float(self.sel_idx)
                else:
                    self.scroll_pos += diff * 0.28

                # Refresh live background audio metadata every 1.2s
                now = time.time()
                if now - self.last_audio_poll > 1.2:
                    self.last_audio_poll = now
                    self._refresh_cards()

                self.views.render(self)
                dt = time.perf_counter() - t0
                if dt < 0.016:
                    time.sleep(0.016 - dt)
        finally:
            if not self._chosen and self.standalone:
                self.store.clear_route_target()
            if self.joy:
                sdl.SDL_JoystickClose(self.joy)
            self.gfx.shutdown()


def main():
    standalone = "--standalone" in sys.argv[1:]
    TaskSwitcherApp(standalone=standalone).run()


if __name__ == "__main__":
    main()
