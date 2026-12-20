#!/usr/bin/env python3
"""Open/Closed Live Background Audio Probe Registry & Installed muOS App Discovery."""

from abc import ABC, abstractmethod
import json
import os
import socket
import subprocess

from switcher_core.constants import (
    APPS_ROOT,
    BT_AUDIO_NOW,
    EARTH_RADIO_BG_FLAG,
    EARTH_RADIO_NOW,
    EARTH_RADIO_SOCK,
    KNOWN_APPS,
    PH_RADIO_BG_FLAG,
    PH_RADIO_NOW,
    PH_RADIO_SOCK,
    SYSTEM_DESTINATIONS,
)


def _mpv_ipc_query(sock_path: str, command: list, timeout: float = 0.25):
    """Send a single JSON-IPC command to a running mpv socket and return its 'data' field."""
    if not os.path.exists(sock_path):
        return None
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(timeout)
        s.connect(sock_path)
        payload = json.dumps({"command": command, "request_id": 77}) + "\n"
        s.sendall(payload.encode("utf-8"))
        buf = b""
        while b"\n" not in buf:
            chunk = s.recv(4096)
            if not chunk:
                break
            buf += chunk
        s.close()
        for line in buf.split(b"\n"):
            if not line.strip():
                continue
            msg = json.loads(line.decode("utf-8", "ignore"))
            if msg.get("request_id") == 77:
                return msg.get("data") if msg.get("error") == "success" else None
    except Exception:
        return None
    return None


def _mpv_ipc_send(sock_path: str, command: list, timeout: float = 0.25) -> bool:
    if not os.path.exists(sock_path):
        return False
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(timeout)
        s.connect(sock_path)
        s.sendall((json.dumps({"command": command}) + "\n").encode("utf-8"))
        s.close()
        return True
    except Exception:
        return False


def _read_json_safe(path: str) -> dict:
    try:
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
    except Exception:
        pass
    return {}


class BaseAudioProbe(ABC):
    """Small ISP contract for inspecting and controlling background audio apps."""

    probe_id: str = ""
    app_name: str = ""

    @abstractmethod
    def status(self) -> dict | None:
        """Return {'playing': bool, 'paused': bool, 'title': str, 'detail': str} or None if inactive."""

    @abstractmethod
    def toggle_pause(self) -> bool:
        """Toggle play/pause on the live background stream."""

    @abstractmethod
    def stop_background(self) -> bool:
        """Cleanly terminate the background audio stream."""


class LiveAudioProbeRegistry:
    """Declarative OCP registry for background audio probes."""

    _probes: dict[str, BaseAudioProbe] = {}

    @classmethod
    def register(cls, probe_cls: type[BaseAudioProbe]):
        inst = probe_cls()
        cls._probes[inst.probe_id] = inst
        return probe_cls

    @classmethod
    def get(cls, probe_id: str) -> BaseAudioProbe | None:
        return cls._probes.get(probe_id)

    @classmethod
    def active_streams(cls) -> list[tuple[BaseAudioProbe, dict]]:
        out = []
        for probe in cls._probes.values():
            st = probe.status()
            if st is not None:
                out.append((probe, st))
        return out


class _MpvRadioProbe(BaseAudioProbe):
    sock_path: str = ""
    now_path: str = ""
    bg_flag: str = ""

    def status(self) -> dict | None:
        if not os.path.exists(self.sock_path):
            return None
        idle = _mpv_ipc_query(self.sock_path, ["get_property", "core-idle"])
        paused = _mpv_ipc_query(self.sock_path, ["get_property", "pause"])
        if idle is None and paused is None:
            return None
        now_info = _read_json_safe(self.now_path)
        title = (now_info.get("station_name") or self.app_name).strip()
        icy = _mpv_ipc_query(self.sock_path, ["get_property", "media-title"])
        detail = (now_info.get("icy_title") or "").strip()
        if isinstance(icy, str) and icy.strip() and not icy.lower().startswith("http"):
            detail = icy.strip()
        is_paused = bool(paused)
        is_playing = (idle is False) and not is_paused
        if not is_playing and not is_paused and not now_info.get("station_name"):
            return None
        return {
            "playing": is_playing,
            "paused": is_paused,
            "title": title,
            "detail": detail or now_info.get("freq", "") or ("Paused" if is_paused else "Live Stream"),
        }

    def toggle_pause(self) -> bool:
        return _mpv_ipc_send(self.sock_path, ["cycle", "pause"])

    def stop_background(self) -> bool:
        ok = _mpv_ipc_send(self.sock_path, ["quit"])
        for p in (self.bg_flag, self.now_path, self.sock_path):
            try:
                if os.path.exists(p):
                    os.unlink(p)
            except OSError:
                pass
        return ok


@LiveAudioProbeRegistry.register
class PHRadioAudioProbe(_MpvRadioProbe):
    probe_id = "ph_radio"
    app_name = "PH Radio"
    sock_path = PH_RADIO_SOCK
    now_path = PH_RADIO_NOW
    bg_flag = PH_RADIO_BG_FLAG


@LiveAudioProbeRegistry.register
class EarthRadioAudioProbe(_MpvRadioProbe):
    probe_id = "earth_radio"
    app_name = "Earth Radio"
    sock_path = EARTH_RADIO_SOCK
    now_path = EARTH_RADIO_NOW
    bg_flag = EARTH_RADIO_BG_FLAG


