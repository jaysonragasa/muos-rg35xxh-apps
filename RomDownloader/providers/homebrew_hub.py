#!/usr/bin/env python3
"""
Homebrew Hub Provider (hh.gbdev.io / GitHub gbdev database):
  - 1,657+ open-source games for Game Boy, Game Boy Color, Game Boy Advance & NES
  - Full search, console filtering, cover screenshots & direct un-gated HTTPS downloads
"""

import json
import os
import urllib.parse
import urllib.request

from core.models import ConsoleOption, RomEntry
from providers.base import BaseRomProvider, RomProviderRegistry

HH_API = "https://hh3.gbdev.io/api/search"
HH_RAW_BASE = "https://raw.githubusercontent.com/gbdev/database/master/entries"
HDR = {"User-Agent": "Anbernic-RomDownloader/1.0"}


@RomProviderRegistry.register
class HomebrewHubProvider(BaseRomProvider):
    provider_id = "homebrew_hub"
    display_name = "Homebrew Hub"
    subtitle = "1,650+ Open-Source GB / GBC / GBA / NES Games"

    CONSOLES = [
        ConsoleOption("ALL", "All Consoles",     "GB"),
        ConsoleOption("GBA", "Game Boy Advance", "GBA"),
        ConsoleOption("GBC", "Game Boy Color",   "GB"),
        ConsoleOption("GB",  "Game Boy",         "GB"),
        ConsoleOption("NES", "NES / Famicom",    "NES"),
    ]

    def list_consoles(self) -> list[ConsoleOption]:
        return self.CONSOLES

    def browse(self, console_code: str, query: str = "", page: int = 1) -> tuple[list[RomEntry], bool]:
        params = {"page": str(max(1, page)), "results": "24"}
        if console_code and console_code != "ALL":
            params["platform"] = console_code
        if query and query.strip():
            params["q"] = query.strip()

        url = f"{HH_API}?{urllib.parse.urlencode(params)}"
        req = urllib.request.Request(url, headers=HDR)
        with urllib.request.urlopen(req, timeout=14) as resp:
            data = json.loads(resp.read().decode("utf-8", "ignore"))

        total = int(data.get("results", 0) or 0)
        raw_entries = data.get("entries", []) or []
        out: list[RomEntry] = []

        for item in raw_entries:
            slug = item.get("slug", "")
            if not slug:
                continue
            files = item.get("files") or []
            chosen = None
            for f in files:
                if f.get("default") and f.get("filename"):
                    chosen = f
                    break
            if not chosen:
                for f in files:
                    if f.get("filename"):
                        chosen = f
                        break
            if not chosen:
                continue

            rel_path = chosen["filename"].lstrip("/")
            fname = os.path.basename(rel_path)
            plat = (item.get("platform") or "GB").upper()
            muos_dir = "GBA" if plat == "GBA" else ("NES" if plat == "NES" else "GB")

            dl_url = f"{HH_RAW_BASE}/{urllib.parse.quote(slug)}/{urllib.parse.quote(rel_path)}"
            shots = item.get("screenshots") or []
            thumb_url = ""
            if shots:
                thumb_url = f"{HH_RAW_BASE}/{urllib.parse.quote(slug)}/{urllib.parse.quote(shots[0].lstrip('/'))}"

            dev = item.get("developer", "")
            if isinstance(dev, dict):
                dev = dev.get("name", "")
            elif isinstance(dev, list):
                dev = ", ".join(x.get("name", str(x)) if isinstance(x, dict) else str(x) for x in dev[:2])

            out.append(RomEntry(
                provider_id=self.provider_id,
                title=str(item.get("title") or slug),
                console=muos_dir,
                filename=fname,
                download_url=dl_url,
                size_label=plat,
                thumb_url=thumb_url,
                developer=str(dev),
                description=str(item.get("description") or ""),
            ))

        has_more = (page * 24) < total
        return out, has_more
