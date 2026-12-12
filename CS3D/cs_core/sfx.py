#!/usr/bin/env python3
"""Procedural CS:GO retro WAV sound effects synthesizer & PipeWire playback."""

import math
import os
import random
import shutil
import struct
import subprocess
import time
import wave

SFX_DIR = "/tmp/cs3d_sfx"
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


class CsSfx:
    def __init__(self):
        self.paths: dict[str, str] = {}
        self.last_play: dict[str, float] = {}
        self.player_cmd = "pw-play" if shutil.which("pw-play") else ("aplay" if shutil.which("aplay") else "")
        self.env = os.environ.copy()
        self.env["XDG_RUNTIME_DIR"] = "/var/run"
        self.env["PIPEWIRE_RUNTIME_DIR"] = "/var/run"
        self._build_bank()

    def _build_bank(self):
        try:
            os.makedirs(SFX_DIR, exist_ok=True)
            rng = random.Random(1337)

            # AK-47 punchy low-mid rifle crack
            n = int(SR * 0.16)
            self._save("ak47", [
                (rng.uniform(-1, 1) * 0.7 + math.sin(2 * math.pi * (190 - 120 * (i / n)) * (i / SR)) * 0.65)
                * ((1.0 - i / n) ** 2.1) * 0.62
                for i in range(n)
            ])

            # M4A4 crisp snap
            n = int(SR * 0.13)
            self._save("m4a4", [
                (rng.uniform(-1, 1) * 0.65 + math.sin(2 * math.pi * (280 - 170 * (i / n)) * (i / SR)) * 0.5)
                * ((1.0 - i / n) ** 2.3) * 0.54
                for i in range(n)
            ])

            # AWP thunderous sniper boom!
            n = int(SR * 0.40)
            self._save("awp", [
                (rng.uniform(-1, 1) * 0.85 + math.sin(2 * math.pi * (120 - 75 * (i / n)) * (i / SR)) * 0.8)
                * ((1.0 - i / n) ** 1.55) * 0.82
                for i in range(n)
            ])

            # Pistol / USP-S crisp pop
            n = int(SR * 0.10)
            self._save("pistol", [
                (rng.uniform(-1, 1) * 0.55 + math.sin(2 * math.pi * 420 * (i / SR)) * 0.35)
                * ((1.0 - i / n) ** 2.6) * 0.45
                for i in range(n)
            ])

            # SMG fast rattle
            n = int(SR * 0.08)
            self._save("smg", [
                (rng.uniform(-1, 1) * 0.65 + math.sin(2 * math.pi * 350 * (i / SR)) * 0.3)
                * ((1.0 - i / n) ** 2.2) * 0.42
                for i in range(n)
            ])

            # Nova Shotgun blast
            n = int(SR * 0.28)
            self._save("shotgun", [
                (rng.uniform(-1, 1) * 0.85 + math.sin(2 * math.pi * (140 - 90 * (i / n)) * (i / SR)) * 0.65)
                * ((1.0 - i / n) ** 1.75) * 0.72
                for i in range(n)
            ])

            # Knife swish
            n = int(SR * 0.11)
            self._save("knife", [
                rng.uniform(-1, 1) * math.sin(math.pi * (i / n)) * 0.32
                for i in range(n)
            ])

            # Iconic CS:GO Headshot metallic "DINK!"
            n = int(SR * 0.14)
            self._save("headshot", [
                (math.sin(2 * math.pi * 2450 * (i / SR)) * 0.6 + math.sin(2 * math.pi * 3720 * (i / SR)) * 0.4)
                * ((1.0 - i / n) ** 2.8) * 0.65
                for i in range(n)
            ])

            # Body hit tick
            n = int(SR * 0.05)
            self._save("hit", [
                math.sin(2 * math.pi * 620 * (i / SR)) * ((1.0 - i / n) ** 2.0) * 0.40
                for i in range(n)
            ])

            # Reload click-clack
            n = int(SR * 0.16)
            self._save("reload", [
                (math.sin(2 * math.pi * 920 * (i / SR)) if (i < n // 4 or i > 3 * n // 4) else 0.0) * 0.35
                for i in range(n)
            ])

            # C4 Beep!
            n = int(SR * 0.09)
            self._save("c4_beep", [
                math.sin(2 * math.pi * 3150 * (i / SR)) * 0.45
                for i in range(n)
            ])

            # Buy cash register chime
            n = int(SR * 0.15)
            self._save("buy", [
                math.sin(2 * math.pi * (1100 if i < n // 2 else 1650) * (i / SR)) * ((1.0 - i / n) ** 1.3) * 0.35
                for i in range(n)
            ])

            # HE / C4 Explosion
            n = int(SR * 0.55)
            self._save("explosion", [
                (rng.uniform(-1, 1) * 0.85 + math.sin(2 * math.pi * (80 - 50 * (i / n)) * (i / SR)) * 0.7)
                * ((1.0 - i / n) ** 1.45) * 0.82
                for i in range(n)
            ])
        except Exception:
            pass

    def _save(self, name: str, samples: list[float]):
        p = os.path.join(SFX_DIR, f"{name}.wav")
        _write_wav(p, samples)
        self.paths[name] = p

    def play(self, name: str, min_gap: float = 0.055):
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
