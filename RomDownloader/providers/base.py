#!/usr/bin/env python3
"""
SOLID Open/Closed Provider Contract for ROM Downloader:
  - BaseRomProvider (ABC): Liskov Substitution & Interface Segregation
  - RomProviderRegistry: Register new ROM sites via @RomProviderRegistry.register
    without touching the UI, downloader, or extractor!
"""

from abc import ABC, abstractmethod

from core.models import ConsoleOption, RomEntry


class BaseRomProvider(ABC):
    """Abstract contract implemented by every pluggable ROM site provider."""

    provider_id: str = ""
    display_name: str = ""
    subtitle: str = ""

    @abstractmethod
    def list_consoles(self) -> list[ConsoleOption]:
        """Return selectable console categories for this site."""

    @abstractmethod
    def browse(self, console_code: str, query: str = "", page: int = 1) -> tuple[list[RomEntry], bool]:
        """Fetch a page of ROMs for (console_code, optional search query).
        Returns (entries, has_more_pages)."""

    def resolve_download(self, entry: RomEntry) -> tuple[str, dict]:
        """Return (final_download_url, extra_http_headers) for a RomEntry."""
        return entry.download_url, {}


class RomProviderRegistry:
    """Open/Closed registry — drop in new site modules under providers/ to add sites."""

    _order: list[str] = []
    _classes: dict[str, type[BaseRomProvider]] = {}

    @classmethod
    def register(cls, provider_cls: type[BaseRomProvider]):
        pid = provider_cls.provider_id
        if pid and pid not in cls._classes:
            cls._order.append(pid)
        cls._classes[pid] = provider_cls
        return provider_cls

    @classmethod
    def create_all(cls) -> list[BaseRomProvider]:
        return [cls._classes[pid]() for pid in cls._order]

    @classmethod
    def get_ids(cls) -> list[str]:
        return list(cls._order)
