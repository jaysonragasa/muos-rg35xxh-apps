#!/usr/bin/env python3
"""Real-time PipeWire FFT spectrum capture, volume/routing watchdog, and muOS hardware helpers."""

import ctypes
import json
import math
import os
import re
import struct
import subprocess
import threading
import time

from bt_core.constants import (
    BATTERY_PATH,
    BRIGHT_CONF,
    BRIGHT_SCRIPT,
    IDLE_INHIBIT_PATH,
    IS_IDLE_PATH,
)

UUID_A2DP_SOURCE = "0000110a-0000-1000-8000-00805f9b34fb"
UUID_AVRCP_TARGET = "0000110c-0000-1000-8000-00805f9b34fb"
_DEV_PATH_RE = re.compile(r"objectpath '(/org/bluez/hci\d+/dev_[0-9A-F_]+)'")
_CONN_TRUE_RE = re.compile(r"'Connected':\s*<true>")


def _pw_env() -> dict:
    env = os.environ.copy()
    env["XDG_RUNTIME_DIR"] = "/var/run"
    env["PIPEWIRE_RUNTIME_DIR"] = "/var/run"
    return env


def read_battery() -> int:
    try:
        with open(BATTERY_PATH, "r", encoding="utf-8") as f:
            return max(0, min(100, int(f.read().strip())))
    except Exception:
        return -1


def read_brightness() -> int:
    try:
        with open(BRIGHT_CONF, "r", encoding="utf-8") as f:
            return max(20, min(255, int(f.read().strip())))
    except Exception:
        return 120


