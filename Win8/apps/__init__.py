#!/usr/bin/env python3
"""Windows 8 Metro Applications Package — SOLID Modular Architecture."""

from apps.base import BaseMetroApp, MetroAppRegistry, create_builtin_apps, draw_metro_header
from apps.weather_news import MetroWeatherApp, MetroNewsApp
from apps.media_tools import MetroPhotosApp, MetroClockApp, MetroCalcApp, MetroMonitorApp
from apps.settings_app import MetroSettingsApp, MetroAllApps
from apps.taskmgr_app import MetroTaskManagerApp
from apps.games_app import MetroGamesApp

__all__ = [
    "BaseMetroApp",
    "MetroAppRegistry",
    "create_builtin_apps",
    "draw_metro_header",
    "MetroWeatherApp",
    "MetroNewsApp",
    "MetroPhotosApp",
    "MetroClockApp",
    "MetroCalcApp",
    "MetroMonitorApp",
    "MetroSettingsApp",
    "MetroAllApps",
    "MetroTaskManagerApp",
    "MetroGamesApp",
]
