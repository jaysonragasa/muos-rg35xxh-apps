#!/usr/bin/env python3
"""OCP Registry of live FFT audio visualizers for Bluetooth Audio Receiver."""

from abc import ABC, abstractmethod
import math

from bt_core.constants import C_BT_BLUE, C_PURPLE, C_SPOTIFY, C_SPOTIFY_HI, C_TEXT_DIM


class BaseVisualizer(ABC):
    vis_id: str = ""
    label: str = ""

    @abstractmethod
    def render(self, gfx, rect: tuple[int, int, int, int],
               bands: list[float], peaks: list[float], wave: list[float],
               rms: float, live: bool, accent: tuple[int, int, int], t: float):
        """Render the visualizer inside rect=(x, y, w, h)."""


class VisualizerRegistry:
    _order: list[str] = []
    _cls_map: dict[str, type[BaseVisualizer]] = {}

    @classmethod
    def register(cls, vis_cls: type[BaseVisualizer]):
        cls._cls_map[vis_cls.vis_id] = vis_cls
        if vis_cls.vis_id not in cls._order:
            cls._order.append(vis_cls.vis_id)
        return vis_cls

    @classmethod
    def create_all(cls) -> list[BaseVisualizer]:
        return [cls._cls_map[k]() for k in cls._order]


@VisualizerRegistry.register
class SpotifyBarsVisualizer(BaseVisualizer):
    vis_id = "spotify_bars"
    label = "Spotify EQ"

    def render(self, gfx, rect, bands, peaks, wave, rms, live, accent, t):
        x, y, w, h = rect
        n = len(bands)
        gap = 4
        bar_w = max(6, (w - (n - 1) * gap) // n)
        total_w = n * bar_w + (n - 1) * gap
        ox = x + (w - total_w) // 2
        base_y = y + h - 8

        for i in range(n):
            v = bands[i] if live else (0.06 + 0.04 * math.sin(t * 2.2 + i * 0.45))
            bh = max(4, int(v * (h - 18)))
            bx = ox + i * (bar_w + gap)
            by = base_y - bh
            frac = i / float(max(1, n - 1))
            r = int(C_SPOTIFY[0] * (1.0 - frac) + C_BT_BLUE[0] * frac)
            g = int(C_SPOTIFY[1] * (1.0 - frac) + C_BT_BLUE[1] * frac)
            b = int(C_SPOTIFY[2] * (1.0 - frac) + C_BT_BLUE[2] * frac)
            gfx.fill_rect(bx, by, bar_w, bh, (r, g, b), 235)
            gfx.fill_rect(bx, by, bar_w, 3, (min(255, r + 55), min(255, g + 55), min(255, b + 55)), 255)
            # Peak cap
            pk_h = max(4, int(peaks[i] * (h - 18)))
            py = base_y - pk_h - 4
            if live and peaks[i] > 0.04:
                gfx.fill_rect(bx, py, bar_w, 2, (240, 250, 255), 220)


@VisualizerRegistry.register
class WinampLedVisualizer(BaseVisualizer):
    vis_id = "winamp"
    label = "Winamp LED"

    def render(self, gfx, rect, bands, peaks, wave, rms, live, accent, t):
        x, y, w, h = rect
        n = len(bands)
        gap = 4
        bar_w = max(6, (w - (n - 1) * gap) // n)
        total_w = n * bar_w + (n - 1) * gap
        ox = x + (w - total_w) // 2
        seg_h = 5
        seg_gap = 2
        step = seg_h + seg_gap
        max_segs = max(4, (h - 12) // step)
        base_y = y + h - 6

        for i in range(n):
            v = bands[i] if live else (0.05 + 0.03 * math.sin(t * 2.0 + i * 0.5))
            lit = max(1, int(round(v * max_segs)))
            bx = ox + i * (bar_w + gap)
            for s in range(lit):
                sy = base_y - (s + 1) * step
                ratio = s / float(max(1, max_segs - 1))
                if ratio > 0.78:
                    col = (248, 81, 73)
                elif ratio > 0.52:
                    col = (251, 191, 36)
                else:
                    col = C_SPOTIFY
                gfx.fill_rect(bx, sy, bar_w, seg_h, col, 240)
            if live and peaks[i] > 0.04:
                ps = min(max_segs - 1, int(round(peaks[i] * max_segs)))
                py = base_y - (ps + 1) * step
                gfx.fill_rect(bx, py, bar_w, 3, (245, 250, 255), 240)


@VisualizerRegistry.register
class SineWaveVisualizer(BaseVisualizer):
    vis_id = "wave"
    label = "Oscilloscope"

    def render(self, gfx, rect, bands, peaks, wave, rms, live, accent, t):
        x, y, w, h = rect
        cy = y + h // 2
        amp = (h // 2) - 10
        # Subtle center gridline
        gfx.fill_rect(x + 8, cy, w - 16, 1, C_TEXT_DIM, 70)

        n = len(wave)
        if n < 2:
            return
        dx = (w - 16) / float(n - 1)
        prev_x = x + 8
        prev_y = cy
        for i in range(n):
            px = int(x + 8 + i * dx)
            if live:
                sample = wave[i]
            else:
                sample = 0.14 * math.sin(t * 3.0 + i * 0.14) * math.sin(i * math.pi / n)
            py = int(cy - sample * amp)
            if i > 0:
                gfx.draw_line(prev_x, prev_y - 1, px, py - 1, C_BT_BLUE, 120)
                gfx.draw_line(prev_x, prev_y, px, py, C_SPOTIFY_HI if live else C_BT_BLUE, 255)
                gfx.draw_line(prev_x, prev_y + 1, px, py + 1, C_SPOTIFY, 140)
            prev_x, prev_y = px, py


@VisualizerRegistry.register
class MirrorPulseVisualizer(BaseVisualizer):
    vis_id = "mirror"
    label = "Neon Mirror"

    def render(self, gfx, rect, bands, peaks, wave, rms, live, accent, t):
        x, y, w, h = rect
        n = len(bands)
        gap = 4
        bar_w = max(6, (w - (n - 1) * gap) // n)
        total_w = n * bar_w + (n - 1) * gap
        ox = x + (w - total_w) // 2
        cy = y + h // 2
        half_h = (h // 2) - 8

        gfx.fill_rect(x + 8, cy, w - 16, 1, C_TEXT_DIM, 60)
        for i in range(n):
            v = bands[i] if live else (0.08 + 0.05 * math.sin(t * 2.4 + i * 0.4))
            bh = max(3, int(v * half_h))
            bx = ox + i * (bar_w + gap)
            frac = i / float(max(1, n - 1))
            col_top = (
                int(C_BT_BLUE[0] * (1 - frac) + C_PURPLE[0] * frac),
                int(C_BT_BLUE[1] * (1 - frac) + C_PURPLE[1] * frac),
                int(C_BT_BLUE[2] * (1 - frac) + C_PURPLE[2] * frac),
            )
            gfx.fill_rect(bx, cy - bh, bar_w, bh, col_top, 235)
            gfx.fill_rect(bx, cy + 1, bar_w, bh, col_top, 115)
            if live and peaks[i] > 0.05:
                ph = int(peaks[i] * half_h)
                gfx.fill_rect(bx, cy - ph - 3, bar_w, 2, (240, 248, 255), 220)
