#!/usr/bin/env python3
"""
Internet Archive Open Collections Provider (archive.org):
  - Browses verified open public ROM archives (e.g. Fightcade Arcade 159 ZIPs)
    AND supports live search across public archive.org software items!
  - Caches item file indexes locally on SD card for instant repeat browsing.
  - Filters out login-restricted/private files automatically.
"""

import json
import os
import urllib.parse
import urllib.request

from core.models import CACHE_DIR, ConsoleOption, RomEntry, fmt_bytes
from providers.base import BaseRomProvider, RomProviderRegistry

HDR = {"User-Agent": "Anbernic-RomDownloader/1.0"}
ROM_AND_ARC_EXTS = (
    ".zip", ".7z", ".rar", ".gba", ".nes", ".sfc", ".smc", ".gb", ".gbc",
    ".md", ".gen", ".gg", ".sms", ".pce", ".chd", ".iso", ".pbp", ".nds", ".n64", ".z64",
)

# Verified open collections (instant file index browsing!) + live Archive.org search fallback
CONSOLE_SPECS = [
    ConsoleOption("ARCADE", "Arcade / Fightcade", "VARCADE"),
    ConsoleOption("GBA",    "Game Boy Advance",   "GBA"),
    ConsoleOption("SFC",    "SNES / Super Famicom", "SFC"),
    ConsoleOption("NES",    "NES / Famicom",      "NES"),
    ConsoleOption("GB",     "Game Boy / GBC",     "GB"),
    ConsoleOption("MD",     "Mega Drive / Genesis", "MD"),
    ConsoleOption("PS",     "PlayStation (PS1)",  "PS"),
    ConsoleOption("PCE",    "PC Engine",          "PCE"),
    ConsoleOption("GG",     "Game Gear",          "GG"),
]

CURATED_ITEMS = {
    "ARCADE": [("fightcaderoms", "VARCADE")],
    "GB":     [("no-intro-gameboy", "GB")],
}

SEARCH_HINTS = {
    "ARCADE": '("arcade" OR "fbneo" OR "neogeo" OR "mame")',
    "GBA":    '("game boy advance" OR "gba")',
    "SFC":    '("super nintendo" OR "snes" OR "sfc")',
    "NES":    '("nintendo entertainment system" OR "nes" OR "famicom")',
    "GB":     '("game boy" OR "gbc")',
    "MD":     '("sega genesis" OR "mega drive")',
    "PS":     '("playstation" OR "psx" OR "ps1")',
    "PCE":    '("pc engine" OR "turbografx")',
    "GG":     '("game gear")',
}


