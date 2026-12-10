#!/usr/bin/env python3
"""
Internet Archive Open Collections Provider (archive.org):
  - Browses verified open public ROM archives (e.g. Fightcade Arcade 159 ZIPs)
    AND performs fast parallel live search across public archive.org items!
  - Uses ThreadPoolExecutor to fetch item file indexes in parallel (~2-3s instead of ~25s).
  - Filters out private/login-locked files and prioritizes console-appropriate extensions.
"""

import concurrent.futures
import json
import os
import urllib.parse
import urllib.request

from core.models import CACHE_DIR, ConsoleOption, RomEntry, fmt_bytes
from providers.base import BaseRomProvider, RomProviderRegistry

HDR = {"User-Agent": "Anbernic-RomDownloader/1.0"}

CONSOLE_SPECS = [
    ConsoleOption("ARCADE", "Arcade / Fightcade",   "VARCADE"),
    ConsoleOption("GBA",    "Game Boy Advance",     "GBA"),
    ConsoleOption("SFC",    "SNES / Super Famicom", "SFC"),
    ConsoleOption("NES",    "NES / Famicom",        "NES"),
    ConsoleOption("GB",     "Game Boy / GBC",       "GB"),
    ConsoleOption("MD",     "Mega Drive / Genesis", "MD"),
    ConsoleOption("PS",     "PlayStation (PS1)",    "PS"),
    ConsoleOption("PCE",    "PC Engine",            "PCE"),
    ConsoleOption("GG",     "Game Gear",            "GG"),
]

CURATED_ITEMS = {
    "ARCADE": [("fightcaderoms", "VARCADE")],
}

# Preferred file extensions per console so GBA search doesn't return GameCube ISOs!
CONSOLE_EXTS = {
    "ARCADE": (".zip", ".7z"),
    "GBA":    (".gba", ".zip", ".7z", ".rar"),
    "SFC":    (".sfc", ".smc", ".zip", ".7z", ".rar"),
    "NES":    (".nes", ".zip", ".7z", ".rar"),
    "GB":     (".gb", ".gbc", ".zip", ".7z", ".rar"),
    "MD":     (".md", ".gen", ".smd", ".zip", ".7z", ".rar"),
    "PS":     (".chd", ".pbp", ".zip", ".7z", ".rar", ".iso", ".bin", ".cue"),
    "PCE":    (".pce", ".chd", ".zip", ".7z", ".rar"),
    "GG":     (".gg", ".zip", ".7z", ".rar"),
}

# Max single-file size cap (avoids returning 8 GB full-library packs for single-game searches)
CONSOLE_MAX_MB = {
    "ARCADE": 120,
    "GBA":    64,
    "SFC":    32,
    "NES":    16,
    "GB":     16,
    "MD":     24,
    "PS":     900,
    "PCE":    600,
    "GG":     16,
}

SEARCH_HINTS = {
    "ARCADE": '("arcade" OR "fbneo" OR "neogeo" OR "mame")',
    "GBA":    '("game boy advance" OR "gba")',
    "SFC":    '("super nintendo" OR "snes" OR "super famicom")',
    "NES":    '("nintendo entertainment system" OR "nes" OR "famicom")',
    "GB":     '("game boy" OR "game boy color" OR "gbc")',
    "MD":     '("sega genesis" OR "mega drive")',
    "PS":     '("playstation" OR "psx" OR "ps1")',
    "PCE":    '("pc engine" OR "turbografx")',
    "GG":     '("game gear")',
}

ALL_VALID_EXTS = (
    ".zip", ".7z", ".rar", ".gba", ".nes", ".sfc", ".smc", ".gb", ".gbc",
    ".md", ".gen", ".smd", ".gg", ".sms", ".pce", ".chd", ".iso", ".pbp", ".bin", ".cue",
)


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
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8", "ignore"))

        files = []
        for f in data.get("result", []) or []:
            nm = f.get("name", "")
            if not nm or nm.startswith("__") or f.get("private") == "true":
                continue
            if not nm.lower().endswith(ALL_VALID_EXTS):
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

        # 1. Fast local-cached curated collection browse for Arcade
        curated = CURATED_ITEMS.get(console_code, [])
        if curated:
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

        # 2. Fast parallel live search across public Archive.org software items!
        hint = SEARCH_HINTS.get(console_code, f'"{console_code}"')
        if ql:
            q_expr = f'mediatype:software AND {hint} AND ({ql})'
        else:
            q_expr = f'mediatype:software AND {hint}'

        params = [
            ("q", q_expr),
            ("fl[]", "identifier"),
            ("fl[]", "title"),
            ("fl[]", "creator"),
            ("sort[]", "downloads desc"),
            ("rows", "14"),
            ("page", str(max(1, page))),
            ("output", "json"),
        ]
        u = "https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(u, headers=HDR)
        with urllib.request.urlopen(req, timeout=12) as resp:
            data = json.loads(resp.read().decode("utf-8", "ignore"))
        docs = [d for d in (data.get("response", {}).get("docs", []) or []) if d.get("identifier")]

        # Fetch up to 10 item file indexes IN PARALLEL (5-8x faster than serial!)
        target_docs = docs[:10]

        def _fetch_doc(doc):
            try:
                return doc, self._get_item_files(doc["identifier"])
            except Exception:
                return doc, []

        fetched = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            fetched = list(pool.map(_fetch_doc, target_docs))

        allowed_exts = CONSOLE_EXTS.get(console_code, ALL_VALID_EXTS)
        max_bytes = CONSOLE_MAX_MB.get(console_code, 128) * 1024 * 1024
        ql_low = ql.lower()

        results: list[RomEntry] = []
        for doc, files in fetched:
            if not files:
                continue
            ident = doc["identifier"]
            # Prefer console-matching extensions & reasonable single-game sizes
            good = [
                f for f in files
                if f["name"].lower().endswith(allowed_exts)
                and (f["size"] == 0 or f["size"] <= max_bytes)
            ]
            if not good:
                continue
            # Prefer files whose filename matches the search term, otherwise top 3 files in item
            if ql_low:
                matched = [f for f in good if ql_low in f["name"].lower()] or good[:2]
            else:
                matched = good[:3]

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

        return results[:24], len(docs) >= 14
