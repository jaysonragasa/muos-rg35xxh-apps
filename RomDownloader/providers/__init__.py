#!/usr/bin/env python3
"""ROM Downloader Pluggable Providers Package — SOLID Open/Closed Architecture."""

from providers.base import BaseRomProvider, RomProviderRegistry
# Importing provider modules triggers @RomProviderRegistry.register cleanly!
from providers import internet_archive, homebrew_hub, custom_http  # noqa: F401

__all__ = ["BaseRomProvider", "RomProviderRegistry"]
