#!/usr/bin/env python3
"""Windows 8 Screensavers Package — SOLID Open/Closed Plugin Architecture."""

from screensavers.base import (
    BaseScreenSaver,
    ScreenSaverRegistry,
    MAZE_STYLES,
    PIPES_STYLES,
    MATRIX_THEMES,
    AQUARIUM_THEMES,
    STARFIELD_MODES,
    TEXT3D_PRESETS,
    TEXT3D_STYLES,
    TEXT3D_COLORS,
    TIMEOUT_OPTIONS,
    SPEED_OPTIONS,
)
# Importing modules triggers @ScreenSaverRegistry.register cleanly
from screensavers import (  # noqa: F401
    bubbles,
    mystify,
    ribbons,
    maze3d,
    text3d,
    minecraft,
    pipes3d,
    matrix,
    neon_aquarium,
    starfield,
)
from screensavers.host import ScreenSaverHost

SCREENSAVER_LIST = ScreenSaverRegistry.list_options()

__all__ = [
    "BaseScreenSaver",
    "ScreenSaverRegistry",
    "ScreenSaverHost",
    "SCREENSAVER_LIST",
    "MAZE_STYLES",
    "PIPES_STYLES",
    "MATRIX_THEMES",
    "AQUARIUM_THEMES",
    "STARFIELD_MODES",
    "TEXT3D_PRESETS",
    "TEXT3D_STYLES",
    "TEXT3D_COLORS",
    "TIMEOUT_OPTIONS",
    "SPEED_OPTIONS",
]
