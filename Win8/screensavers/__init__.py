#!/usr/bin/env python3
"""Windows 8 Screensavers Package — SOLID Open/Closed Plugin Architecture."""

from screensavers.base import (
    BaseScreenSaver,
    ScreenSaverRegistry,
    MAZE_STYLES,
    TEXT3D_PRESETS,
    TEXT3D_STYLES,
    TEXT3D_COLORS,
    TIMEOUT_OPTIONS,
    SPEED_OPTIONS,
)
# Importing modules triggers @ScreenSaverRegistry.register cleanly
from screensavers import bubbles, mystify, ribbons, maze3d, text3d, minecraft  # noqa: F401
from screensavers.host import ScreenSaverHost

SCREENSAVER_LIST = ScreenSaverRegistry.list_options()

__all__ = [
    "BaseScreenSaver",
    "ScreenSaverRegistry",
    "ScreenSaverHost",
    "SCREENSAVER_LIST",
    "MAZE_STYLES",
    "TEXT3D_PRESETS",
    "TEXT3D_STYLES",
    "TEXT3D_COLORS",
    "TIMEOUT_OPTIONS",
    "SPEED_OPTIONS",
]
