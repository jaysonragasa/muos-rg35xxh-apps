#!/usr/bin/env python3
"""Bluetooth Audio Receiver (A2DP Speaker + AVRCP Spotify Control + Live FFT) for Anbernic RG35XX H."""

import ctypes
import json
import os
import signal
import sys
import time

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from bt_core.audio_fft import (
    AudioSpectrumService,
    VolumeController,
    clear_idle_flag,
    read_battery,
    read_brightness,
    set_brightness,
    set_idle_inhibit,
)
from bt_core.avrcp_service import AvrcpMediaService
from bt_core.bt_service import BluetoothService
from bt_core.cover_art import CoverArtService
from bt_core.constants import (
    AMP_PRESETS,
    AUTO_SCREEN_OFF_PRESETS,
    BTN_A,
    BTN_B,
    BTN_F,
    BTN_L1,
    BTN_L2,
    BTN_R1,
    BTN_R2,
    BTN_SELECT,
    BTN_START,
    BTN_VOL_DOWN,
    BTN_VOL_UP,
    BTN_X,
    BTN_Y,
    C_AMBER,
    C_BT_BLUE,
    C_SPOTIFY,
    C_TEXT_SUB,
    IS_IDLE_PATH,
    SPEAKER_PRESETS,
    STATE_PATH,
)
from bt_core.renderer import BtRenderer, SDL_Event, sdl
from bt_core.views import render_devices_drawer, render_main_view, render_pocket_view
from bt_core.visualizers import VisualizerRegistry