def set_brightness(val: int):
    """Set Allwinner H700 LCD backlight directly via /sys/kernel/debug/dispdbg (0..255).
    Avoids muOS bright.sh's LCD_DISABLE / CURR_BRIGHT==NEW_BRIGHT wake-skip bugs."""
    v = max(0, min(255, int(val)))
    try:
        if v > 0:
            for p in ("/sys/class/graphics/fb0/blank", "/tmp/fb_blank"):
                if os.path.exists(p):
                    try:
                        with open(p, "w", encoding="utf-8") as f:
                            f.write("0\n")
                    except OSError:
                        pass
            try:
                if os.path.exists("/tmp/mux_blank"):
                    os.unlink("/tmp/mux_blank")
            except OSError:
                pass
        if os.path.exists("/sys/kernel/debug/dispdbg/start"):
            with open("/sys/kernel/debug/dispdbg/name", "w", encoding="utf-8") as f:
                f.write("lcd0")
            with open("/sys/kernel/debug/dispdbg/command", "w", encoding="utf-8") as f:
                f.write("setbl")
            with open("/sys/kernel/debug/dispdbg/param", "w", encoding="utf-8") as f:
                f.write(str(v))
            with open("/sys/kernel/debug/dispdbg/start", "w", encoding="utf-8") as f:
                f.write("1")
            return
        if os.path.exists(BRIGHT_SCRIPT):
            subprocess.Popen(
                [BRIGHT_SCRIPT, "R" if v > 0 else "0"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
    except Exception:
        pass


def set_idle_inhibit(active: bool):
    """Set muOS system/idle_inhibit ('1' = INHIBIT_BOTH) so muhotkey does not dim/mute
    or suspend audio while Bluetooth Speaker / Pocket Mode is active."""
    try:
        if os.path.exists(IDLE_INHIBIT_PATH):
            with open(IDLE_INHIBIT_PATH, "w", encoding="utf-8") as f:
                f.write("1" if active else "0")
    except OSError:
        pass


def clear_idle_flag():
    try:
        if os.path.exists(IS_IDLE_PATH):
            os.unlink(IS_IDLE_PATH)
    except OSError:
        pass


class VolumeController:
    """Thread-safe PipeWire speaker volume (0-150% w/ soft boost) & mute controller via wpctl."""

    MAX_VOL = 150

    def __init__(self):
        self.volume = 70
        self.muted = False
        self.user_muted = False
        self._last_poll = 0.0
        self.refresh()

    def refresh(self):
        now = time.time()
        if now - self._last_poll < 0.35:
            return
        self._last_poll = now
        try:
            p = subprocess.run(
                ["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"],
                env=_pw_env(),
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=1.5,
                text=True,
            )
            if p.returncode == 0 and p.stdout:
                m = re.search(r"Volume:\s*([0-9.]+)", p.stdout)
                if m:
                    self.volume = max(0, min(self.MAX_VOL, int(round(float(m.group(1)) * 100))))
                is_muted = "[MUTED]" in p.stdout
                # Guard against muOS idle_mute silencing Bluetooth playback on screen dim!
                if is_muted and not self.user_muted:
                    subprocess.Popen(
                        ["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "0"],
                        env=_pw_env(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    )
                    self.muted = False
                else:
                    self.muted = is_muted
        except Exception:
            pass

    def step(self, delta_pct: int) -> int:
        self.volume = max(0, min(self.MAX_VOL, self.volume + delta_pct))
        self.muted = False
        self.user_muted = False
        try:
            subprocess.Popen(
                ["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "0"],
                env=_pw_env(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            subprocess.Popen(
                ["wpctl", "set-volume", "-l", "1.50", "@DEFAULT_AUDIO_SINK@", f"{self.volume / 100.0:.2f}"],
                env=_pw_env(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        except Exception:
            pass
        return self.volume

    def clamp_safe(self):
        """Clamp master sink back to <=100% on exit so games/muOS aren't overdriven."""
        if self.volume > 100:
            try:
                subprocess.run(
                    ["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "1.00"],
                    env=_pw_env(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    timeout=1.5,
                )
            except Exception:
                pass

    def toggle_mute(self) -> bool:
        self.muted = not self.muted
        self.user_muted = self.muted
        try:
            subprocess.Popen(
                ["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "1" if self.muted else "0"],
                env=_pw_env(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        except Exception:
            pass
        return self.muted


class AudioSpectrumService:
    """Captures live PipeWire sink monitor via pw-record and runs native libfftw3f FFT."""

    SAMPLE_RATE = 44100
    FFT_SIZE = 1024
    NUM_BANDS = 24
    WAVE_LEN = 128

    def __init__(self, amp_gain: float = 1.6, audio_stream_enabled: bool = True):
        self.lock = threading.Lock()
        self.running = True
        self.proc = None

        self.raw_bands = [0.0] * self.NUM_BANDS
        self.waveform = [0.0] * self.WAVE_LEN
        self.rms_level = 0.0
        self.live_active = False
        self.last_audio_ts = 0.0
        self.audio_linked = False
        self.audio_stream_enabled = bool(audio_stream_enabled)
        self.fft_paused = False
        self.amp_gain = float(amp_gain)
        self._last_bt_node_id = ""
        self._amp_dirty = True
        self._profile_dirty = not self.audio_stream_enabled
        self._profile_lock = threading.Lock()

        # Hann window & perceptual logarithmic band edges (45 Hz -> 14 kHz)
        self.window = [
            0.5 * (1.0 - math.cos(2.0 * math.pi * i / (self.FFT_SIZE - 1)))
            for i in range(self.FFT_SIZE)
        ]
        self.band_bins = []
        self.band_tilt = []
        f_min, f_max = 45.0, 14000.0
        bin_hz = self.SAMPLE_RATE / float(self.FFT_SIZE)
        for bi in range(self.NUM_BANDS):
            lo = f_min * ((f_max / f_min) ** (bi / float(self.NUM_BANDS)))
            hi = f_min * ((f_max / f_min) ** ((bi + 1) / float(self.NUM_BANDS)))
            b0 = max(1, int(lo / bin_hz))
            b1 = max(b0 + 1, min(self.FFT_SIZE // 2, int(math.ceil(hi / bin_hz))))
            self.band_bins.append((b0, b1))
            self.band_tilt.append(1.0 + 0.55 * (bi / float(self.NUM_BANDS - 1)))

        self.fftw = None
        self.in_ptr = None
        self.out_ptr = None
        self.plan = None
        self.in_arr = None
        self.out_arr = None
        self._init_fftw()

        self._cap_thread = threading.Thread(target=self._capture_loop, daemon=True)
        self._cap_thread.start()
        self._route_thread = threading.Thread(target=self._route_watchdog_loop, daemon=True)
        self._route_thread.start()

    def _init_fftw(self):
        for libname in ("libfftw3f.so.3", "libfftw3f.so"):
            try:
                fftw = ctypes.CDLL(libname)
                fftw.fftwf_alloc_real.argtypes = [ctypes.c_size_t]
                fftw.fftwf_alloc_real.restype = ctypes.c_void_p
                fftw.fftwf_alloc_complex.argtypes = [ctypes.c_size_t]
                fftw.fftwf_alloc_complex.restype = ctypes.c_void_p
                fftw.fftwf_plan_dft_r2c_1d.argtypes = [
                    ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint,
                ]
                fftw.fftwf_plan_dft_r2c_1d.restype = ctypes.c_void_p
                fftw.fftwf_execute.argtypes = [ctypes.c_void_p]
                fftw.fftwf_destroy_plan.argtypes = [ctypes.c_void_p]
                fftw.fftwf_free.argtypes = [ctypes.c_void_p]

                n = self.FFT_SIZE
                self.in_ptr = fftw.fftwf_alloc_real(n)
                self.out_ptr = fftw.fftwf_alloc_complex(n // 2 + 1)
                self.plan = fftw.fftwf_plan_dft_r2c_1d(n, self.in_ptr, self.out_ptr, 64)
                self.in_arr = (ctypes.c_float * n).from_address(self.in_ptr)
                self.out_arr = (ctypes.c_float * (2 * (n // 2 + 1))).from_address(self.out_ptr)
                self.fftw = fftw
                return
            except Exception:
                continue

    def set_amp_gain(self, gain: float):
        with self.lock:
            self.amp_gain = max(0.5, min(4.0, float(gain)))
            self._amp_dirty = True
            nid = self._last_bt_node_id
            enabled = self.audio_stream_enabled
        if nid and enabled:
            threading.Thread(target=self._apply_bt_node_gain, args=(nid, self.amp_gain), daemon=True).start()

    def set_fft_paused(self, paused: bool):
        """Pause/resume pw-record FFT spectrum capture (e.g. during Pocket Screen-Off mode)
        to minimize CPU/battery usage while PipeWire continues streaming Bluetooth audio."""
        with self.lock:
            self.fft_paused = bool(paused)
            if paused:
                self.rms_level = 0.0
                self.raw_bands = [0.0] * self.NUM_BANDS
                self.waveform = [0.0] * self.WAVE_LEN
        if paused:
            self._stop_capture_proc()

    def set_audio_stream_enabled(self, enabled: bool):
        """Toggle between A2DP Speaker mode (ON) and Media Controller Only mode (OFF).
        Uses BlueZ Device1 DisconnectProfile(A2DP) + ConnectProfile(AVRCP) so the phone
        actually routes audio back to its own speaker/earbuds while keeping AVRCP playback
        control & track metadata live, and cleanly restores A2DP audio when toggled ON."""
        with self.lock:
            self.audio_stream_enabled = bool(enabled)
            self._profile_dirty = False
            if not enabled:
                self.audio_linked = False
                self.live_active = False
                self.rms_level = 0.0
                self.raw_bands = [0.0] * self.NUM_BANDS
        threading.Thread(target=self._apply_stream_mode, args=(bool(enabled),), daemon=True).start()

    def _find_connected_device_paths(self) -> list[str]:
        paths = []
        try:
            p = subprocess.run(
                [
                    "gdbus", "call", "--system",
                    "--dest", "org.bluez",
                    "--object-path", "/",
                    "--method", "org.freedesktop.DBus.ObjectManager.GetManagedObjects",
                ],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                timeout=2.5, text=True, errors="ignore",
            )
            if p.returncode != 0 or not p.stdout:
                return paths
            blob = p.stdout
            matches = list(_DEV_PATH_RE.finditer(blob))
            for i, m in enumerate(matches):
                dp = m.group(1)
                start = m.end()
                end = matches[i + 1].start() if i + 1 < len(matches) else len(blob)
                chunk = blob[start:end]
                if "'org.bluez.Device1'" in chunk and _CONN_TRUE_RE.search(chunk):
                    if dp not in paths:
                        paths.append(dp)
        except Exception:
            pass
        return paths

    def _call_device_profile(self, dev_path: str, method: str, uuid: str):
        try:
            subprocess.run(
                [
                    "gdbus", "call", "--system",
                    "--dest", "org.bluez",
                    "--object-path", dev_path,
                    "--method", f"org.bluez.Device1.{method}",
                    uuid,
                ],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=3.5,
            )
        except Exception:
            pass

    def _ensure_bluez_card_active(self):
        """Make sure PipeWire bluez_card.* is never stuck on 'off' when A2DP is enabled."""
        env = _pw_env()
        try:
            p = subprocess.run(
                ["pw-dump"],
                env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                timeout=2.5, text=True, errors="ignore",
            )
            if p.returncode != 0 or not p.stdout:
                return
            objs = json.loads(p.stdout)
        except Exception:
            return

        for obj in objs:
            if obj.get("type") != "PipeWire:Interface:Device":
                continue
            info = obj.get("info") or {}
            props = info.get("props") or {}
            if not str(props.get("device.name") or "").startswith("bluez_card."):
                continue
            dev_id = obj.get("id")
            if dev_id is None:
                continue
            params = info.get("params") or {}
            enum_p = params.get("EnumProfile") or []
            cur_p = params.get("Profile") or []
            cur_name = cur_p[0].get("name") if cur_p else ""
            if cur_name and cur_name != "off":
                continue
            target_idx = None
            for pref in ("audio-gateway", "a2dp-sink", "bap-sink"):
                for pr in enum_p:
                    pname = str(pr.get("name") or "")
                    if pname == pref or pname.startswith(pref):
                        target_idx = pr.get("index")
                        break
                if target_idx is not None:
                    break
            if target_idx is not None:
                try:
                    subprocess.run(
                        ["wpctl", "set-profile", str(dev_id), str(target_idx)],
                        env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        timeout=2.0,
                    )
                except Exception:
                    pass

    def _apply_stream_mode(self, enable_audio: bool):
        """Disconnect A2DP + keep AVRCP for Controller Only, or reconnect A2DP for Speaker mode."""
        with self._profile_lock:
            devs = self._find_connected_device_paths()
            if enable_audio:
                self._ensure_bluez_card_active()
                for dp in devs:
                    self._call_device_profile(dp, "ConnectProfile", UUID_A2DP_SOURCE)
            else:
                for dp in devs:
                    self._call_device_profile(dp, "DisconnectProfile", UUID_A2DP_SOURCE)
                    time.sleep(0.4)
                    # Re-attach standalone AVRCP Target so track info, album art & remote controls stay live!
                    self._call_device_profile(dp, "ConnectProfile", UUID_AVRCP_TARGET)

    def _apply_bt_node_gain(self, node_id: str, gain: float):
        """Unlock PipeWire bluez_input internal volume (often attenuated to ~0.22 by AVRCP)
        and apply clean float32 software preamp gain directly on the Bluetooth stream."""
        env = _pw_env()
        try:
            g = f"{gain:.3f}"
            subprocess.run(
                [
                    "pw-cli", "s", str(node_id), "Props",
                    f"{{ volume = 1.0, channelVolumes = [ {g}, {g} ] }}",
                ],
                env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=1.5,
            )
        except Exception:
            pass

    def _find_bt_stream_ids(self, env: dict) -> list[str]:
        ids = []
        try:
            p = subprocess.run(
                ["wpctl", "status"],
                env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                timeout=2.0, text=True,
            )
            if p.returncode == 0 and p.stdout:
                for line in p.stdout.splitlines():
                    if "bluez_input." in line:
                        m = re.search(r"(\d+)\.\s+bluez_input\.", line)
                        if m:
                            ids.append(m.group(1))
        except Exception:
            pass
        return ids

    def _route_watchdog_loop(self):
        """Verify incoming bluez_input.* A2DP streams match audio_stream_enabled (Speaker vs Controller Only)."""
        env = _pw_env()
        while self.running:
            try:
                with self.lock:
                    stream_on = self.audio_stream_enabled
                    prof_dirty = self._profile_dirty
                    self._profile_dirty = False

                p = subprocess.run(
                    ["pw-link", "-io"],
                    env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    timeout=2.0, text=True,
                )
                bt_out = []
                alsa_in = []
                if p.returncode == 0 and p.stdout:
                    lines = [ln.strip() for ln in p.stdout.splitlines() if ln.strip()]
                    bt_out = [ln for ln in lines if ln.startswith("bluez_input.") and (":output_" in ln or ":capture_" in ln)]
                    alsa_in = [ln for ln in lines if "codec_mach_sound_card0" in ln and ":playback_" in ln]
                    if not alsa_in:
                        alsa_in = [ln for ln in lines if ln.startswith("alsa_output.") and ":playback_" in ln]

                if not stream_on and (prof_dirty or bt_out):
                    # Phone re-opened A2DP while in Controller Only mode -> release A2DP & keep AVRCP!
                    self._apply_stream_mode(False)
                elif stream_on and prof_dirty:
                    self._ensure_bluez_card_active()

                if stream_on and bt_out and alsa_in:
                    with self.lock:
                        self.audio_linked = True
                    for bport in bt_out:
                        ch = "FL" if bport.endswith("FL") else ("FR" if bport.endswith("FR") else "")
                        for aport in alsa_in:
                            if (ch and aport.endswith(ch)) or (not ch):
                                subprocess.run(
                                    ["pw-link", bport, aport],
                                    env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    timeout=1.5,
                                )
                else:
                    if not stream_on and bt_out and alsa_in:
                        for bport in bt_out:
                            for aport in alsa_in:
                                subprocess.run(
                                    ["pw-link", "-d", bport, aport],
                                    env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    timeout=1.0,
                                )
                    with self.lock:
                        self.audio_linked = False

                # Keep every active bluez_input stream unlocked (volume=1.0) & boosted when stream_on!
                bt_ids = self._find_bt_stream_ids(env) if stream_on else []
                if bt_ids:
                    with self.lock:
                        gain = self.amp_gain
                        self._last_bt_node_id = bt_ids[0]
                        self._amp_dirty = False
                    for nid in bt_ids:
                        self._apply_bt_node_gain(nid, gain)
                else:
                    with self.lock:
                        self._last_bt_node_id = ""
            except Exception:
                pass
            for _ in range(18):
                if not self.running:
                    return
                time.sleep(0.1)

    def _start_capture_proc(self) -> bool:
        cmd = [
            "pw-record",
            "--format=s16",
            f"--rate={self.SAMPLE_RATE}",
            "--channels=1",
            "--latency=20ms",
            "-P", "stream.capture.sink=true",
            "-",
        ]
        try:
            self.proc = subprocess.Popen(
                cmd, env=_pw_env(),
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                bufsize=0,
            )
            return True
        except Exception:
            self.proc = None
            return False

    def _stop_capture_proc(self):
        p = self.proc
        self.proc = None
        if p:
            try:
                p.terminate()
                p.wait(timeout=1.0)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass

    def _read_exact(self, stream, nbytes: int) -> bytes:
        chunks = []
        got = 0
        while got < nbytes and self.running:
            chunk = stream.read(nbytes - got)
            if not chunk:
                return b""
            chunks.append(chunk)
            got += len(chunk)
        return b"".join(chunks)

    def _capture_loop(self):
        if not self.fftw:
            return
        n = self.FFT_SIZE
        chunk_bytes = n * 2
        unpack_fmt = f"<{n}h"
        agc_db = -12.0
        wave_agc = 0.25

        while self.running:
            with self.lock:
                skip_fft = self.fft_paused or (not self.audio_stream_enabled)
            if skip_fft:
                self._stop_capture_proc()
                time.sleep(0.25)
                continue
            if not self._start_capture_proc():
                time.sleep(1.0)
                continue
            stdout = self.proc.stdout
            while self.running and self.proc and stdout:
                if self.fft_paused or (not self.audio_stream_enabled):
                    break
                raw = self._read_exact(stdout, chunk_bytes)
                if len(raw) < chunk_bytes:
                    break
                samples = struct.unpack(unpack_fmt, raw)
                inv = 1.0 / 32768.0
                norm_s = [s * inv for s in samples]
                sq_sum = 0.0
                win = self.window
                in_arr = self.in_arr
                for i in range(n):
                    v = norm_s[i]
                    sq_sum += v * v
                    in_arr[i] = v * win[i]

                rms = math.sqrt(sq_sum / n)
                self.fftw.fftwf_execute(self.plan)
                out_arr = self.out_arr

                db_vals = []
                scale = 2.0 / n
                for bi, (b0, b1) in enumerate(self.band_bins):
                    acc = 0.0
                    pk = 0.0
                    for k in range(b0, b1):
                        m = math.hypot(out_arr[2 * k], out_arr[2 * k + 1]) * scale
                        acc += m * m
                        if m > pk:
                            pk = m
                    b_mag = (0.55 * pk + 0.45 * math.sqrt(acc / max(1, b1 - b0))) * self.band_tilt[bi]
                    db_vals.append(20.0 * math.log10(b_mag + 1e-6))

                frame_max_db = max(db_vals) if db_vals else -60.0
                if rms > 0.002:
                    target_ceil = max(-24.0, min(-2.0, frame_max_db + 2.5))
                    rate = 0.20 if target_ceil > agc_db else 0.025
                    agc_db += (target_ceil - agc_db) * rate
                floor_db = agc_db - 46.0
                span_db = max(24.0, agc_db - floor_db)

                bands = []
                for db in db_vals:
                    v = (db - floor_db) / span_db
                    v = 0.0 if v < 0.0 else (1.0 if v > 1.0 else v ** 1.15)
                    bands.append(v)

                wlen = self.WAVE_LEN
                trig = 0
                best_slope = -1.0
                for k in range(1, n - wlen - 2):
                    if norm_s[k - 1] <= 0.0 < norm_s[k]:
                        slope = norm_s[k] - norm_s[k - 1]
                        if slope > best_slope:
                            best_slope = slope
                            trig = k
                w_slice = norm_s[trig:trig + wlen]
                w_pk = max((abs(x) for x in w_slice), default=0.0)
                if w_pk > 0.004:
                    w_rate = 0.35 if w_pk > wave_agc else 0.03
                    wave_agc += (max(0.08, w_pk) - wave_agc) * w_rate
                    w_gain = min(4.5, 0.88 / max(0.08, wave_agc))
                    wave_out = [max(-1.0, min(1.0, x * w_gain)) for x in w_slice]
                else:
                    wave_out = [0.0] * wlen

                with self.lock:
                    self.raw_bands = bands
                    self.waveform = wave_out
                    self.rms_level = rms
                    self.live_active = True
                    if rms > 0.0015:
                        self.last_audio_ts = time.time()

            self._stop_capture_proc()
            if self.running:
                time.sleep(0.8)

    def snapshot(self) -> tuple[list[float], list[float], float, bool, bool]:
        with self.lock:
            fresh = self.live_active and (time.time() - self.last_audio_ts < 1.2)
            return list(self.raw_bands), list(self.waveform), self.rms_level, fresh, self.audio_linked

    def shutdown(self):
        self.running = False
        self._stop_capture_proc()
        if self.fftw:
            try:
                if self.plan:
                    self.fftw.fftwf_destroy_plan(self.plan)
                if self.in_ptr:
                    self.fftw.fftwf_free(self.in_ptr)
                if self.out_ptr:
                    self.fftw.fftwf_free(self.out_ptr)
            except Exception:
                pass
            self.plan = None
            self.in_ptr = None
            self.out_ptr = None
