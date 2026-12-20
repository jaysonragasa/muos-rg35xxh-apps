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

    def _launch_external_muos_app(self, app_info: dict):
        """Hand off exclusive SDL framebuffer to external Anbernic muOS app, with seamless ALT+TAB routing!"""
        self.save_state()
        if self.joy:
            sdl.SDL_JoystickClose(self.joy)
            self.joy = None
        self.gfx.shutdown_sdl()

        env = os.environ.copy()
        env["XDG_RUNTIME_DIR"] = "/var/run"
        env["PIPEWIRE_RUNTIME_DIR"] = "/var/run"

        cur_folder = app_info["folder"]
        cur_launcher = app_info["launcher"]
        cur_name = app_info["name"]
        switcher_py = "/mnt/mmc/MUOS/application/Task Switcher/switcher_ui.py"

        while True:
            try:
                subprocess.run(["sh", cur_launcher], cwd=cur_folder, env=env)
            except Exception:
                break

            # If ALT+TAB Task Switcher was triggered (or exited with a switch target), route cleanly!
            has_trig = os.path.isfile("/tmp/alttab/trigger") and os.path.isfile(switcher_py)
            if has_trig:
                try:
                    subprocess.run(["python3", switcher_py], cwd=os.path.dirname(switcher_py), env=env)
                except Exception:
                    break
            if has_trig or os.path.isfile("/tmp/alttab/next_act"):
                next_act = ""
                next_app = ""
                try:
                    if os.path.isfile("/tmp/alttab/next_act"):
                        next_act = open("/tmp/alttab/next_act", "r", encoding="utf-8").read().strip()
                        os.remove("/tmp/alttab/next_act")
                    if os.path.isfile("/tmp/alttab/next_app"):
                        next_app = open("/tmp/alttab/next_app", "r", encoding="utf-8").read().strip()
                        os.remove("/tmp/alttab/next_app")
                except OSError:
                    pass

                if next_act == "app" and next_app:
                    if os.path.basename(next_app) == "MuOS Live Tiles":
                        cur_name = "Task Switcher"
                        break
                    nxt_launch = os.path.join(next_app, "mux_launch.sh")
                    if os.path.isfile(nxt_launch):
                        cur_folder = next_app
                        cur_launcher = nxt_launch
                        cur_name = os.path.basename(next_app)
                        continue
                elif next_act in ("launcher", "explore", "config", "appmenu"):
                    # Hand off directly to muOS frontend router!
                    self.request_muos_action(next_act)
                    return
            break

        self.gfx.init_sdl()
        self.joy = sdl.SDL_JoystickOpen(0) if sdl.SDL_NumJoysticks() > 0 else None
        self.joy_axes = sdl.SDL_JoystickNumAxes(self.joy) if self.joy else 0
        self.active_app_id = None
        self.trigger_entrance()
        self.show_toast(f"Returned from {cur_name}")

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