class BluetoothReceiverApp:
    def __init__(self):
        self.cfg = self._load_cfg()
        self.gfx = BtRenderer()
        self.joy = sdl.SDL_JoystickOpen(0) if sdl.SDL_NumJoysticks() > 0 else None

        self.amp_idx = int(self.cfg.get("amp_idx", 2)) % len(AMP_PRESETS)  # Default: 1.6x (+4 dB)
        self.screen_off_idx = int(self.cfg.get("screen_off_idx", 1)) % len(AUTO_SCREEN_OFF_PRESETS)  # Default: 1 min
        self.audio_stream_enabled = bool(self.cfg.get("audio_stream_enabled", True))
        self.bt = BluetoothService(alias=self.cfg.get("alias", SPEAKER_PRESETS[0]))
        self.avrcp = AvrcpMediaService()
        self.cover_art = CoverArtService()
        self.audio = AudioSpectrumService(
            amp_gain=AMP_PRESETS[self.amp_idx][0],
            audio_stream_enabled=self.audio_stream_enabled,
        )
        self.vol = VolumeController()
        self.visualizers = VisualizerRegistry.create_all()

        self.vis_idx = int(self.cfg.get("vis_idx", 0)) % len(self.visualizers)
        self.keep_background = bool(self.cfg.get("keep_background", False))

        self.running = True
        self.mode = "main"  # main | devices | pocket
        self.saved_brightness = 75
        self.drawer_sel = 0
        self.dpad_prev = (0, 0)
        self._axis_last: dict[int, int] = {}

        self.smooth_bands = [0.0] * AudioSpectrumService.NUM_BANDS
        self.peak_bands = [0.0] * AudioSpectrumService.NUM_BANDS

        self.toast = ""
        self.toast_until = 0.0
        self._last_bt_toast_ts = 0.0
        self.flash_btn = ""
        self.flash_until = 0.0
        self.battery = read_battery()
        self._last_batt_ts = time.time()
        self.last_input_ts = time.time()
        self._last_inhibit_ts = 0.0

        set_idle_inhibit(True)
        self.bt.start()

    def _load_cfg(self) -> dict:
        try:
            if os.path.isfile(STATE_PATH):
                with open(STATE_PATH, "r", encoding="utf-8") as f:
                    return json.load(f)
        except Exception:
            pass
        return {}

    def _save_cfg(self):
        data = {
            "alias": self.bt.alias,
            "vis_idx": self.vis_idx,
            "amp_idx": self.amp_idx,
            "screen_off_idx": self.screen_off_idx,
            "audio_stream_enabled": self.audio_stream_enabled,
            "keep_background": self.keep_background,
        }
        try:
            tmp = STATE_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            os.replace(tmp, STATE_PATH)
        except OSError:
            pass

    def _show_toast(self, msg: str, dur: float = 2.0):
        self.toast = msg
        self.toast_until = time.time() + dur

    def _flash(self, btn_id: str):
        self.flash_btn = btn_id
        self.flash_until = time.time() + 0.25

    def _enter_pocket(self):
        self.saved_brightness = max(15, read_brightness())
        self.mode = "pocket"
        self.audio.set_fft_paused(True)
        set_brightness(0)

    def _exit_pocket(self):
        self.mode = "main"
        self.last_input_ts = time.time()
        clear_idle_flag()
        set_brightness(self.saved_brightness)
        self.audio.set_fft_paused(False)
        self._show_toast("Screen awake", 1.2)

    def _build_drawer_rows(self, bt_snap: dict) -> list[dict]:
        rows = []
        devs = bt_snap["paired_devices"]
        if devs:
            for d in devs:
                rows.append({"kind": "device", "device": d})
        else:
            rows.append({"kind": "empty"})

        rows.append({
            "kind": "setting",
            "id": "audio_stream",
            "label": "Audio Stream (Speaker vs Controller Only)",
            "value": "ON (Speaker + Remote)" if self.audio_stream_enabled else "OFF (Controller Only)",
            "color": C_SPOTIFY if self.audio_stream_enabled else C_AMBER,
        })
        amp_gain, amp_lbl, amp_db = AMP_PRESETS[self.amp_idx]
        rows.append({
            "kind": "setting",
            "id": "amp",
            "label": "Bluetooth Amp Boost (Preamp)",
            "value": f"{amp_lbl} ({amp_db})",
            "color": C_AMBER if amp_gain >= 2.0 else C_SPOTIFY,
        })
        so_sec, so_lbl = AUTO_SCREEN_OFF_PRESETS[self.screen_off_idx]
        rows.append({
            "kind": "setting",
            "id": "screen_off",
            "label": "Auto Screen Off (Battery Saver)",
            "value": so_lbl,
            "color": C_SPOTIFY if so_sec > 0 else C_TEXT_SUB,
        })
        rows.append({
            "kind": "setting",
            "id": "alias",
            "label": "Speaker Name",
            "value": bt_snap["alias"],
            "color": C_SPOTIFY,
        })
        rows.append({
            "kind": "setting",
            "id": "discoverable",
            "label": "Pairing Mode (Discoverable)",
            "value": "ON" if bt_snap["discoverable"] else "OFF",
            "color": C_BT_BLUE if bt_snap["discoverable"] else C_TEXT_SUB,
        })
        rows.append({
            "kind": "setting",
            "id": "keep_bg",
            "label": "Keep Audio Playing on Exit",
            "value": "ON" if self.keep_background else "OFF",
            "color": C_AMBER if self.keep_background else C_TEXT_SUB,
        })
        return rows

    def _handle_button(self, btn: int, bt_snap: dict):
        if self.mode == "pocket":
            # Allow volume adjustment even in pocket mode; any other key wakes screen
            if btn == BTN_VOL_UP:
                self.vol.step(6)
            elif btn == BTN_VOL_DOWN:
                self.vol.step(-6)
            else:
                self._exit_pocket()
            return

        if btn == BTN_VOL_UP:
            v = self.vol.step(6)
            self._show_toast(f"Volume: {v}%", 1.2)
            return
        if btn == BTN_VOL_DOWN:
            v = self.vol.step(-6)
            self._show_toast(f"Volume: {v}%", 1.2)
            return

        if self.mode == "devices":
            rows = self._build_drawer_rows(bt_snap)
            self.drawer_sel = max(0, min(len(rows) - 1, self.drawer_sel))
            row = rows[self.drawer_sel]
            if btn in (BTN_B, BTN_SELECT):
                self.mode = "main"
            elif btn == BTN_A:
                if row["kind"] == "device":
                    d = row["device"]
                    if d["connected"]:
                        self.bt.disconnect_device(d["mac"], d["name"])
                    else:
                        self.bt.connect_device(d["mac"], d["name"])
                elif row["kind"] == "setting":
                    sid = row["id"]
                    if sid == "audio_stream":
                        self._toggle_audio_stream()
                    elif sid == "amp":
                        self._step_amp(1)
                    elif sid == "screen_off":
                        self.screen_off_idx = (self.screen_off_idx + 1) % len(AUTO_SCREEN_OFF_PRESETS)
                        self._save_cfg()
                        _, so_lbl = AUTO_SCREEN_OFF_PRESETS[self.screen_off_idx]
                        self._show_toast(f"Auto Screen Off: {so_lbl}", 1.6)
                    elif sid == "alias":
                        cur = bt_snap["alias"]
                        idx = SPEAKER_PRESETS.index(cur) if cur in SPEAKER_PRESETS else -1
                        nxt = SPEAKER_PRESETS[(idx + 1) % len(SPEAKER_PRESETS)]
                        self.bt.set_alias(nxt)
                        self._save_cfg()
                    elif sid == "discoverable":
                        self.bt.toggle_discoverable()
                    elif sid == "keep_bg":
                        self.keep_background = not self.keep_background
                        self._save_cfg()
                        self._show_toast(
                            "Background Audio on Exit: ON"
                            if self.keep_background
                            else "Background Audio on Exit: OFF"
                        )
            elif btn == BTN_X and row["kind"] == "device":
                d = row["device"]
                self.bt.remove_device(d["mac"], d["name"])
            return

        # Main Screen Controls
        if btn in (BTN_B, BTN_F):
            self.running = False
        elif btn == BTN_A:
            res = self.avrcp.play_pause()
            self._flash("play")
            if res:
                self._show_toast(res, 1.2)
            elif not bt_snap["connected_mac"]:
                self._show_toast("Connect your phone first!", 1.6)
            else:
                self._show_toast("No active media player reported", 1.6)
        elif btn == BTN_L1:
            self._flash("prev")
            if self.avrcp.prev_track():
                self._show_toast("Previous Track", 1.2)
        elif btn == BTN_R1:
            self._flash("next")
            if self.avrcp.next_track():
                self._show_toast("Next Track", 1.2)
        elif btn == BTN_L2:
            self._step_amp(-1)
        elif btn == BTN_R2:
            self._step_amp(1)
        elif btn == BTN_X:
            self.vis_idx = (self.vis_idx + 1) % len(self.visualizers)
            self._save_cfg()
            self._show_toast(f"Visualizer: {self.visualizers[self.vis_idx].label}", 1.4)
        elif btn == BTN_Y:
            if bt_snap["connected_mac"]:
                self._toggle_audio_stream()
            else:
                self.bt.toggle_discoverable()
        elif btn == BTN_SELECT:
            self.drawer_sel = 0
            self.mode = "devices"
        elif btn == BTN_START:
            self._enter_pocket()

    def _toggle_audio_stream(self):
        self.audio_stream_enabled = not self.audio_stream_enabled
        self.audio.set_audio_stream_enabled(self.audio_stream_enabled)
        self._save_cfg()
        if self.audio_stream_enabled:
            self._show_toast("Audio Stream: ON (Anbernic Speaker)", 2.0)
        else:
            self._show_toast("Controller Only Mode (Audio on Phone)", 2.2)

    def _step_amp(self, delta: int):
        self.amp_idx = (self.amp_idx + delta) % len(AMP_PRESETS)
        gain, lbl, db = AMP_PRESETS[self.amp_idx]
        self.audio.set_amp_gain(gain)
        self._save_cfg()
        self._show_toast(f"Bluetooth Amp Boost: {lbl} ({db})", 1.6)

    def _handle_dpad(self, dx: int, dy: int, bt_snap: dict):
        if self.mode == "pocket":
            self._exit_pocket()
            return
        if self.mode == "devices":
            if dy != 0:
                rows = self._build_drawer_rows(bt_snap)
                self.drawer_sel = (self.drawer_sel + dy) % max(1, len(rows))
            return

        # Main mode D-Pad: Up/Down = Volume (Anbernic speaker or Phone remote), Left/Right = Prev/Next Track
        if dy == -1:
            if not self.audio_stream_enabled and bt_snap["connected_mac"]:
                self.avrcp.volume_up()
                self._show_toast("Phone Volume +", 1.1)
            else:
                v = self.vol.step(5)
                self._show_toast(f"Volume: {v}%", 1.1)
        elif dy == 1:
            if not self.audio_stream_enabled and bt_snap["connected_mac"]:
                self.avrcp.volume_down()
                self._show_toast("Phone Volume -", 1.1)
            else:
                v = self.vol.step(-5)
                self._show_toast(f"Volume: {v}%", 1.1)
        elif dx == -1:
            self._flash("prev")
            if self.avrcp.prev_track():
                self._show_toast("Previous Track", 1.2)
        elif dx == 1:
            self._flash("next")
            if self.avrcp.next_track():
                self._show_toast("Next Track", 1.2)

    def _poll_inputs(self, bt_snap: dict):
        ev = SDL_Event()
        while sdl.SDL_PollEvent(ctypes.byref(ev)):
            etype = int.from_bytes(ev.raw[0:4], "little")
            if etype == 0x100:  # SDL_QUIT
                self.running = False
            elif etype == 0x603:  # SDL_JOYBUTTONDOWN
                btn = int(ev.raw[12])
                if btn not in (BTN_VOL_UP, BTN_VOL_DOWN):
                    self.last_input_ts = time.time()
                self._handle_button(btn, bt_snap)
            elif etype == 0x600:  # SDL_JOYAXISMOTION (wake screen on intentional stick push)
                axis = int(ev.raw[12])
                val = int.from_bytes(ev.raw[16:18], "little", signed=True)
                prev = self._axis_last.get(axis)
                self._axis_last[axis] = val
                if prev is not None and abs(val - prev) > 12000:
                    self.last_input_ts = time.time()
                    if self.mode == "pocket":
                        self._exit_pocket()

        if self.joy:
            hat = sdl.SDL_JoystickGetHat(self.joy, 0)
            dx = -1 if (hat & 8) else (1 if (hat & 2) else 0)
            dy = -1 if (hat & 1) else (1 if (hat & 4) else 0)
            cur = (dx, dy)
            if cur != (0, 0) and cur != self.dpad_prev:
                self.last_input_ts = time.time()
                self._handle_dpad(dx, dy, bt_snap)
            self.dpad_prev = cur

    def _update_spectrum_smoothing(self, raw_bands: list[float], dt: float):
        decay = dt * 2.2
        pk_decay = dt * 0.72
        for i, target in enumerate(raw_bands):
            cur = self.smooth_bands[i]
            if target > cur:
                cur += (target - cur) * 0.58
            else:
                cur = max(0.0, cur - decay)
            self.smooth_bands[i] = cur
            if cur >= self.peak_bands[i]:
                self.peak_bands[i] = cur
            else:
                self.peak_bands[i] = max(cur, self.peak_bands[i] - pk_decay)

    def run(self):
        def _stop(_sig, _frame):
            self.running = False

        def _sig_alttab(_sig, _frame):
            self._bg_yield = True
            self.running = False

        self._bg_yield = False
        self._last_now_ts = 0.0
        signal.signal(signal.SIGTERM, _stop)
        signal.signal(signal.SIGINT, _stop)
        if hasattr(signal, "SIGUSR1"):
            signal.signal(signal.SIGUSR1, _sig_alttab)

        t0 = time.time()
        last_t = t0

        try:
            while self.running:
                now = time.time()
                dt = max(0.005, min(0.08, now - last_t))
                last_t = now

                bt_snap = self.bt.snapshot()
                if bt_snap["last_toast_ts"] > self._last_bt_toast_ts and bt_snap["last_toast"]:
                    self._last_bt_toast_ts = bt_snap["last_toast_ts"]
                    self._show_toast(bt_snap["last_toast"], 2.2)

                self._poll_inputs(bt_snap)
                if not self.running:
                    break

                if now - self._last_batt_ts > 15.0:
                    self.battery = read_battery()
                    self._last_batt_ts = now
                if now - self._last_inhibit_ts > 1.5:
                    # Keep muOS idle_inhibit=1 so muhotkey never mutes audio or sleeps mid-song!
                    set_idle_inhibit(True)
                    if self.mode == "pocket" and os.path.exists(IS_IDLE_PATH):
                        clear_idle_flag()
                        set_brightness(0)
                    self._last_inhibit_ts = now
                self.vol.refresh()

                # Battery-saving Auto Screen-Off (Pocket Mode): screen OFF, audio keeps playing!
                if self.mode == "main" and bt_snap["phase"] == "ready":
                    so_sec = AUTO_SCREEN_OFF_PRESETS[self.screen_off_idx][0]
                    if so_sec > 0 and (now - self.last_input_ts) >= so_sec:
                        self._enter_pocket()

                media_snap = self.avrcp.snapshot()
                if now - self._last_now_ts > 1.2:
                    self._last_now_ts = now
                    self._publish_alttab_status(bt_snap, media_snap)
                cover_path = self.cover_art.get_cover_path(
                    media_snap["title"], media_snap["artist"], media_snap["album"]
                ) if bt_snap["connected_mac"] and media_snap["title"] else None
                raw_bands, wave, rms, live_audio, audio_linked = self.audio.snapshot()
                self._update_spectrum_smoothing(raw_bands, dt)

                amp_gain, amp_lbl, _ = AMP_PRESETS[self.amp_idx]
                ui_state = {
                    "volume": self.vol.volume,
                    "muted": self.vol.muted,
                    "amp_gain": amp_gain,
                    "amp_label": amp_lbl,
                    "battery": self.battery,
                    "toast": self.toast,
                    "toast_until": self.toast_until,
                    "flash_btn": self.flash_btn,
                    "flash_until": self.flash_until,
                    "audio_linked": audio_linked,
                    "audio_stream": self.audio_stream_enabled,
                    "cover_path": cover_path,
                    "drawer_rows": self._build_drawer_rows(bt_snap) if self.mode == "devices" else [],
                    "drawer_sel": self.drawer_sel,
                }

                if self.mode == "pocket":
                    render_pocket_view(self.gfx, bt_snap, media_snap, self.vol.volume, self.battery)
                    target_dt = 0.50  # 2 FPS in screen-off Pocket Mode for maximum battery life
                elif self.mode == "devices":
                    render_devices_drawer(self.gfx, ui_state, bt_snap)
                    target_dt = 0.033  # 30 FPS
                else:
                    vis = self.visualizers[self.vis_idx]
                    render_main_view(
                        self.gfx, ui_state, bt_snap, media_snap, vis,
                        self.smooth_bands, self.peak_bands, wave, rms, live_audio, now - t0,
                    )
                    target_dt = 0.030  # ~33 FPS smooth & cool on Mali-G31

                elapsed = time.time() - now
                if elapsed < target_dt:
                    time.sleep(target_dt - elapsed)
        finally:
            keep_bg = bool(self.keep_background or getattr(self, "_bg_yield", False))
            if keep_bg:
                self._capture_alttab_thumb()
            else:
                try:
                    if os.path.isfile("/tmp/bt_audio_now.json"):
                        os.remove("/tmp/bt_audio_now.json")
                except OSError:
                    pass
            # Flush all 3 Mali-G31 KMSDRM swapchain buffers to black before releasing DRM master!
            if self.gfx and self.gfx.rend:
                sdl.SDL_SetRenderDrawBlendMode(self.gfx.rend, 0)
                sdl.SDL_SetRenderDrawColor(self.gfx.rend, 0, 0, 0, 255)
                for _ in range(3):
                    sdl.SDL_RenderClear(self.gfx.rend)
                    sdl.SDL_RenderPresent(self.gfx.rend)
            if self.mode == "pocket":
                set_brightness(self.saved_brightness)
            set_idle_inhibit(False)
            if not keep_bg:
                self.vol.clamp_safe()
            self._save_cfg()
            self.audio.shutdown()
            self.cover_art.shutdown()
            self.avrcp.shutdown()
            self.bt.shutdown(keep_background=keep_bg)
            if self.joy:
                sdl.SDL_JoystickClose(self.joy)
            self.gfx.shutdown()

    def _publish_alttab_status(self, bt_snap: dict, media_snap: dict):
        try:
            payload = {
                "connected": bool(bt_snap.get("connected_mac")),
                "device": bt_snap.get("connected_name", ""),
                "title": media_snap.get("title", ""),
                "artist": media_snap.get("artist", ""),
                "status": media_snap.get("status", ""),
                "player_path": getattr(self.avrcp, "player_path", "") or "",
                "speaker_on": bool(self.audio_stream_enabled),
                "ts": time.time(),
            }
            tmp = "/tmp/bt_audio_now.json.tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(payload, f)
            os.replace(tmp, "/tmp/bt_audio_now.json")
        except Exception:
            pass

    def _capture_alttab_thumb(self):
        try:
            os.makedirs("/tmp/alttab", exist_ok=True)
            thumb = "/tmp/alttab/thumb_bt_audio.bmp"
            SDL_PIXELFORMAT_RGB24 = 0x17101803
            sdl.SDL_CreateRGBSurfaceWithFormat.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint32]
            sdl.SDL_CreateRGBSurfaceWithFormat.restype = ctypes.c_void_p
            sdl.SDL_RenderReadPixels.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_int]
            sdl.SDL_RenderReadPixels.restype = ctypes.c_int
            sdl.SDL_RWFromFile.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
            sdl.SDL_RWFromFile.restype = ctypes.c_void_p
            sdl.SDL_SaveBMP_RW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int]
            sdl.SDL_SaveBMP_RW.restype = ctypes.c_int
            class _SH(ctypes.Structure):
                _fields_ = [("flags", ctypes.c_uint32), ("format", ctypes.c_void_p), ("w", ctypes.c_int), ("h", ctypes.c_int), ("pitch", ctypes.c_int), ("pixels", ctypes.c_void_p)]
            surf = sdl.SDL_CreateRGBSurfaceWithFormat(0, 640, 480, 24, SDL_PIXELFORMAT_RGB24)
            if surf:
                sh = ctypes.cast(surf, ctypes.POINTER(_SH)).contents
                if sdl.SDL_RenderReadPixels(self.gfx.rend, None, SDL_PIXELFORMAT_RGB24, sh.pixels, sh.pitch) == 0:
                    tmp = thumb + ".tmp"
                    rw = sdl.SDL_RWFromFile(tmp.encode("utf-8"), b"wb")
                    if rw and sdl.SDL_SaveBMP_RW(surf, rw, 1) == 0:
                        os.replace(tmp, thumb)
                sdl.SDL_FreeSurface(surf)
        except Exception:
            pass


def main():
    BluetoothReceiverApp().run()


if __name__ == "__main__":
    main()
