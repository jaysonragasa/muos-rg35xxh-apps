#!/usr/bin/env python3
"""BlueZ D-Bus AVRCP MediaPlayer1, MediaTransport1, and Battery1 metadata/control service."""

import re
import subprocess
import threading
import time

from bt_core.constants import CODEC_NAMES

# Regex helpers for parsing gdbus GVariant output cleanly without python-dbus/pygobject
_OBJ_SPLIT_RE = re.compile(r"objectpath '(/org/bluez/[^']+)'")
_STR_FIELD_RE = lambda k: re.compile(rf"'{re.escape(k)}':\s*<'([^']*)'>")
_UINT_FIELD_RE = lambda k: re.compile(rf"'{re.escape(k)}':\s*<(?:uint32|uint16|byte|int32)\s+(\d+)>")
_BOOL_FIELD_RE = lambda k: re.compile(rf"'{re.escape(k)}':\s*<(true|false)>")

_RE_TITLE    = _STR_FIELD_RE("Title")
_RE_ARTIST   = _STR_FIELD_RE("Artist")
_RE_ALBUM    = _STR_FIELD_RE("Album")
_RE_STATUS   = _STR_FIELD_RE("Status")
_RE_STATE    = _STR_FIELD_RE("State")
_RE_NAME     = _STR_FIELD_RE("Name")
_RE_POS      = _UINT_FIELD_RE("Position")
_RE_DUR      = _UINT_FIELD_RE("Duration")
_RE_CODEC    = _UINT_FIELD_RE("Codec")
_RE_BATT     = _UINT_FIELD_RE("Percentage")
_RE_CONN     = _BOOL_FIELD_RE("Connected")


def _unescape_gvariant(s: str) -> str:
    return s.replace("\\'", "'").replace("\\\\", "\\").strip()


