#!/usr/bin/env python3
"""
Custom Open HTTP Directory Provider (custom_sites.json):
  - Lets users add any open HTTP/HTTPS ROM directory index (Apache/Nginx/rclone/NAS)
    without writing code!
  - Parses standard HTML <a href="...(.zip|.7z|.rar|.gba|.nes|...)"> links automatically.
"""

import html as html_mod
import json
import os
import re
import urllib.parse
import urllib.request

from core.models import CUSTOM_SITES_PATH, ConsoleOption, RomEntry
from providers.base import BaseRomProvider, RomProviderRegistry

HDR = {"User-Agent": "Anbernic-RomDownloader/1.0"}
VALID_EXTS = (
    ".zip", ".7z", ".rar", ".gba", ".nes", ".sfc", ".smc", ".gb", ".gbc",
    ".md", ".gen", ".gg", ".sms", ".pce", ".chd", ".iso", ".pbp", ".nds", ".n64", ".z64",
)


def ensure_sample_custom_sites():
    if os.path.isfile(CUSTOM_SITES_PATH):
        return
    sample = {
        "note": "Add any open HTTP/HTTPS directory index URLs here (no login/CAPTCHA).",
        "sources": [
            {
                "code": "HOME_GBA",
                "label": "Custom GBA (Edit custom_sites.json)",
                "muos_folder": "GBA",
                "url": "",
            }
        ],
    }
    try:
        with open(CUSTOM_SITES_PATH, "w", encoding="utf-8") as f:
            json.dump(sample, f, indent=2)
    except OSError:
        pass


@RomProviderRegistry.register
class CustomHttpProvider(BaseRomProvider):
    provider_id = "custom_http"
    display_name = "Custom HTTP Sites"
    subtitle = "Edit custom_sites.json to add open HTTP directories / NAS"

    def __init__(self):
        ensure_sample_custom_sites()
        self._dir_cache: dict[str, list[tuple[str, str]]] = {}

    def _load_sources(self) -> list[dict]:
        try:
            with open(CUSTOM_SITES_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            return [s for s in data.get("sources", []) if isinstance(s, dict)]
        except Exception:
            return []

    def list_consoles(self) -> list[ConsoleOption]:
        srcs = self._load_sources()
        if not srcs:
            return [ConsoleOption("NONE", "Edit custom_sites.json", "GBA")]
        return [
            ConsoleOption(s.get("code", f"S{i}"), s.get("label", "Custom"), s.get("muos_folder", "GBA"))
            for i, s in enumerate(srcs)
        ]

    def browse(self, console_code: str, query: str = "", page: int = 1) -> tuple[list[RomEntry], bool]:
        srcs = self._load_sources()
        src = next((s for s in srcs if s.get("code") == console_code), None)
        if not src or not src.get("url"):
            return [], False

        base_url = src["url"].rstrip("/") + "/"
        if base_url not in self._dir_cache:
            req = urllib.request.Request(base_url, headers=HDR)
            with urllib.request.urlopen(req, timeout=15) as resp:
                body = resp.read().decode("utf-8", "ignore")
            links = []
            for href in re.findall(r'href="([^"]+)"', body, re.I):
                if href.startswith(("?", "/", "http://", "https://")) and not href.startswith(base_url):
                    if not href.startswith("http"):
                        continue
                full = urllib.parse.urljoin(base_url, html_mod.unescape(href))
                fname = urllib.parse.unquote(os.path.basename(urllib.parse.urlparse(full).path))
                if fname and fname.lower().endswith(VALID_EXTS):
                    links.append((fname, full))
            self._dir_cache[base_url] = sorted(dict(links).items(), key=lambda x: x[0].lower())

        ql = (query or "").strip().lower()
        muos_dir = src.get("muos_folder", "GBA")
        entries = []
        for fname, full in self._dir_cache[base_url]:
            if ql and ql not in fname.lower():
                continue
            entries.append(RomEntry(
                provider_id=self.provider_id,
                title=os.path.splitext(fname)[0],
                console=muos_dir,
                filename=fname,
                download_url=full,
                size_label=os.path.splitext(fname)[1].upper().lstrip("."),
                developer=urllib.parse.urlparse(base_url).netloc,
                description=f"Open HTTP directory: {src.get('label', '')}",
            ))
        per_page = 24
        start = (max(1, page) - 1) * per_page
        return entries[start:start + per_page], (start + per_page) < len(entries)
