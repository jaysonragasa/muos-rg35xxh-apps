#!/usr/bin/env python3
"""Earth Radio Streaming Audio Engine (mpv/ffmpeg) & Live FFT Spectrum Analyzer."""

import ctypes
import json
import math
import os
import socket
import struct
import subprocess
import threading
import time

from earth_radio.constants import *  # noqa: F401,F403

# ---------------------------------------------------------------------------
# Persistent mpv Radio Engine (JSON IPC)
# ---------------------------------------------------------------------------
class RadioEngine:
    def __init__(self):
        self.lock = threading.Lock()
        self.proc = None
        self.sock = None
        self.running = True
        self.req_id = 0

        self.current = None
        self.state = "stopped"
        self.icy_title = ""
        self.codec = ""
        self.bitrate_kbps = 0
        self.error_msg = ""
        self._manual_stop = False
        self._load_gen = 0
        self.retry_count = 0
        self.reattached = False
        self._last_now_write = 0.0

        if not self._attach_existing_mpv():
            self._start_mpv()

    def _observe_props(self):
        for obs_id, prop in enumerate([
            "metadata", "media-title", "audio-codec-name",
            "audio-bitrate", "core-idle", "paused-for-cache", "pause",
        ], start=1):
            self._send(["observe_property", obs_id, prop])

    def _write_now_json(self, force: bool = False):
        now = time.time()
        if not force and (now - self._last_now_write) < 0.35:
            return
        self._last_now_write = now
        with self.lock:
            ch = self.current
            title = (ch.get("title") or ch.get("name") or "Earth Radio") if isinstance(ch, dict) else ""
            place = ""
            if isinstance(ch, dict):
                place = " • ".join(p for p in [ch.get("city") or ch.get("place"), ch.get("country")] if p)
            payload = {
                "channel": ch,
                "station_name": title,
                "freq": place,
                "state": self.state,
                "icy_title": self.icy_title,
                "codec": self.codec,
                "bitrate": self.bitrate_kbps,
                "ts": now,
            }
        try:
            tmp = EARTH_NOW_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(payload, f)
            os.replace(tmp, EARTH_NOW_PATH)
        except OSError:
            pass

    def _attach_existing_mpv(self) -> bool:
        if not os.path.exists(MPV_SOCK_PATH):
            return False
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(0.5)
            s.connect(MPV_SOCK_PATH)
            s.sendall((json.dumps({"command": ["get_property", "pause"], "request_id": 998}) + "\n").encode())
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
                    if m.get("request_id") == 998:
                        paused_val = bool(m.get("data"))
                except Exception:
                    pass
            self.sock = s
            self.proc = None
            self.reattached = True
        except Exception:
            return False

        try:
            if os.path.isfile(EARTH_NOW_PATH):
                with open(EARTH_NOW_PATH, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                with self.lock:
                    self.current = saved.get("channel")
                    self.icy_title = saved.get("icy_title", "")
                    self.codec = saved.get("codec", "")
                    self.bitrate_kbps = int(saved.get("bitrate", 0) or 0)
                    if self.current:
                        self.state = "paused" if paused_val else (saved.get("state") or "playing")
        except Exception:
            pass

        self._observe_props()
        threading.Thread(target=self._ipc_loop, daemon=True).start()
        return True

    def _start_mpv(self):
        self._stop_mpv_proc()
        if os.path.exists(MPV_SOCK_PATH):
            try:
                os.unlink(MPV_SOCK_PATH)
            except OSError:
                pass
        cmd = [
            "mpv", "--no-video", "--idle=yes", "--ao=alsa",
            f"--input-ipc-server={MPV_SOCK_PATH}",
            "--cache=yes", "--cache-secs=10", "--demuxer-max-bytes=4MiB",
            "--demuxer-readahead-secs=5", "--network-timeout=12",
            "--stream-lavf-o=reconnect=1,reconnect_streamed=1,reconnect_delay_max=4",
            f"--user-agent={UA}",
            "--really-quiet", "--no-terminal", "--no-config", "--audio-display=no",
        ]
        env = os.environ.copy()
        env["XDG_RUNTIME_DIR"] = "/var/run"
        env["PIPEWIRE_RUNTIME_DIR"] = "/var/run"
        try:
            self.proc = subprocess.Popen(
                cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except Exception as exc:
            with self.lock:
                self.state = "error"
                self.error_msg = str(exc)
            return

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
                self.error_msg = str(exc)
            return

        self._observe_props()
        threading.Thread(target=self._ipc_loop, daemon=True).start()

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
        try:
            self.sock.sendall((json.dumps({"command": command, "request_id": self.req_id}) + "\n").encode())
        except Exception:
            pass

    def play(self, channel: dict, is_retry: bool = False):
        if self.sock is None:
            if not self._attach_existing_mpv():
                self._start_mpv()
        elif self.proc is not None and self.proc.poll() is not None:
            self._start_mpv()
        with self.lock:
            self.current = channel
            self.state = "connecting"
            self.icy_title = ""
            self.codec = ""
            self.bitrate_kbps = 0
            self.error_msg = ""
            self._manual_stop = False
            if not is_retry:
                self.retry_count = 0
            self._load_gen += 1
        url = channel.get("stream_url", "").strip()
        if not url:
            return
        self._send(["set_property", "pause", False])
        self._send(["loadfile", url, "replace"])
        self._write_now_json(force=True)

    def toggle_pause(self):
        with self.lock:
            st, cur = self.state, self.current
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
        self._send(["stop"])
        self._write_now_json(force=True)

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
                name, data = msg.get("name"), msg.get("data")
                if name == "metadata" and isinstance(data, dict):
                    t = (data.get("icy-title") or data.get("title") or "").strip()
                    if t:
                        self.icy_title = t
                    br = data.get("icy-br")
                    if br and str(br).isdigit() and self.bitrate_kbps == 0:
                        self.bitrate_kbps = int(br)
                elif name == "media-title" and isinstance(data, str):
                    t = data.strip()
                    low = t.lower()
                    if (
                        t and not low.startswith("http")
                        and low not in ("channel.mp3", "stream", "radio.mp3", "live", ";")
                        and not low.endswith((".mp3", ".aac", ".m3u8"))
                        and (" " in t or "-" in t)
                    ):
                        self.icy_title = t
                elif name == "audio-codec-name" and isinstance(data, str):
                    self.codec = data.upper()
                elif name == "audio-bitrate" and isinstance(data, (int, float)) and data > 0:
                    self.bitrate_kbps = int(round(data / 1000.0))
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
            elif ev == "playback-restart":
                if self.state in ("connecting", "buffering"):
                    self.state = "playing"
                    self.retry_count = 0
                    self.error_msg = ""
            elif ev == "end-file":
                reason = msg.get("reason", "")
                if self._manual_stop or reason in ("stop", "redirect"):
                    return
                if reason in ("error", "eof") and self.current:
                    if self.retry_count < 1:
                        self.retry_count += 1
                        self.state = "connecting"
                        self.error_msg = "Reconnecting..."
                        gen = self._load_gen
                        ch = self.current
                        def _retry():
                            time.sleep(1.5)
                            with self.lock:
                                if not self.running or self._manual_stop or self._load_gen != gen:
                                    return
                            self.play(ch, is_retry=True)
                        threading.Thread(target=_retry, daemon=True).start()
                    else:
                        self.state = "error"
                        self.error_msg = "Stream offline — press R1 for next"

        if ev in ("playback-restart", "end-file") or (
            ev == "property-change" and msg.get("name") in ("metadata", "media-title", "pause", "core-idle")
        ):
            self._write_now_json()

    def snapshot(self) -> dict:
        with self.lock:
            return {
                "channel": self.current,
                "state": self.state,
                "icy_title": self.icy_title,
                "codec": self.codec,
                "bitrate": self.bitrate_kbps,
                "error_msg": self.error_msg,
            }

    def shutdown(self, keep_bg: bool = False):
        self.running = False
        with self.lock:
            is_active = self.state in ("playing", "buffering", "connecting", "paused") and self.current is not None
        if keep_bg and is_active and self.sock is not None:
            self._write_now_json(force=True)
            try:
                with open(EARTH_BG_FLAG, "w", encoding="utf-8") as f:
                    f.write("1\n")
            except OSError:
                pass
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None
            return

        for p in (EARTH_BG_FLAG, EARTH_NOW_PATH):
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
# Live Real-Time FFT Spectrum Analyzer (PipeWire + FFTW3f)
# ---------------------------------------------------------------------------
class LiveFFT:
    N = 512
    BANDS = 16

    def __init__(self):
        self.lock = threading.Lock()
        self.running = True
        self.proc = None
        self.bands = [0.0] * self.BANDS
        self.live_ts = 0.0
        self.window = [0.5 * (1.0 - math.cos(2.0 * math.pi * i / (self.N - 1))) for i in range(self.N)]
        max_b = self.N // 2 - 4
        self.band_bins = []
        pb = 1
        for i in range(self.BANDS):
            be = max(pb + 1, min(max_b, int(round(max_b ** ((i + 1) / self.BANDS)))))
            self.band_bins.append((pb, be))
            pb = be

        self.fftw = None
        self.in_ptr = self.out_ptr = self.plan = None
        try:
            f = ctypes.CDLL("libfftw3f.so.3")
            f.fftwf_alloc_real.argtypes = [ctypes.c_size_t]
            f.fftwf_alloc_real.restype = ctypes.c_void_p
            f.fftwf_alloc_complex.argtypes = [ctypes.c_size_t]
            f.fftwf_alloc_complex.restype = ctypes.c_void_p
            f.fftwf_plan_dft_r2c_1d.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]
            f.fftwf_plan_dft_r2c_1d.restype = ctypes.c_void_p
            f.fftwf_execute.argtypes = [ctypes.c_void_p]
            f.fftwf_destroy_plan.argtypes = [ctypes.c_void_p]
            f.fftwf_free.argtypes = [ctypes.c_void_p]
            self.in_ptr = f.fftwf_alloc_real(self.N)
            self.out_ptr = f.fftwf_alloc_complex(self.N // 2 + 1)
            self.plan = f.fftwf_plan_dft_r2c_1d(self.N, self.in_ptr, self.out_ptr, 64)
            self.in_arr = (ctypes.c_float * self.N).from_address(self.in_ptr)
            self.out_arr = (ctypes.c_float * (2 * (self.N // 2 + 1))).from_address(self.out_ptr)
            self.fftw = f
            threading.Thread(target=self._loop, daemon=True).start()
        except Exception:
            self.fftw = None

    def _read_exact(self, stream, nbytes: int) -> bytes:
        chunks = []
        got = 0
        while got < nbytes and self.running:
            c = stream.read(nbytes - got)
            if not c:
                return b""
            chunks.append(c)
            got += len(c)
        return b"".join(chunks)

    def _loop(self):
        n = self.N
        fmt = f"<{n}h"
        agc_db = -12.0
        env = os.environ.copy()
        env["XDG_RUNTIME_DIR"] = "/var/run"
        env["PIPEWIRE_RUNTIME_DIR"] = "/var/run"
        while self.running:
            try:
                self.proc = subprocess.Popen(
                    ["pw-record", "--format=s16", "--rate=22050", "--channels=1",
                     "--latency=25ms", "-P", "stream.capture.sink=true", "-"],
                    env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0,
                )
            except Exception:
                time.sleep(1.5)
                continue
            out = self.proc.stdout
            while self.running and self.proc and out:
                raw = self._read_exact(out, n * 2)
                if len(raw) < n * 2:
                    break
                samples = struct.unpack(fmt, raw)
                inv = 1.0 / 32768.0
                sq = 0.0
                for i in range(n):
                    v = samples[i] * inv
                    sq += v * v
                    self.in_arr[i] = v * self.window[i]
                rms = math.sqrt(sq / n)
                self.fftw.fftwf_execute(self.plan)
                scale = 2.0 / n
                dbs = []
                for bi, (b0, b1) in enumerate(self.band_bins):
                    pk = 0.0
                    for k in range(b0, b1):
                        m = math.hypot(self.out_arr[2 * k], self.out_arr[2 * k + 1]) * scale
                        if m > pk:
                            pk = m
                    dbs.append(20.0 * math.log10(pk * (1.0 + 0.16 * bi) + 1e-6))
                fmax = max(dbs) if dbs else -60.0
                if rms > 0.002:
                    tgt = max(-24.0, min(-2.0, fmax + 2.5))
                    agc_db += (tgt - agc_db) * (0.20 if tgt > agc_db else 0.03)
                flr = agc_db - 44.0
                spn = max(24.0, agc_db - flr)
                vals = [max(0.0, min(1.0, (d - flr) / spn)) for d in dbs]
                with self.lock:
                    self.bands = vals
                    if rms > 0.0015:
                        self.live_ts = time.time()
            self._stop_proc()
            if self.running:
                time.sleep(1.0)

    def _stop_proc(self):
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

    def snapshot(self) -> tuple[list[float], bool]:
        with self.lock:
            return list(self.bands), (time.time() - self.live_ts < 1.2)

    def shutdown(self):
        self.running = False
        self._stop_proc()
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