class AvrcpMediaService:
    """Polls BlueZ D-Bus for Spotify/phone track info, codec, battery, and sends AVRCP commands."""

    def __init__(self):
        self.lock = threading.Lock()
        self.running = True

        self.player_path = ""
        self.control_path = ""
        self.status = "stopped"  # playing | paused | stopped
        self.title = ""
        self.artist = ""
        self.album = ""
        self.duration_ms = 0
        self.position_ms = 0
        self._pos_updated_at = 0.0

        self.transport_state = "idle"  # active | idle | pending
        self.codec = "SBC"
        self.phone_battery = -1
        self.device_name = ""

        self._thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._thread.start()

    def _poll_loop(self):
        while self.running:
            self._poll_once()
            for _ in range(10):
                if not self.running:
                    return
                time.sleep(0.1)

    def _poll_once(self):
        try:
            p = subprocess.run(
                [
                    "gdbus", "call", "--system",
                    "--dest", "org.bluez",
                    "--object-path", "/",
                    "--method", "org.freedesktop.DBus.ObjectManager.GetManagedObjects",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=2.5,
                text=True,
                errors="ignore",
            )
            if p.returncode != 0 or not p.stdout:
                return
            blob = p.stdout
        except Exception:
            return

        # Split managed objects by objectpath '/org/bluez/...'
        matches = list(_OBJ_SPLIT_RE.finditer(blob))
        player_path = ""
        control_path = ""
        status = "stopped"
        title = ""
        artist = ""
        album = ""
        dur_ms = 0
        pos_ms = 0
        t_state = "idle"
        codec_name = "SBC"
        phone_batt = -1
        dev_name = ""

        for i, m in enumerate(matches):
            path = m.group(1)
            start = m.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(blob)
            chunk = blob[start:end]

            if "'org.bluez.Device1'" in chunk:
                mc = _RE_CONN.search(chunk)
                if mc and mc.group(1) == "true":
                    mn = _RE_NAME.search(chunk)
                    if mn and not dev_name:
                        dev_name = _unescape_gvariant(mn.group(1))
                    if "'org.bluez.Battery1'" in chunk:
                        mb = _RE_BATT.search(chunk)
                        if mb:
                            phone_batt = int(mb.group(1))
                    if "'org.bluez.MediaControl1'" in chunk and not control_path:
                        control_path = path

            if "'org.bluez.MediaPlayer1'" in chunk:
                player_path = path
                ms = _RE_STATUS.search(chunk)
                if ms:
                    status = ms.group(1).lower()
                mt = _RE_TITLE.search(chunk)
                if mt:
                    title = _unescape_gvariant(mt.group(1))
                ma = _RE_ARTIST.search(chunk)
                if ma:
                    artist = _unescape_gvariant(ma.group(1))
                mal = _RE_ALBUM.search(chunk)
                if mal:
                    album = _unescape_gvariant(mal.group(1))
                md = _RE_DUR.search(chunk)
                if md:
                    dur_ms = int(md.group(1))
                mp = _RE_POS.search(chunk)
                if mp:
                    pos_ms = int(mp.group(1))

            if "'org.bluez.MediaTransport1'" in chunk:
                mst = _RE_STATE.search(chunk)
                if mst:
                    st = mst.group(1).lower()
                    if st == "active" or t_state != "active":
                        t_state = st
                mc = _RE_CODEC.search(chunk)
                if mc:
                    codec_name = CODEC_NAMES.get(int(mc.group(1)), f"Codec {mc.group(1)}")

        now = time.time()
        with self.lock:
            self.player_path = player_path
            self.control_path = control_path
            self.status = status
            self.title = title
            self.artist = artist
            self.album = album
            self.duration_ms = dur_ms
            self.position_ms = pos_ms
            self._pos_updated_at = now
            self.transport_state = t_state
            self.codec = codec_name
            self.phone_battery = phone_batt
            self.device_name = dev_name

    def _call_player(self, method: str) -> bool:
        with self.lock:
            pp = self.player_path
            cp = self.control_path
        if pp:
            dest_path, iface = pp, "org.bluez.MediaPlayer1"
        elif cp:
            dest_path, iface = cp, "org.bluez.MediaControl1"
        else:
            return False
        try:
            subprocess.Popen(
                [
                    "gdbus", "call", "--system",
                    "--dest", "org.bluez",
                    "--object-path", dest_path,
                    "--method", f"{iface}.{method}",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True
        except Exception:
            return False

    def _call_control(self, method: str) -> bool:
        with self.lock:
            cp = self.control_path
        if not cp:
            return False
        try:
            subprocess.Popen(
                [
                    "gdbus", "call", "--system",
                    "--dest", "org.bluez",
                    "--object-path", cp,
                    "--method", f"org.bluez.MediaControl1.{method}",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True
        except Exception:
            return False

    def play_pause(self) -> str | None:
        with self.lock:
            st = self.status
            has_ctrl = bool(self.player_path or self.control_path)
        if not has_ctrl:
            return None
        if st == "playing":
            self._call_player("Pause")
            with self.lock:
                self.status = "paused"
            return "Paused"
        else:
            self._call_player("Play")
            with self.lock:
                self.status = "playing"
                self._pos_updated_at = time.time()
            return "Playing"

    def next_track(self) -> bool:
        return self._call_player("Next")

    def prev_track(self) -> bool:
        return self._call_player("Previous")

    def volume_up(self) -> bool:
        return self._call_control("VolumeUp")

    def volume_down(self) -> bool:
        return self._call_control("VolumeDown")

    def snapshot(self) -> dict:
        now = time.time()
        with self.lock:
            pos = self.position_ms
            if self.status == "playing" and self._pos_updated_at > 0 and self.duration_ms > 0:
                pos = min(self.duration_ms, pos + int((now - self._pos_updated_at) * 1000))
            return {
                "has_player": bool(self.player_path or self.control_path),
                "status": self.status,
                "title": self.title,
                "artist": self.artist,
                "album": self.album,
                "duration_ms": self.duration_ms,
                "position_ms": pos,
                "transport_state": self.transport_state,
                "codec": self.codec,
                "phone_battery": self.phone_battery,
                "device_name": self.device_name,
            }

    def shutdown(self):
        self.running = False
