#!/usr/bin/env python3
"""Windows 3.1 SOLID Applications Package."""

from apps.registry import Win31AppRegistry, register_all_apps
from apps import progman, games, productivity, system_apps  # noqa: F401

__all__ = ["Win31AppRegistry", "register_all_apps"]
