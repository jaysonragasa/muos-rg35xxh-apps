#!/usr/bin/env python3
"""Data Models & Anbernic muOS ROM Folder Mapping."""

from dataclasses import dataclass, field
import os
import re

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE_DIR = os.path.join(APP_DIR, "cache")
CUSTOM_SITES_PATH = os.path.join(APP_DIR, "custom_sites.json")

ARCHIVE_EXTS = (".zip", ".7z", ".rar", ".tar", ".tgz", ".tar.gz", ".tar.bz2", ".tar.xz")

# Systems where emulators expect .zip ROMs directly (do not auto-extract .zip by default!)
KEEP_ZIP_SYSTEMS = frozenset(("VARCADE", "NEOGEO", "FBA", "MAME", "ARCADE"))

# Canonical console map -> preferred muOS folder candidates (first existing folder wins)
CONSOLE_FOLDER_PREFS = {
    "GBA":     ("GBA",),
    "SFC":     ("SFC", "SNES"),
    "SNES":    ("SFC", "SNES"),
    "NES":     ("NES", "FC"),
    "FC":      ("FC", "NES"),
    "GB":      ("GB",),
    "GBC":     ("GBC", "GB"),
    "MD":      ("MD", "GENESIS", "MEGADRIVE"),
    "GG":      ("GG",),
    "PCE":     ("PCE",),
    "PCECD":   ("PCECD", "PCE"),
    "PS":      ("PS", "PSX"),
    "NEOGEO":  ("NEOGEO", "VARCADE"),
    "ARCADE":  ("VARCADE", "NEOGEO", "FBA", "MAME"),
    "VARCADE": ("VARCADE", "FBA", "MAME"),
    "NDS":     ("NDS",),
    "N64":     ("N64",),
    "PSP":     ("PSP",),
}


def detect_rom_root() -> str:
    for p in ("/mnt/union/ROMS", "/mnt/mmc/ROMS", "/mnt/sdcard/ROMS"):
        if os.path.isdir(p):
            return p
    return "/mnt/mmc/ROMS"


def resolve_dest_folder(console_code: str) -> str:
    """Resolve console code (e.g. 'GBA', 'SNES', 'ARCADE') to the user's real muOS ROM dir."""
    root = detect_rom_root()
    code = (console_code or "GBA").upper().strip()
    prefs = CONSOLE_FOLDER_PREFS.get(code, (code,))
    for cand in prefs:
        full = os.path.join(root, cand)
        if os.path.isdir(full):
            return full
    # Fallback to first preferred folder name (created on demand when downloading)
    return os.path.join(root, prefs[0])


def sanitize_filename(name: str) -> str:
    clean = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    return clean or "downloaded_rom.bin"


def fmt_bytes(n: int) -> str:
    if n <= 0:
        return ""
    val = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if val < 1024.0 or unit == "GB":
            return f"{val:.0f} {unit}" if unit == "B" else f"{val:.1f} {unit}"
        val /= 1024.0
    return f"{n} B"


def is_archive_path(path: str) -> bool:
    low = (path or "").lower()
    return any(low.endswith(ext) for ext in ARCHIVE_EXTS)


@dataclass
class ConsoleOption:
    code: str          # Provider-specific console key (e.g. "GBA", "SNES", "ARCADE")
    label: str         # Display name (e.g. "Game Boy Advance")
    muos_folder: str   # Target muOS folder hint (e.g. "GBA", "SFC", "VARCADE")


@dataclass
class RomEntry:
    provider_id: str
    title: str
    console: str              # muOS folder hint ("GBA", "NES", "GB", "SFC", "VARCADE", ...)
    filename: str
    download_url: str
    size_bytes: int = 0
    size_label: str = ""
    thumb_url: str = ""
    developer: str = ""
    description: str = ""
    extra: dict = field(default_factory=dict)

    @property
    def is_compressed(self) -> bool:
        return is_archive_path(self.filename)


@dataclass
class DownloadRecord:
    title: str
    console: str
    local_path: str
    extracted: bool = False
    extracted_files: list[str] = field(default_factory=list)
    status: str = "Saved"
