#!/usr/bin/env python3
"""App launcher, external muOS app/ROM handoff, and Dual-Boot Manager toggle."""

import os
import subprocess

from feeds import discover_anbernic_apps
from metro_gfx import SCREEN_H, SCREEN_W, sdl
from shell.constants import (
    BOOT_FLAG_PATH,
    WIN8_NEXT_ACT_PATH,
    WIN8_RETURN_FLAG,
)


class AppLauncherMixin:
    """Single-responsibility launcher for built-in Metro apps, external muOS apps, and ROMs."""

    def refresh_anbernic_apps(self):
        self.anbernic_apps = discover_anbernic_apps()

    def launch_tile(self, idx: int):
        if not (0 <= idx < len(self.tiles)):
            return
        t = self.tiles[idx]
        t["press"] = 1.0
        self.appbar_open = False
        self.charms_open = False
        rect = (t["ax"] - self.scroll_x, t["ay"], t["aw"], t["ah"])
        self.trans = {
            "mode": "launch", "t": 0.0, "dur": 0.36,
            "rect": rect, "color": tuple(t["color"]),
            "icon": t["icon"], "name": t["name"], "app_id": t["app_id"],
        }

    def launch_entry_id(self, app_id: str):
        col, icon, name = (27, 161, 226), "app", app_id.title()
        for t in self.tiles:
            if t["app_id"] == app_id:
                col, icon, name = tuple(t["color"]), t["icon"], t["name"]
                break
        if app_id.startswith("muos::"):
            for a in self.anbernic_apps:
                if a["id"] == app_id:
                    col, icon, name = a["color"], a["icon_hint"], a["name"]
                    break
        self.trans = {
            "mode": "launch", "t": 0.0, "dur": 0.32,
            "rect": (SCREEN_W // 2 - 60, SCREEN_H // 2 - 60, 120, 120),
            "color": col, "icon": icon, "name": name, "app_id": app_id,
        }

    def is_boot_manager_enabled(self) -> bool:
        return os.path.exists(BOOT_FLAG_PATH)

    def toggle_boot_manager(self):
        try:
            if os.path.exists(BOOT_FLAG_PATH):
                os.remove(BOOT_FLAG_PATH)
                self.show_toast("Dual-Boot Manager: OFF (Stock muOS on boot)")
            else:
                with open(BOOT_FLAG_PATH, "w", encoding="utf-8") as f:
                    f.write("1\n")
                self.show_toast("Dual-Boot Manager: ON (Choose OS on boot)")
        except Exception:
            self.show_toast("Could not update boot setting")

    def request_muos_action(self, action: str):
        """Hand off cleanly to a native muOS frontend module.
        Games (explore) and muOS Settings (config) automatically return right back to Windows 8 on B!
        """
        act = action.strip()
        try:
            if act in ("explore", "config"):
                with open(WIN8_RETURN_FLAG, "w", encoding="utf-8") as f:
                    f.write("1\n")
            elif os.path.exists(WIN8_RETURN_FLAG):
                os.remove(WIN8_RETURN_FLAG)
            with open(WIN8_NEXT_ACT_PATH, "w", encoding="utf-8") as f:
                f.write(act + "\n")
        except Exception:
            pass
        self.running = False

    def _complete_launch(self, app_id: str):
        if app_id.startswith("muos_action::"):
            self.request_muos_action(app_id.split("::", 1)[1])
            return
        if app_id in self.apps:
            self.active_app_id = app_id
            title = next((t["name"] for t in self.tiles if t["app_id"] == app_id), app_id.title())
            self.kernel.launch_or_focus(app_id, title)
            self.apps[app_id].on_open()
        elif app_id.startswith("muos::"):
            target = next((a for a in self.anbernic_apps if a["id"] == app_id), None)
            if target and os.path.isfile(target["launcher"]):
                self._launch_external_muos_app(target)
            else:
                self.show_toast("Anbernic app launcher not found")

    def _frontend_has_alttab_router(self) -> bool:
        try:
            with open("/opt/muos/script/mux/frontend.sh", "r", encoding="utf-8", errors="ignore") as f:
                return "ALTTAB_ROUTE_START" in f.read()
        except OSError:
            return False

    def _record_win8_in_alttab(self):
        try:
            import sys
            ts_dir = "/mnt/mmc/MUOS/application/Task Switcher"
            if os.path.isdir(ts_dir):
                if ts_dir not in sys.path:
                    sys.path.insert(0, ts_dir)
                from switcher_core.state_store import SwitcherStateStore
                SwitcherStateStore().record_task(
                    task_id="app::MuOS Live Tiles",
                    name="MuOS Live Tiles",
                    kind="app",
                    folder="/mnt/mmc/MUOS/application/MuOS Live Tiles",
                    act="app",
                    subtitle="Start Screen",
                    promote_front=True,
                )
        except Exception:
            pass

    def _launch_external_muos_app(self, app_info: dict):
        """
        Hand off cleanly to an external Anbernic muOS app.
        When the frontend.sh ALT+TAB router is installed, exit win8.py completely and let
        frontend.sh launch the app in a fresh Mali-G31 process (prevents libMali in-process
        EGL/KMSDRM re-init tile corruption & flickering blocks!), returning automatically to
        a fresh MuOS Live Tiles process on normal app quit.
        """
        self.save_state()
        if self._frontend_has_alttab_router():
            try:
                self.gfx.capture_bmp("/tmp/alttab/thumb_muos_live_tiles.bmp")
            except Exception:
                pass
            self._record_win8_in_alttab()
            try:
                os.makedirs("/tmp/alttab", exist_ok=True)
                with open("/tmp/alttab/next_act", "w", encoding="utf-8") as f:
                    f.write("app\n")
                with open("/tmp/alttab/next_app", "w", encoding="utf-8") as f:
                    f.write(app_info["folder"].strip() + "\n")
                # Return back to a fresh Win8 process when external app quits normally via [B]
                if os.path.basename(app_info["folder"]) != "Task Switcher":
                    with open("/tmp/win8_return_on_appmenu", "w", encoding="utf-8") as f:
                        f.write("1\n")
            except OSError:
                pass
            self.running = False
            return

        # Fallback when running without frontend.sh router hook
        if self.joy:
            sdl.SDL_JoystickClose(self.joy)
            self.joy = None
        self.gfx.shutdown_sdl()

        env = os.environ.copy()
        env["XDG_RUNTIME_DIR"] = "/var/run"
        env["PIPEWIRE_RUNTIME_DIR"] = "/var/run"
        try:
            subprocess.run(["sh", app_info["launcher"]], cwd=app_info["folder"], env=env)
        except Exception:
            pass

        self.gfx.init_sdl()
        self.joy = sdl.SDL_JoystickOpen(0) if sdl.SDL_NumJoysticks() > 0 else None
        self.joy_axes = sdl.SDL_JoystickNumAxes(self.joy) if self.joy else 0
        self.active_app_id = None
        self.trigger_entrance()
        self.show_toast(f"Returned from {app_info['name']}")

    def launch_rom(self, game: dict):
        """Hand off SDL2 cleanly to muOS launch.sh (RetroArch / PortMaster) and return straight to Win8 Games!"""
        self.save_state()
        if self.joy:
            sdl.SDL_JoystickClose(self.joy)
            self.joy = None
        self.gfx.shutdown_sdl()

        rom_lines = [
            game["name"],
            game["core"],
            game["assign"],
            game["catalogue"],
            str(game.get("cache", "0")),
            game["launch"],
            game["mount"],
            game["subdir"],
            game["filename"],
        ]
        try:
            with open("/tmp/rom_go", "w", encoding="utf-8") as f:
                f.write("\n".join(rom_lines) + "\n")
            with open("/tmp/gov_go", "w", encoding="utf-8") as f:
                f.write((game.get("gov") or "ondemand") + "\n")
            with open("/tmp/con_go", "w", encoding="utf-8") as f:
                f.write((game.get("con") or "system") + "\n")
            env = os.environ.copy()
            env["XDG_RUNTIME_DIR"] = "/var/run"
            env["PIPEWIRE_RUNTIME_DIR"] = "/var/run"
            subprocess.run(["sh", "/opt/muos/script/mux/launch.sh"], env=env)
        except Exception:
            pass

        self.gfx.init_sdl()
        self.joy = sdl.SDL_JoystickOpen(0) if sdl.SDL_NumJoysticks() > 0 else None
        self.joy_axes = sdl.SDL_JoystickNumAxes(self.joy) if self.joy else 0
        self.active_app_id = "games"
        self.dirty = True
        self.show_toast(f"Returned from {game['name']}")

    def close_app(self):
        if self.active_app_id is None:
            return
        aid = self.active_app_id
        self.kernel.suspend_app(aid)
        self.active_app_id = None
        col = (27, 161, 226)
        icon = "app"
        for t in self.tiles:
            if t["app_id"] == aid:
                col, icon = tuple(t["color"]), t["icon"]
                break
        self.trans = {
            "mode": "close", "t": 0.0, "dur": 0.24,
            "rect": (0, 0, SCREEN_W, SCREEN_H), "color": col, "icon": icon, "name": "", "app_id": aid,
        }
        self.trigger_entrance()
