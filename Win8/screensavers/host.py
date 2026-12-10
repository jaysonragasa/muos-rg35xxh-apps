#!/usr/bin/env python3
"""ScreenSaverHost — Dependency-Inverted Lifecycle Host using ScreenSaverRegistry."""

from metro_gfx import SCREEN_W, SCREEN_H
from screensavers.base import ScreenSaverRegistry


class ScreenSaverHost:
    """Hosts any BaseScreenSaver registered in ScreenSaverRegistry (zero concrete imports!)."""

    def __init__(self, shell):
        self.shell = shell
        self.active = False
        self.fade_t = 0.0
        self.kind = "off"
        self.impl = None

    def start(self, kind: str | None = None):
        cfg = self.shell.ss_cfg
        k = kind or cfg.get("kind", "maze3d")
        if k == "off":
            return
        self.stop()
        impl = ScreenSaverRegistry.create(k, self.shell.gfx, cfg)
        if impl is None:
            return
        self.kind = k
        self.impl = impl
        self.active = True
        self.fade_t = 0.0
        self.shell.kernel.launch_or_focus("screensaver", f"Screen Saver ({impl.display_name})", mem_kb=5120)

    def stop(self):
        if self.impl:
            try:
                self.impl.destroy()
            except Exception:
                pass
            self.impl = None
        if self.active:
            p = self.shell.kernel.find_by_app_id("screensaver")
            if p:
                self.shell.kernel.terminate_pid(p.pid)
        self.active = False
        self.fade_t = 0.0

    def update(self, dt: float):
        if not self.active or not self.impl:
            return
        self.fade_t = min(1.0, self.fade_t + dt * 2.5)
        spd = float(self.shell.ss_cfg.get("speed", 1.0))
        self.impl.update(dt, spd)

    def render(self, g, draw_backdrop_fn=None):
        if not self.active or not self.impl:
            return
        self.impl.render(g, draw_backdrop_fn=draw_backdrop_fn)
        if self.fade_t < 1.0:
            g.fill_rect(0, 0, SCREEN_W, SCREEN_H, (0, 0, 0), int((1.0 - self.fade_t) * 200))
