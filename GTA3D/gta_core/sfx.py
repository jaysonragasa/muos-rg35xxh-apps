#!/usr/bin/env python3
"""Procedural retro WAV sound effects generator & non-blocking PipeWire/aplay playback."""

import math
import os
import random
import shutil
import struct
import subprocess
import time
import wave

SFX_DIR = "/tmp/gta3d_sfx"
SR = 22050


def _write_wav(path: str, samples: list[float]):
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        raw = bytearray()
        for s in samples:
            v = max(-32767, min(32767, int(s * 32767.0)))
            raw.extend(struct.pack("<h", v))
        wf.writeframes(bytes(raw))


class SfxEngine:
    """Pre-synthesizes crisp procedural SFX clips into /tmp once and plays them asynchronously."""

    def __init__(self):
        self.paths: dict[str, str] = {}
        self.last_play: dict[str, float] = {}
        self.player_cmd = "pw-play" if shutil.which("pw-play") else ("aplay" if shutil.which("aplay") else "")
        self.env = os.environ.copy()
        self.env["XDG_RUNTIME_DIR"] = "/var/run"
        self.env["PIPEWIRE_RUNTIME_DIR"] = "/var/run"
        self._generate_all()

    def _generate_all(self):
        try:
            os.makedirs(SFX_DIR, exist_ok=True)
            rng = random.Random(42)

            # Pistol crack
            n = int(SR * 0.14)
            self._save("pistol", [
                (rng.uniform(-1, 1) * 0.65 + math.sin(2 * math.pi * (240 - 170 * (i / n)) * (i / SR)) * 0.5)
                * ((1.0 - i / n) ** 2.4) * 0.55
                for i in range(n)
            ])

            # SMG quick snap
            n = int(SR * 0.08)
            self._save("smg", [
                (rng.uniform(-1, 1) * 0.7 + math.sin(2 * math.pi * 320 * (i / SR)) * 0.35)
                * ((1.0 - i / n) ** 2.2) * 0.42
                for i in range(n)
            ])

            # Shotgun boom
            n = int(SR * 0.28)
            self._save("shotgun", [
                (rng.uniform(-1, 1) * 0.8 + math.sin(2 * math.pi * (140 - 95 * (i / n)) * (i / SR)) * 0.65)
                * ((1.0 - i / n) ** 1.8) * 0.72
                for i in range(n)
            ])

            # Punch thud
            n = int(SR * 0.11)
            self._save("punch", [
                (math.sin(2 * math.pi * (150 - 110 * (i / n)) * (i / SR)) * 0.85 + rng.uniform(-0.25, 0.25))
                * ((1.0 - i / n) ** 2.0) * 0.60
                for i in range(n)
            ])

            # Car horn (dual tone)
            n = int(SR * 0.24)
            self._save("horn", [
                (math.sin(2 * math.pi * 415 * (i / SR)) + math.sin(2 * math.pi * 523 * (i / SR))) * 0.24
                * min(1.0, i / 400.0) * min(1.0, (n - i) / 500.0)
                for i in range(n)
            ])

            # Cash / health pickup chime
            n = int(SR * 0.18)
            self._save("pickup", [
                math.sin(2 * math.pi * (880 if i < n // 2 else 1320) * (i / SR))
                * ((1.0 - i / n) ** 1.2) * 0.38
                for i in range(n)
            ])

            # Car door thump
            n = int(SR * 0.10)
            self._save("door", [
                math.sin(2 * math.pi * (110 - 65 * (i / n)) * (i / SR)) * ((1.0 - i / n) ** 2.2) * 0.55
                for i in range(n)
            ])

            # Explosion
            n = int(SR * 0.55)
            self._save("explosion", [
                (rng.uniform(-1, 1) * 0.85 + math.sin(2 * math.pi * (85 - 55 * (i / n)) * (i / SR)) * 0.65)
                * ((1.0 - i / n) ** 1.5) * 0.78
                for i in range(n)
            ])
        except Exception:
            pass

    def _save(self, name: str, samples: list[float]):
        p = os.path.join(SFX_DIR, f"{name}.wav")
        _write_wav(p, samples)
        self.paths[name] = p

    def play(self, name: str, min_gap: float = 0.06):
        if not self.player_cmd:
            return
        p = self.paths.get(name)
        if not p:
            return
        now = time.time()
        if now - self.last_play.get(name, 0.0) < min_gap:
            return
        self.last_play[name] = now
        try:
            cmd = [self.player_cmd, "-q", p] if self.player_cmd == "aplay" else [self.player_cmd, p]
            subprocess.Popen(cmd, env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass

    def cleanup(self):
        try:
            shutil.rmtree(SFX_DIR, ignore_errors=True)
        except Exception:
            pass
