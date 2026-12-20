#!/usr/bin/env python3
"""Atomic JSON state persistence, task MRU list, config, and IPC handoff files."""

import json
import os
import re
import time

from switcher_core.constants import (
    CONFIG_PATH,
    CURRENT_APP_PATH,
    DAEMON_ENABLED_FLAG,
    HOTKEY_PRESETS,
    KNOWN_APPS,
    NEXT_ACT_PATH,
    NEXT_APP_PATH,
    RUNTIME_DIR,
    TASKS_PATH,
    TRIGGER_PATH,
)

DEFAULT_CONFIG = {
    "daemon_enabled": True,
    "hotkey_preset": "menu_r1",
    "media_hotkey_enabled": True,
    "protect_retroarch": True,
}


def ensure_runtime_dir():
    try:
        os.makedirs(RUNTIME_DIR, exist_ok=True)
    except OSError:
        pass


def slugify_app(name: str) -> str:
    meta = KNOWN_APPS.get(name)
    if meta:
        return meta["slug"]
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "app"


def thumb_path_for(name: str) -> str:
    ensure_runtime_dir()
    return os.path.join(RUNTIME_DIR, f"thumb_{slugify_app(name)}.bmp")


def _read_json(path: str, default):
    try:
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return default


def _write_json(path: str, data):
    try:
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, path)
    except OSError:
        pass


class SwitcherStateStore:
    """Single-responsibility store for Task Switcher config, MRU task list & router handoff."""

    def load_config(self) -> dict:
        cfg = dict(DEFAULT_CONFIG)
        saved = _read_json(CONFIG_PATH, {})
        if isinstance(saved, dict):
            cfg.update(saved)
        # Keep daemon.enabled flag file in sync with config
        if os.path.isfile(DAEMON_ENABLED_FLAG):
            cfg["daemon_enabled"] = True
        return cfg

    def save_config(self, cfg: dict):
        merged = dict(DEFAULT_CONFIG)
        merged.update(cfg)
        _write_json(CONFIG_PATH, merged)
        try:
            if merged.get("daemon_enabled", True):
                with open(DAEMON_ENABLED_FLAG, "w", encoding="utf-8") as f:
                    f.write("1\n")
            elif os.path.isfile(DAEMON_ENABLED_FLAG):
                os.remove(DAEMON_ENABLED_FLAG)
        except OSError:
            pass

    def get_hotkey_combo(self, cfg: dict | None = None) -> tuple[str, str, tuple[int, ...]]:
        c = cfg if cfg is not None else self.load_config()
        pid = c.get("hotkey_preset", "menu_r1")
        for preset in HOTKEY_PRESETS:
            if preset[0] == pid:
                return preset
        return HOTKEY_PRESETS[0]

    def load_tasks(self) -> list[dict]:
        data = _read_json(TASKS_PATH, [])
        return data if isinstance(data, list) else []

    def save_tasks(self, tasks: list[dict]):
        ensure_runtime_dir()
        _write_json(TASKS_PATH, tasks[:16])

    def record_task(
        self,
        task_id: str,
        name: str,
        kind: str = "app",
        folder: str = "",
        act: str = "app",
        subtitle: str = "",
        bg_active: bool = False,
        promote_front: bool = True,
    ) -> dict:
        """Insert or update an app in the MRU task list."""
        tasks = self.load_tasks()
        existing = None
        rest = []
        for t in tasks:
            if t.get("id") == task_id:
                existing = t
            else:
                rest.append(t)

        now = time.time()
        meta = KNOWN_APPS.get(name, {})
        entry = dict(existing) if existing else {}
        entry.update({
            "id": task_id,
            "name": name,
            "kind": kind,
            "folder": folder or entry.get("folder", ""),
            "act": act,
            "color": list(meta.get("color", entry.get("color", [56, 130, 210]))),
            "badge": meta.get("badge", entry.get("badge", "APP")),
            "subtitle": subtitle or entry.get("subtitle", ""),
            "bg_active": bool(bg_active or entry.get("bg_active", False)),
            "last_seen": now,
            "thumb": thumb_path_for(name) if kind == "app" else "",
        })
        if promote_front:
            tasks = [entry] + rest
        else:
            tasks = rest + [entry]
        self.save_tasks(tasks)
        return entry

    def remove_task(self, task_id: str):
        tasks = [t for t in self.load_tasks() if t.get("id") != task_id]
        self.save_tasks(tasks)

    def set_current_app(self, info: dict):
        ensure_runtime_dir()
        info = dict(info)
        info["ts"] = time.time()
        _write_json(CURRENT_APP_PATH, info)

    def get_current_app(self) -> dict:
        d = _read_json(CURRENT_APP_PATH, {})
        return d if isinstance(d, dict) else {}

    def write_trigger(self, source_info: dict):
        ensure_runtime_dir()
        _write_json(TRIGGER_PATH, {
            "source": source_info,
            "ts": time.time(),
        })

    def consume_trigger(self) -> dict | None:
        if not os.path.isfile(TRIGGER_PATH):
            return None
        data = _read_json(TRIGGER_PATH, {})
        try:
            os.remove(TRIGGER_PATH)
        except OSError:
            pass
        return data

    def write_route_target(self, act: str, app_folder: str = ""):
        """Write target destination for frontend.sh or Win8 launcher to switch straight into."""
        ensure_runtime_dir()
        try:
            with open(NEXT_ACT_PATH + ".tmp", "w", encoding="utf-8") as f:
                f.write(act.strip() + "\n")
            os.replace(NEXT_ACT_PATH + ".tmp", NEXT_ACT_PATH)
            if app_folder:
                with open(NEXT_APP_PATH + ".tmp", "w", encoding="utf-8") as f:
                    f.write(app_folder.strip() + "\n")
                os.replace(NEXT_APP_PATH + ".tmp", NEXT_APP_PATH)
            elif os.path.isfile(NEXT_APP_PATH):
                os.remove(NEXT_APP_PATH)
        except OSError:
            pass

    def clear_route_target(self):
        for p in (NEXT_ACT_PATH, NEXT_APP_PATH):
            try:
                if os.path.isfile(p):
                    os.remove(p)
            except OSError:
                pass