@LiveAudioProbeRegistry.register
class BluetoothAudioProbe(BaseAudioProbe):
    probe_id = "bt_audio"
    app_name = "Bluetooth Audio Receiver"

    def status(self) -> dict | None:
        info = _read_json_safe(BT_AUDIO_NOW)
        if not info or not info.get("connected"):
            return None
        # Verify bluetoothd is still alive
        try:
            r = subprocess.run(["pgrep", "-x", "bluetoothd"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1.0)
            if r.returncode != 0:
                return None
        except Exception:
            return None
        st = (info.get("status") or "").lower()
        title = info.get("title") or info.get("device") or "Bluetooth Audio"
        detail = info.get("artist") or ("Controller Mode" if not info.get("speaker_on", True) else "A2DP Speaker")
        return {
            "playing": st == "playing",
            "paused": st != "playing",
            "title": str(title),
            "detail": str(detail),
        }

    def _avrcp_cmd(self, method: str) -> bool:
        info = _read_json_safe(BT_AUDIO_NOW)
        player_path = info.get("player_path")
        if not player_path:
            return False
        try:
            r = subprocess.run(
                [
                    "gdbus", "call", "--system",
                    "--dest", "org.bluez",
                    "--object-path", player_path,
                    "--method", f"org.bluez.MediaPlayer1.{method}",
                ],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1.5,
            )
            return r.returncode == 0
        except Exception:
            return False

    def toggle_pause(self) -> bool:
        st = self.status()
        if not st:
            return False
        return self._avrcp_cmd("Pause" if st["playing"] else "Play")

    def stop_background(self) -> bool:
        self._avrcp_cmd("Pause")
        try:
            if os.path.isfile(BT_AUDIO_NOW):
                os.remove(BT_AUDIO_NOW)
        except OSError:
            pass
        return True


def discover_installed_apps(apps_root: str = APPS_ROOT) -> list[dict]:
    """Scan muOS Applications directory and return clean sorted app descriptors."""
    found = []
    if os.path.isdir(apps_root):
        for entry in sorted(os.listdir(apps_root), key=lambda s: s.lower()):
            if entry == "Task Switcher":
                continue
            folder = os.path.join(apps_root, entry)
            launcher = os.path.join(folder, "mux_launch.sh")
            if not (os.path.isdir(folder) and os.path.isfile(launcher)):
                continue
            meta = KNOWN_APPS.get(entry, {})
            found.append({
                "id": f"app::{entry}",
                "name": entry,
                "kind": "app",
                "folder": folder,
                "act": "app",
                "color": list(meta.get("color", [56, 130, 210])),
                "badge": meta.get("badge", "APP"),
                "subtitle": "muOS Application",
                "audio_probe": meta.get("audio_probe", ""),
            })
    return found


def build_switcher_cards(store) -> tuple[list[dict], list[tuple[BaseAudioProbe, dict]]]:
    """
    Build the ordered ALT+TAB card deck:
      1. Live MRU tasks (with live background audio status attached)
      2. Any active background audio app not yet in MRU (promoted with LIVE badge!)
      3. MustardOS Home card (always available so you can jump back to stock menu anytime)
    """
    active_audio = LiveAudioProbeRegistry.active_streams()
    audio_by_app = {probe.app_name: (probe, st) for probe, st in active_audio}

    raw_tasks = store.load_tasks()
    installed = {a["name"]: a for a in discover_installed_apps()}

    cards = []
    seen_ids = set()

    for t in raw_tasks:
        tid = t.get("id", "")
        name = t.get("name", "")
        if not tid or tid in seen_ids or name == "Task Switcher":
            continue
        # Verify app folder still exists for regular apps
        if t.get("kind") == "app":
            folder = t.get("folder") or (installed.get(name, {}).get("folder", ""))
            if folder and not os.path.isdir(folder):
                continue
            t["folder"] = folder
        card = dict(t)
        if name in audio_by_app:
            probe, ast = audio_by_app[name]
            card["audio_live"] = ast
            card["audio_probe"] = probe.probe_id
            card["bg_active"] = True
        cards.append(card)
        seen_ids.add(tid)

    # Ensure any currently-playing background audio app is always in the deck!
    for app_name, (probe, ast) in audio_by_app.items():
        tid = f"app::{app_name}"
        if tid in seen_ids:
            continue
        meta = KNOWN_APPS.get(app_name, {})
        folder = installed.get(app_name, {}).get("folder", os.path.join(APPS_ROOT, app_name))
        cards.insert(0, {
            "id": tid,
            "name": app_name,
            "kind": "app",
            "folder": folder,
            "act": "app",
            "color": list(meta.get("color", [37, 99, 235])),
            "badge": meta.get("badge", "AUDIO"),
            "subtitle": ast.get("title", ""),
            "bg_active": True,
            "audio_live": ast,
            "audio_probe": probe.probe_id,
        })
        seen_ids.add(tid)

    # Always make sure MustardOS Home is present in the deck
    home_dest = SYSTEM_DESTINATIONS[0]
    if home_dest["id"] not in seen_ids:
        cards.append(dict(home_dest))
        seen_ids.add(home_dest["id"])

    return cards, active_audio
