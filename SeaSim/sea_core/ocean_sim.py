#!/usr/bin/env python3
"""Top-Down Ocean Physics State: Swells, Drifting Eddies, Interactive Ripples & Cursor Wake."""

import math
import random

from sea_core.constants import MAX_EDDIES, MAX_RIPPLES


class OceanSimulation:
    """Manages continuous wave advection, swirling vortices, rogue surges, and user ripples."""

    def __init__(self, chop: float = 0.72):
        self.t = 0.0
        self.chop = max(0.20, min(1.00, float(chop)))
        self.wind_angle = 2.35  # Diagonal top-right -> bottom-left surf flow
        self.rogue_energy = 0.0

        # Interactive pointer (normalized UV: 0..1, 0..1) for wakes, splashes & whirlpools
        self.cur_x = 0.50
        self.cur_y = 0.50
        self.cur_active = False
        self.cur_idle_t = 9.0
        self._wake_accum = 0.0
        self.vortex_hold = False
        self.vortex_strength = 0.0

        # Active expanding ripple rings: [cx, cy, birth_t, amplitude]
        self.ripples: list[list[float]] = [[-2.0, -2.0, -99.0, 0.0] for _ in range(MAX_RIPPLES)]
        self._ripple_idx = 0

        # 2 compact natural drifting ocean eddies (subtle like aerial sea photo) + 1 interactive vortex
        # Format: [cx, cy, radius, spin_strength]
        self.eddies: list[list[float]] = [
            [0.19, 0.48, 0.13,  0.52],   # Subtle compact swirling eddy on left
            [0.82, 0.28, 0.12, -0.45],   # Subtle counter-eddy on upper-right
            [0.50, 0.50, 0.16,  0.00],   # Interactive user whirlpool (hold [X])
        ]
        self._eddy_phases = [random.uniform(0.0, math.tau) for _ in range(MAX_EDDIES)]

    def set_chop(self, val: float) -> float:
        self.chop = max(0.20, min(1.00, float(val)))
        return self.chop

    def step_chop(self, delta: float) -> float:
        return self.set_chop(self.chop + delta)

    def spawn_ripple(self, ux: float, uy: float, amp: float = 1.0):
        slot = self.ripples[self._ripple_idx]
        slot[0] = max(0.02, min(0.98, ux))
        slot[1] = max(0.02, min(0.98, uy))
        slot[2] = self.t
        slot[3] = max(0.2, min(1.8, amp))
        self._ripple_idx = (self._ripple_idx + 1) % MAX_RIPPLES

    def trigger_rogue_swell(self):
        self.rogue_energy = min(1.25, self.rogue_energy + 0.95)
        # Drop 2 foamy crest splashes diagonally across the center
        self.spawn_ripple(random.uniform(0.32, 0.68), random.uniform(0.28, 0.72), amp=1.35)

    def move_cursor(self, dx: float, dy: float, dt: float):
        spd = 0.55
        nx = max(0.04, min(0.96, self.cur_x + dx * spd * dt))
        ny = max(0.04, min(0.96, self.cur_y + dy * spd * dt))
        dist = math.hypot(nx - self.cur_x, ny - self.cur_y)
        self.cur_x, self.cur_y = nx, ny
        if dist > 0.0005:
            self.cur_active = True
            self.cur_idle_t = 0.0
            self._wake_accum += dist
            if self._wake_accum >= 0.055:
                self._wake_accum = 0.0
                self.spawn_ripple(self.cur_x, self.cur_y, amp=0.72)

    def update(self, dt: float):
        dt = min(0.05, max(0.001, dt))
        speed_mult = 0.72 + self.chop * 0.58
        self.t += dt * speed_mult

        # Decay rogue swell energy smoothly
        if self.rogue_energy > 0.0:
            self.rogue_energy = max(0.0, self.rogue_energy - dt * 0.24)

        # Gentle compact natural drift of the two background ocean eddies
        t = self.t
        self.eddies[0][0] = 0.18 + math.sin(t * 0.13 + self._eddy_phases[0]) * 0.08
        self.eddies[0][1] = 0.50 + math.cos(t * 0.10 + self._eddy_phases[0]) * 0.12
        self.eddies[0][3] = (0.46 + 0.16 * math.sin(t * 0.22)) * (0.7 + 0.4 * self.chop)

        self.eddies[1][0] = 0.80 + math.cos(t * 0.11 + self._eddy_phases[1]) * 0.08
        self.eddies[1][1] = 0.30 + math.sin(t * 0.14 + self._eddy_phases[1]) * 0.11
        self.eddies[1][3] = -(0.42 + 0.14 * math.cos(t * 0.18)) * (0.7 + 0.4 * self.chop)

        # Interactive whirlpool eddy smoothly spins up while [X] is held
        if self.vortex_hold:
            self.cur_active = True
            self.cur_idle_t = 0.0
            self.vortex_strength = min(1.85, self.vortex_strength + dt * 2.8)
        else:
            self.vortex_strength = max(0.0, self.vortex_strength - dt * 1.4)

        self.eddies[2][0] = self.cur_x
        self.eddies[2][1] = self.cur_y
        self.eddies[2][2] = 0.17
        self.eddies[2][3] = self.vortex_strength

        # Fade cursor indicator if idle
        self.cur_idle_t += dt
        if self.cur_idle_t > 2.2:
            self.cur_active = False

    def effective_surf_intensity(self) -> float:
        """Instantaneous surf roar envelope (0..1) synced to visual diagonal swells."""
        wave_env = 0.5 + 0.5 * math.sin(self.t * 0.65) * 0.65 + 0.35 * math.sin(self.t * 0.29 + 1.2)
        return max(0.08, min(1.0, (0.28 + self.chop * 0.55) * (0.68 + 0.32 * wave_env) + self.rogue_energy * 0.35))
