#!/usr/bin/env python3
"""Soothing Real-Time Procedural Ambient Ocean Surf Audio (PipeWire pw-play / aplay)."""

from array import array
import math
import os
import random
import subprocess
import threading
import time


class OceanSurfAudio:
    """Synthesizes smooth rolling ocean swells & aerated surf hiss synced to simulation choppiness."""

    RATE = 22050
    CHUNK = 1102  # ~50 ms audio chunks

    def __init__(self, enabled: bool = True):
        self.enabled = bool(enabled)
        self.running = True
        self._intensity = 0.55
        self._proc = None
        self._lock = threading.Lock()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def set_intensity(self, val: float):
        with self._lock:
            self._intensity = max(0.05, min(1.0, float(val)))

    def toggle(self) -> bool:
        with self._lock:
            self.enabled = not self.enabled
            en = self.enabled
        if not en:
            self._stop_proc()
        return en

    def _start_proc(self) -> bool:
        env = os.environ.copy()
        env["XDG_RUNTIME_DIR"] = "/var/run"
        env["PIPEWIRE_RUNTIME_DIR"] = "/var/run"
        cmds = [
            ["pw-play", "--raw", "--format=s16", f"--rate={self.RATE}", "--channels=1", "-"],
            ["aplay", "-q", "-t", "raw", "-f", "S16_LE", "-r", str(self.RATE), "-c", "1"],
        ]
        for cmd in cmds:
            try:
                p = subprocess.Popen(
                    cmd, env=env, stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                self._proc = p
                return True
            except Exception:
                continue
        return False

    def _stop_proc(self):
        p = self._proc
        self._proc = None
        if p:
            try:
                if p.stdin:
                    p.stdin.close()
                p.terminate()
                p.wait(timeout=0.8)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass

    def _loop(self):
        # Pre-generate a 4-second looping pink/brown surf noise table (super low CPU!)
        table_len = self.RATE * 4
        rng = random.Random(777)
        deep_tbl = [0.0] * table_len
        hiss_tbl = [0.0] * table_len
        lp1 = 0.0
        lp2 = 0.0
        hp_prev = 0.0
        for i in range(table_len):
            w = rng.uniform(-1.0, 1.0)
            lp1 += (w - lp1) * 0.045
            lp2 += (lp1 - lp2) * 0.035
            deep_tbl[i] = lp2 * 3.8
            # Band-shaped surf foam hiss
            hp = w - hp_prev * 0.62
            hp_prev = w
            hiss_tbl[i] = hp * 0.24

        buf = array("h", [0] * self.CHUNK)
        idx = 0
        t = 0.0
        dt_chunk = self.CHUNK / float(self.RATE)

        while self.running:
            with self._lock:
                en = self.enabled
                inten = self._intensity
            if not en:
                self._stop_proc()
                time.sleep(0.15)
                continue

            if not self._proc or self._proc.poll() is not None:
                self._stop_proc()
                if not self._start_proc():
                    time.sleep(1.5)
                    continue

            # Smooth dual-wave swell envelope for soothing organic surf rhythm
            swell = 0.55 + 0.30 * math.sin(t * 0.62) + 0.15 * math.sin(t * 0.27 + 1.4)
            foam_env = max(0.0, math.sin(t * 0.62 - 0.5)) ** 1.8
            deep_gain = (0.34 + 0.34 * inten) * swell * 13500.0
            hiss_gain = (0.08 + 0.26 * inten) * (0.25 + 0.75 * foam_env) * 8500.0

            for k in range(self.CHUNK):
                s = deep_tbl[idx] * deep_gain + hiss_tbl[idx] * hiss_gain
                if s > 30000.0:
                    s = 30000.0
                elif s < -30000.0:
                    s = -30000.0
                buf[k] = int(s)
                idx += 1
                if idx >= table_len:
                    idx = 0

            try:
                self._proc.stdin.write(buf.tobytes())
                self._proc.stdin.flush()
            except Exception:
                self._stop_proc()
                time.sleep(0.5)
            t += dt_chunk

        self._stop_proc()

    def shutdown(self):
        self.running = False
        self._stop_proc()
