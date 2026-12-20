#!/usr/bin/env python3
"""Persistent mpv JSON-IPC Streaming Engine & Real-Time FFT Audio Spectrum Analyzer."""

import ctypes
import json
import math
import os
import socket
import struct
import subprocess
import threading
import time

from radio_core.constants import *  # noqa: F401,F403

class RadioEngine:
    def __init__(self):
        self.lock = threading.Lock()
        self.proc = None
        self.sock = None
        self.running = True
        self.req_id = 0

        self.current_station = None
        self.state = "stopped"  # stopped | connecting | buffering | playing | paused | ended | error
        self.icy_title = ""
        self.icy_name = ""
        self.codec = ""
        self.bitrate_kbps = 0
        self.sample_rate = 0
        self.time_pos = 0.0
        self.duration = 0.0
        self.error_msg = ""
        self.retry_count = 0
        self.play_started_at = 0.0
        self._manual_stop = False
        self._load_gen = 0
        self.on_track_ended = None  # optional callback for finite tracks (song/podcast)
        self.reattached = False
        self._last_now_write = 0.0

        self._reader_thread = None
        if not self._attach_existing_mpv():
            self._start_mpv()

    def _observe_props(self):
        for obs_id, prop in enumerate([
            "metadata",
            "media-title",
            "audio-codec-name",
            "audio-bitrate",
            "audio-params/samplerate",
            "core-idle",
            "paused-for-cache",
            "pause",
            "time-pos",
            "duration",
        ], start=1):
            self._send(["observe_property", obs_id, prop])

    def _write_now_json(self, force: bool = False):
        now = time.time()
        if not force and (now - self._last_now_write) < 0.35:
            return
        self._last_now_write = now
        with self.lock:
            st = self.current_station
            payload = {
                "station": st,
                "station_id": st.get("id") if st else None,
                "station_name": st.get("title", "") if st else "",
                "freq": st.get("frequency", "") if st else "",
                "state": self.state,
                "icy_title": self.icy_title,
                "icy_name": self.icy_name,
                "codec": self.codec,
                "bitrate": self.bitrate_kbps,
                "sample_rate": self.sample_rate,
                "ts": now,
            }
        try:
            tmp = PH_NOW_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(payload, f)
            os.replace(tmp, PH_NOW_PATH)
        except OSError:
            pass

    def _attach_existing_mpv(self) -> bool:
        """Seamlessly reconnect to an already-running background mpv instance with zero audio gap."""
        if not os.path.exists(MPV_SOCK_PATH):
            return False
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(0.5)
            s.connect(MPV_SOCK_PATH)
            # Quick ping to confirm mpv is responsive
            s.sendall((json.dumps({"command": ["get_property", "pause"], "request_id": 999}) + "\n").encode("utf-8"))
            resp = s.recv(4096)
            if not resp:
                s.close()
                return False
            paused_val = False
            for ln in resp.split(b"\n"):
                if not ln.strip():
                    continue
                try:
                    m = json.loads(ln.decode("utf-8", "ignore"))
                    if m.get("request_id") == 999:
                        paused_val = bool(m.get("data"))
                except Exception:
                    pass
            self.sock = s
            self.proc = None  # Owned by background session
            self.reattached = True
        except Exception:
            return False

        # Restore saved live station metadata from /tmp/ph_radio_now.json
        try:
            if os.path.isfile(PH_NOW_PATH):
                with open(PH_NOW_PATH, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                with self.lock:
                    self.current_station = saved.get("station")
                    self.icy_title = saved.get("icy_title", "")
                    self.icy_name = saved.get("icy_name", "")
                    self.codec = saved.get("codec", "")
                    self.bitrate_kbps = int(saved.get("bitrate", 0) or 0)
                    self.sample_rate = int(saved.get("sample_rate", 0) or 0)
                    if self.current_station:
                        self.state = "paused" if paused_val else (saved.get("state") or "playing")
                        if self.state in ("stopped", "error", "ended"):
                            self.state = "paused" if paused_val else "playing"
        except Exception:
            pass

        self._observe_props()
        self._reader_thread = threading.Thread(target=self._ipc_loop, daemon=True)
        self._reader_thread.start()
        return True

    def _start_mpv(self):
        self._stop_mpv_proc()
        if os.path.exists(MPV_SOCK_PATH):
            try:
                os.unlink(MPV_SOCK_PATH)
            except OSError:
                pass

        cmd = [
            "mpv",
            "--no-video",
            "--idle=yes",
            "--ao=alsa",
            f"--input-ipc-server={MPV_SOCK_PATH}",
            "--cache=yes",
            "--cache-secs=10",
            "--demuxer-max-bytes=4MiB",
            "--demuxer-readahead-secs=6",
            "--network-timeout=12",
            "--stream-lavf-o=reconnect=1,reconnect_streamed=1,reconnect_delay_max=4",
            "--user-agent=Mozilla/5.0 (Linux; Anbernic PHRadio)",
            "--really-quiet",
            "--no-terminal",
            "--no-config",
            "--audio-display=no",
        ]
        env = os.environ.copy()
        env["XDG_RUNTIME_DIR"] = "/var/run"
        env["PIPEWIRE_RUNTIME_DIR"] = "/var/run"

        try:
            self.proc = subprocess.Popen(
                cmd, env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except Exception as exc:
            with self.lock:
                self.state = "error"
                self.error_msg = f"mpv start failed: {exc}"
            return

        # Wait up to 3s for IPC socket
        for _ in range(60):
            if os.path.exists(MPV_SOCK_PATH):
                break
            time.sleep(0.05)

        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.connect(MPV_SOCK_PATH)
            s.settimeout(0.5)
            self.sock = s
        except Exception as exc:
            with self.lock:
                self.state = "error"
                self.error_msg = f"IPC failed: {exc}"
            return

        self._observe_props()
        self._reader_thread = threading.Thread(target=self._ipc_loop, daemon=True)
        self._reader_thread.start()

    def _stop_mpv_proc(self):
        if self.sock:
            try:
                self._send(["quit"])
            except Exception:
                pass
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None
        if self.proc:
            try:
                self.proc.terminate()
                self.proc.wait(timeout=1.5)
            except Exception:
                try:
                    self.proc.kill()
                except Exception:
                    pass
            self.proc = None

    def _send(self, command: list):
        if not self.sock:
            return
        self.req_id += 1
        payload = json.dumps({"command": command, "request_id": self.req_id}) + "\n"
        try:
            self.sock.sendall(payload.encode("utf-8"))
        except Exception:
            pass

    def _ensure_alive(self):
        if self.sock is None:
            if not self._attach_existing_mpv():
                self._start_mpv()
        elif self.proc is not None and self.proc.poll() is not None:
            self._start_mpv()

    def play(self, station: dict, is_retry: bool = False):
        self._ensure_alive()
        with self.lock:
            self.current_station = station
            self.state = "connecting"
            self.icy_title = ""
            self.icy_name = ""
            self.codec = ""
            self.bitrate_kbps = 0
            self.sample_rate = 0
            self.time_pos = 0.0
            self.duration = 0.0
            self.error_msg = ""
            self._manual_stop = False
            if not is_retry:
                self.retry_count = 0
            self._load_gen += 1
            self.play_started_at = time.time()

        url = station.get("stream_url", "").strip()
        if not url:
            with self.lock:
                self.state = "error"
                self.error_msg = "Missing stream URL"
            return

        self._send(["set_property", "pause", False])
        self._send(["loadfile", url, "replace"])
        self._write_now_json(force=True)

    def toggle_pause(self):
        with self.lock:
            st = self.state
            cur = self.current_station
        if st in ("playing", "buffering"):
            self._send(["set_property", "pause", True])
            with self.lock:
                self.state = "paused"
        elif st == "paused":
            self._send(["set_property", "pause", False])
            with self.lock:
                self.state = "playing"
        elif cur:
            self.play(cur)
        self._write_now_json(force=True)

    def stop(self):
        with self.lock:
            self._manual_stop = True
            self.state = "stopped"
            self.icy_title = ""
            self.codec = ""
            self.bitrate_kbps = 0
            self.time_pos = 0.0
            self.duration = 0.0
        self._send(["stop"])
        self._write_now_json(force=True)

    def seek(self, delta_sec: float):
        with self.lock:
            st = self.state
            cur = self.current_station
        if not cur or st not in ("playing", "paused", "buffering"):
            return
        self._send(["seek", float(delta_sec), "relative"])

    def _schedule_retry(self, expected_gen: int):
        def _worker():
            time.sleep(2.0)
            with self.lock:
                if not self.running or self._manual_stop or self._load_gen != expected_gen:
                    return
                station = self.current_station
                if not station:
                    return
            self.play(station, is_retry=True)
        threading.Thread(target=_worker, daemon=True).start()

    def _ipc_loop(self):
        buf = b""
        while self.running and self.sock:
            try:
                chunk = self.sock.recv(4096)
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    if not line.strip():
                        continue
                    try:
                        msg = json.loads(line.decode("utf-8", "ignore"))
                    except Exception:
                        continue
                    self._handle_event(msg)
            except socket.timeout:
                continue
            except OSError:
                break

    def _handle_event(self, msg: dict):
        ev = msg.get("event")
        if not ev:
            return

        with self.lock:
            if ev == "property-change":
                name = msg.get("name")
                data = msg.get("data")
                if name == "metadata" and isinstance(data, dict):
                    t = (data.get("icy-title") or data.get("title") or "").strip()
                    if t:
                        self.icy_title = t
                    nm = (data.get("icy-name") or "").strip()
                    if nm:
                        self.icy_name = nm
                    br = data.get("icy-br")
                    if br and str(br).isdigit() and self.bitrate_kbps == 0:
                        self.bitrate_kbps = int(br)
                elif name == "media-title" and isinstance(data, str):
                    # Avoid raw stream filenames or Zeno/Icecast random stream IDs
                    t = data.strip()
                    low = t.lower()
                    url_slug = ""
                    if self.current_station:
                        u = self.current_station.get("stream_url", "").rstrip("/;")
                        url_slug = u.rsplit("/", 1)[-1].split("?")[0].lower()
                    looks_like_id = (
                        " " not in t
                        and "-" not in t
                        and len(t) >= 8
                        and any(ch.isdigit() for ch in t)
                        and any(ch.isalpha() for ch in t)
                    )
                    if (
                        t
                        and low != url_slug
                        and not looks_like_id
                        and not low.startswith("http")
                        and low not in ("stream", "radio.mp3", "radio.aac", "listen", ";", "live")
                        and not low.endswith((".mp3", ".aac", ".m3u8", ".ogg", ".pls"))
                    ):
                        self.icy_title = t
                elif name == "audio-codec-name" and isinstance(data, str):
                    self.codec = data.upper()
                elif name == "audio-bitrate" and isinstance(data, (int, float)) and data > 0:
                    self.bitrate_kbps = int(round(data / 1000.0))
                elif name == "audio-params/samplerate" and isinstance(data, int) and data > 0:
                    self.sample_rate = data
                elif name == "paused-for-cache":
                    if data is True and self.state == "playing":
                        self.state = "buffering"
                    elif data is False and self.state in ("buffering", "connecting"):
                        self.state = "playing"
                        self.retry_count = 0
                elif name == "core-idle":
                    if data is False and self.state in ("connecting", "buffering"):
                        self.state = "playing"
                        self.retry_count = 0
                elif name == "pause":
                    if data is True and self.state in ("playing", "buffering"):
                        self.state = "paused"
                    elif data is False and self.state == "paused":
                        self.state = "playing"
                elif name == "time-pos" and isinstance(data, (int, float)):
                    self.time_pos = max(0.0, float(data))
                elif name == "duration" and isinstance(data, (int, float)):
                    self.duration = max(0.0, float(data))

            elif ev == "playback-restart":
                if self.state in ("connecting", "buffering"):
                    self.state = "playing"
                    self.retry_count = 0
                    self.error_msg = ""

            elif ev == "end-file":
                reason = msg.get("reason", "")
                if self._manual_stop or reason in ("stop", "redirect"):
                    return
                kind = (self.current_station or {}).get("kind", "radio")
                if reason == "eof" and kind in ("podcast", "song"):
                    self.state = "ended"
                    cb = self.on_track_ended
                    finished = self.current_station
                    if cb:
                        threading.Thread(target=cb, args=(finished,), daemon=True).start()
                    return
                if reason in ("error", "eof") and self.current_station:
                    if self.retry_count < 2:
                        self.retry_count += 1
                        self.state = "connecting"
                        self.error_msg = f"Reconnecting ({self.retry_count}/2)..."
                        gen = self._load_gen
                        self._schedule_retry(gen)
                    else:
                        self.state = "error"
                        self.error_msg = "Stream offline or unreachable"

        if ev in ("playback-restart", "end-file") or (
            ev == "property-change" and msg.get("name") in ("metadata", "media-title", "pause", "core-idle")
        ):
            self._write_now_json()

    def snapshot(self) -> dict:
        with self.lock:
            return {
                "station": self.current_station,
                "kind": (self.current_station or {}).get("kind", "radio"),
                "state": self.state,
                "icy_title": self.icy_title,
                "icy_name": self.icy_name,
                "codec": self.codec,
                "bitrate": self.bitrate_kbps,
                "sample_rate": self.sample_rate,
                "time_pos": self.time_pos,
                "duration": self.duration,
                "error_msg": self.error_msg,
                "retry_count": self.retry_count,
            }

    def shutdown(self, keep_bg: bool = False):
        self.running = False
        with self.lock:
            is_active = self.state in ("playing", "buffering", "connecting", "paused") and self.current_station is not None
        if keep_bg and is_active and self.sock is not None:
            self._write_now_json(force=True)
            try:
                with open(PH_BG_FLAG, "w", encoding="utf-8") as f:
                    f.write("1\n")
            except OSError:
                pass
            # Detach cleanly from IPC socket while leaving background mpv streaming uninterrupted!
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None
            return

        for p in (PH_BG_FLAG, PH_NOW_PATH):
            try:
                if os.path.exists(p):
                    os.unlink(p)
            except OSError:
                pass
        self._stop_mpv_proc()
        if os.path.exists(MPV_SOCK_PATH):
            try:
                os.unlink(MPV_SOCK_PATH)
            except OSError:
                pass


# ---------------------------------------------------------------------------
# Live Real-Time Audio Spectrum & Waveform Analyzer (PipeWire + FFTW3f)
# ---------------------------------------------------------------------------
class AudioSpectrumAnalyzer:
    """
    Captures live pre-volume audio from the PipeWire output sink monitor via
    pw-record and runs a 512-point real-to-complex FFT using libfftw3f.so.3
    (~0.04ms per frame) to drive real-time Winamp bars, peak caps, and a
    zero-crossing-stabilized oscilloscope waveform.
    """
    SAMPLE_RATE = 22050
    FFT_SIZE = 512
    NUM_BANDS = 24
    WAVE_LEN = 128

    def __init__(self):
        self.lock = threading.Lock()
        self.running = True
        self.proc = None
        self.live_active = False

        self.raw_bands = [0.0] * self.NUM_BANDS
        self.waveform = [0.0] * self.WAVE_LEN
        self.rms_level = 0.0
        self.last_audio_ts = 0.0

        # Precompute Hann window
        n = self.FFT_SIZE
        self.window = [
            0.5 * (1.0 - math.cos(2.0 * math.pi * i / (n - 1))) for i in range(n)
        ]

        # Precompute 24 logarithmic frequency band bin ranges (43 Hz .. 10.5 kHz)
        max_bin = n // 2 - 4  # 252
        self.band_bins = []
        prev_b = 1
        for i in range(self.NUM_BANDS):
            frac = (i + 1) / self.NUM_BANDS
            b_end = int(round(1.0 * ((max_bin / 1.0) ** frac)))
            b_end = max(prev_b + 1, min(max_bin, b_end))
            self.band_bins.append((prev_b, b_end))
            prev_b = b_end

        # Precompute gentle high-frequency perceptual tilt (+dB for treble clarity)
        self.band_tilt = [1.0 + 0.14 * i for i in range(self.NUM_BANDS)]

        # Init libfftw3f
        self.fftw = None
        self.in_ptr = None
        self.out_ptr = None
        self.plan = None
        self.in_arr = None
        self.out_arr = None
        self._init_fftw()

        self._thread = threading.Thread(target=self._capture_loop, daemon=True)
        self._thread.start()

    def _init_fftw(self):
        try:
            fftw = ctypes.CDLL("libfftw3f.so.3")
            fftw.fftwf_alloc_real.argtypes = [ctypes.c_size_t]
            fftw.fftwf_alloc_real.restype = ctypes.c_void_p
            fftw.fftwf_alloc_complex.argtypes = [ctypes.c_size_t]
            fftw.fftwf_alloc_complex.restype = ctypes.c_void_p
            fftw.fftwf_plan_dft_r2c_1d.argtypes = [
                ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint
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
        except Exception:
            self.fftw = None

    def _start_capture_proc(self):
        env = os.environ.copy()
        env["XDG_RUNTIME_DIR"] = "/var/run"
        env["PIPEWIRE_RUNTIME_DIR"] = "/var/run"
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
                cmd, env=env,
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
            if not self._start_capture_proc():
                time.sleep(1.0)
                continue
            stdout = self.proc.stdout
            while self.running and self.proc and stdout:
                raw = self._read_exact(stdout, chunk_bytes)
                if len(raw) < chunk_bytes:
                    break
                samples = struct.unpack(unpack_fmt, raw)

                # Normalize to [-1.0, 1.0], compute RMS & fill FFTW input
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

                # Execute real-to-complex FFT (~0.04ms)
                self.fftw.fftwf_execute(self.plan)
                out_arr = self.out_arr

                # Compute 24 logarithmic perceptual dB bands
                db_vals = []
                scale = 2.0 / n
                for bi, (b0, b1) in enumerate(self.band_bins):
                    # Use peak-weighted RMS inside each band for punchy Winamp feel
                    acc = 0.0
                    pk = 0.0
                    for k in range(b0, b1):
                        re_v = out_arr[2 * k]
                        im_v = out_arr[2 * k + 1]
                        m = math.hypot(re_v, im_v) * scale
                        acc += m * m
                        if m > pk:
                            pk = m
                    b_mag = (0.55 * pk + 0.45 * math.sqrt(acc / max(1, b1 - b0))) * self.band_tilt[bi]
                    db = 20.0 * math.log10(b_mag + 1e-6)
                    db_vals.append(db)

                frame_max_db = max(db_vals) if db_vals else -60.0
                if rms > 0.002:
                    # Smooth Auto-Gain Control so quiet talk & loud pop both pop
                    target_ceil = max(-24.0, min(-2.0, frame_max_db + 2.5))
                    if target_ceil > agc_db:
                        agc_db += (target_ceil - agc_db) * 0.20
                    else:
                        agc_db += (target_ceil - agc_db) * 0.025
                floor_db = agc_db - 46.0
                span_db = max(24.0, agc_db - floor_db)

                bands = []
                for db in db_vals:
                    v = (db - floor_db) / span_db
                    if v < 0.0:
                        v = 0.0
                    elif v > 1.0:
                        v = 1.0
                    else:
                        # Subtle curve makes kicks & vocals stand out clearly
                        v = v ** 1.15
                    bands.append(v)

                # Zero-crossing stabilized waveform slice (128 samples)
                wlen = self.WAVE_LEN
                trig = 0
                best_slope = -1.0
                search_end = n - wlen - 2
                for k in range(1, search_end):
                    if norm_s[k - 1] <= 0.0 < norm_s[k]:
                        slope = norm_s[k] - norm_s[k - 1]
                        if slope > best_slope:
                            best_slope = slope
                            trig = k
                w_slice = norm_s[trig:trig + wlen]
                w_pk = max((abs(x) for x in w_slice), default=0.0)
                if w_pk > 0.004:
                    if w_pk > wave_agc:
                        wave_agc += (w_pk - wave_agc) * 0.35
                    else:
                        wave_agc += (max(0.08, w_pk) - wave_agc) * 0.03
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

    def snapshot(self) -> tuple[list[float], list[float], float, bool]:
        with self.lock:
            fresh = self.live_active and (time.time() - self.last_audio_ts < 1.2)
            return list(self.raw_bands), list(self.waveform), self.rms_level, fresh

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


# ---------------------------------------------------------------------------
# Async Station Logo Downloader & LRU GPU Texture Cache
# ---------------------------------------------------------------------------
