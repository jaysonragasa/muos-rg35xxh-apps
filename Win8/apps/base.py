#!/usr/bin/env python3
"""
SOLID Foundation for Windows 8 Metro Applications:
  - BaseMetroApp (ABC): Liskov Substitution & Interface Segregation contract
  - MetroAppRegistry: Open/Closed Principle — register built-in Metro apps
    declaratively without hardcoding constructors in win8.py
  - draw_metro_header: Reusable Windows 8 circular-back header bar
"""

from abc import ABC, abstractmethod

from metro_gfx import SCREEN_W


def draw_metro_header(g, title: str, accent: tuple, hits: list, right_btns=None):
    """Draw the iconic Windows 8 Metro circular back-arrow header & optional action pills."""
    g.draw_circle(28, 30, 14, (255, 255, 255), 220)
    g.draw_circle(28, 30, 13, (255, 255, 255), 180)
    g.draw_text("<", 27, 30, g.f_h2, (255, 255, 255), align="center_both")
    hits.append((10, 12, 46, 48, "back", None))

    g.draw_text(title, 54, 14, g.f_title, (255, 255, 255), max_w=350)

    if right_btns:
        rx = SCREEN_W - 14
        for bid, lbl in reversed(right_btns):
            tw, _ = g.measure_text(lbl, g.f_sbold)
            pw = tw + 18
            rx -= pw
            g.fill_rect(rx, 18, pw, 24, (255, 255, 255), 32)
            g.draw_rect(rx, 18, pw, 24, (255, 255, 255), 140)
            g.draw_text(lbl, rx + pw // 2, 30, g.f_sbold, (255, 255, 255), align="center_both")
            hits.append((rx, 18, rx + pw, 42, "hdr_btn", bid))
            rx -= 8


class BaseMetroApp(ABC):
    """Abstract base class for every full-screen Windows 8 Metro application."""

    app_id: str = ""

    def __init__(self, shell):
        self.shell = shell
        self.hits: list = []

    def on_open(self):
        """Lifecycle hook called whenever the shell brings this app to the foreground."""

    def update(self, dt: float):
        """Optional per-frame animation/state update."""

    @abstractmethod
    def render(self, g):
        """Render the full-screen app frame onto MetroGFX g."""

    def on_nav(self, dx: int, dy: int):
        """Handle directional navigation (D-Pad / analog stick)."""

    def on_button(self, btn: str):
        """Handle gamepad action buttons ('A', 'B', 'X', 'Y', 'L1', 'R1', ...)."""

    def on_click(self, mx: int, my: int):
        """Handle pointer click at (mx, my)."""


class MetroAppRegistry:
    """Open/Closed registry mapping app_id -> BaseMetroApp subclass."""

    _classes: dict[str, type[BaseMetroApp]] = {}

    @classmethod
    def register(cls, app_cls: type[BaseMetroApp]):
        aid = app_cls.app_id
        if aid:
            cls._classes[aid] = app_cls
        return app_cls

    @classmethod
    def create_all(cls, shell) -> dict[str, BaseMetroApp]:
        return {aid: app_cls(shell) for aid, app_cls in cls._classes.items()}


def create_builtin_apps(shell) -> dict[str, BaseMetroApp]:
    return MetroAppRegistry.create_all(shell)