@RomProviderRegistry.register
class InternetArchiveProvider(BaseRomProvider):
    provider_id = "internet_archive"
    display_name = "Internet Archive"
    subtitle = "Open Public ROM Archives & Live Search (ZIP / 7Z / ROM)"

    def __init__(self):
        self._item_cache: dict[str, list[dict]] = {}

    def list_consoles(self) -> list[ConsoleOption]:
        return CONSOLE_SPECS

    def _get_item_files(self, ident: str) -> list[dict]:
        if ident in self._item_cache:
            return self._item_cache[ident]
        os.makedirs(CACHE_DIR, exist_ok=True)
        cpath = os.path.join(CACHE_DIR, f"ia_{ident}.json")
        if os.path.isfile(cpath):
            try:
                with open(cpath, "r", encoding="utf-8") as f:
                    arr = json.load(f)
                if isinstance(arr, list):
                    self._item_cache[ident] = arr
                    return arr
            except Exception:
                pass

        url = f"https://archive.org/metadata/{urllib.parse.quote(ident)}/files"
        req = urllib.request.Request(url, headers=HDR)
        with urllib.request.urlopen(req, timeout=14) as resp:
            data = json.loads(resp.read().decode("utf-8", "ignore"))

        files = []
        for f in data.get("result", []) or []:
            nm = f.get("name", "")
            if not nm or nm.startswith("__") or f.get("private") == "true":
                continue
            if not nm.lower().endswith(ROM_AND_ARC_EXTS):
                continue
            sz = int(f.get("size", 0) or 0) if str(f.get("size", "")).isdigit() else 0
            files.append({"name": nm, "size": sz})

        files.sort(key=lambda x: x["name"].lower())
        try:
            with open(cpath, "w", encoding="utf-8") as f:
                json.dump(files, f)
        except Exception:
            pass
        self._item_cache[ident] = files
        return files

    def _entries_from_item(self, ident: str, muos_dir: str, query: str = "") -> list[RomEntry]:
        files = self._get_item_files(ident)
        ql = (query or "").strip().lower()
        out = []
        for f in files:
            nm = f["name"]
            base = os.path.basename(nm)
            stem = os.path.splitext(base)[0]
            if ql and ql not in base.lower():
                continue
            sz = f["size"]
            dl_url = f"https://archive.org/download/{urllib.parse.quote(ident)}/{urllib.parse.quote(nm)}"
            out.append(RomEntry(
                provider_id=self.provider_id,
                title=stem,
                console=muos_dir,
                filename=base,
                download_url=dl_url,
                size_bytes=sz,
                size_label=fmt_bytes(sz),
                thumb_url=f"https://archive.org/services/img/{urllib.parse.quote(ident)}",
                developer=f"archive.org/{ident}",
                description=f"Open archive file from {ident}",
            ))
        return out

    def browse(self, console_code: str, query: str = "", page: int = 1) -> tuple[list[RomEntry], bool]:
        muos_dir = next((c.muos_folder for c in CONSOLE_SPECS if c.code == console_code), console_code)
        ql = (query or "").strip()

        # 1. If console has a verified curated open collection, browse/filter it instantly!
        curated = CURATED_ITEMS.get(console_code, [])
        if curated and not (ql and console_code not in ("ARCADE",)):
            all_items: list[RomEntry] = []
            for ident, folder in curated:
                try:
                    all_items.extend(self._entries_from_item(ident, folder, ql))
                except Exception:
                    pass
            if all_items or not ql:
                per_page = 24
                start = (max(1, page) - 1) * per_page
                return all_items[start:start + per_page], (start + per_page) < len(all_items)

        # 2. Live search public Archive.org software items for the requested console + keyword!
        hint = SEARCH_HINTS.get(console_code, f'"{console_code}"')
        if ql:
            q_expr = f'mediatype:software AND {hint} AND title:("{ql}")'
        else:
            q_expr = f'mediatype:software AND {hint} AND (title:rom OR title:homebrew OR title:collection)'

        u = (
            "https://archive.org/advancedsearch.php?"
            + urllib.parse.urlencode({
                "q": q_expr,
                "fl[]": "identifier,title,creator",
                "sort[]": "downloads desc",
                "rows": "12",
                "page": str(max(1, page)),
                "output": "json",
            })
        )
        req = urllib.request.Request(u, headers=HDR)
        with urllib.request.urlopen(req, timeout=14) as resp:
            data = json.loads(resp.read().decode("utf-8", "ignore"))
        docs = data.get("response", {}).get("docs", []) or []

        results: list[RomEntry] = []
        for doc in docs[:8]:
            ident = doc.get("identifier", "")
            if not ident:
                continue
            try:
                files = self._get_item_files(ident)
            except Exception:
                continue
            if not files:
                continue
            # Take up to 4 matching ROM/archive files per item
            matched = [f for f in files if (not ql or ql.lower() in f["name"].lower())] or files
            for f in matched[:4]:
                nm = f["name"]
                base = os.path.basename(nm)
                sz = f["size"]
                dl_url = f"https://archive.org/download/{urllib.parse.quote(ident)}/{urllib.parse.quote(nm)}"
                results.append(RomEntry(
                    provider_id=self.provider_id,
                    title=os.path.splitext(base)[0],
                    console=muos_dir,
                    filename=base,
                    download_url=dl_url,
                    size_bytes=sz,
                    size_label=fmt_bytes(sz),
                    thumb_url=f"https://archive.org/services/img/{urllib.parse.quote(ident)}",
                    developer=str(doc.get("creator") or f"archive.org/{ident}"),
                    description=str(doc.get("title") or ident),
                ))
            if len(results) >= 24:
                break

        return results[:24], len(docs) >= 12
