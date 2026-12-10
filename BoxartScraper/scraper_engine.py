#!/usr/bin/env python3
"""
Libretro Thumbnails Boxart Scraper & muOS Friendly ROM Name Cleaner.

- Scans all ROM folders in /mnt/union/ROMS (or /mnt/mmc/ROMS) with muOS core assignments
- Downloads official PNG Boxarts from GitHub libretro-thumbnails (100% free, no API key!)
  directly into /mnt/mmc/MUOS/info/catalogue/<Catalogue>/box/<stem>.png
- Cleans messy ROM names (strips region/rev tags, fixes ', The', resolves arcade names)
  non-destructively into /mnt/mmc/MUOS/info/name/global.json so saves & configs stay intact!
"""

import json
import os
import re
import threading
import urllib.parse
import urllib.request

CORE_INFO_ROOT = "/opt/muos/share/info/core"
CATALOGUE_ROOT = "/mnt/mmc/MUOS/info/catalogue"
NAME_GLOBAL    = "/mnt/mmc/MUOS/info/name/global.json"
CACHE_DIR      = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache")

ROM_SKIP_EXTS = {
    ".cfg", ".srm", ".sav", ".state", ".txt", ".nfo", ".xml", ".db",
    ".png", ".jpg", ".jpeg", ".bmp", ".webp", ".gif", ".mp4", ".ini",
    ".log", ".bak", ".tmp", ".rtc", ".oops", ".opt", ".remap", ".cht",
}

# Map muOS catalogue / folder names -> official GitHub libretro-thumbnails repos (ordered by priority)
SYSTEM_TO_REPOS = {
    "Nintendo Game Boy Advance": ["Nintendo_-_Game_Boy_Advance"],
    "GBA":                       ["Nintendo_-_Game_Boy_Advance"],
    "Nintendo SNES - SFC":       ["Nintendo_-_Super_Nintendo_Entertainment_System"],
    "SFC":                       ["Nintendo_-_Super_Nintendo_Entertainment_System"],
    "SNES":                      ["Nintendo_-_Super_Nintendo_Entertainment_System"],
    "Nintendo NES - Famicom":    ["Nintendo_-_Nintendo_Entertainment_System"],
    "NES":                       ["Nintendo_-_Nintendo_Entertainment_System"],
    "FC":                        ["Nintendo_-_Nintendo_Entertainment_System"],
    "Nintendo Game Boy":         ["Nintendo_-_Game_Boy", "Nintendo_-_Game_Boy_Color"],
    "GB":                        ["Nintendo_-_Game_Boy", "Nintendo_-_Game_Boy_Color"],
    "Nintendo Game Boy Color":   ["Nintendo_-_Game_Boy_Color", "Nintendo_-_Game_Boy"],
    "GBC":                       ["Nintendo_-_Game_Boy_Color", "Nintendo_-_Game_Boy"],
    "Nintendo N64":              ["Nintendo_-_Nintendo_64"],
    "N64":                       ["Nintendo_-_Nintendo_64"],
    "Nintendo DS":               ["Nintendo_-_Nintendo_DS"],
    "NDS":                       ["Nintendo_-_Nintendo_DS"],
    "Sega Game Gear":            ["Sega_-_Game_Gear"],
    "GG":                        ["Sega_-_Game_Gear"],
    "Sega Mega Drive - Genesis": ["Sega_-_Mega_Drive_-_Genesis"],
    "MD":                        ["Sega_-_Mega_Drive_-_Genesis"],
    "Sega Master System":        ["Sega_-_Master_System_-_Mark_III"],
    "SMS":                       ["Sega_-_Master_System_-_Mark_III"],
    "Sony PlayStation":          ["Sony_-_PlayStation"],
    "PS":                        ["Sony_-_PlayStation"],
    "PSX":                       ["Sony_-_PlayStation"],
    "Sony PlayStation Portable": ["Sony_-_PlayStation_Portable"],
    "PSP":                       ["Sony_-_PlayStation_Portable"],
    "SNK Neo Geo":               ["SNK_-_Neo_Geo", "FBNeo_-_Arcade_Games", "SNK_-_Neo_Geo_Pocket_Color"],
    "NEOGEO":                    ["SNK_-_Neo_Geo", "FBNeo_-_Arcade_Games", "SNK_-_Neo_Geo_Pocket_Color"],
    "SNK Neo Geo CD":            ["SNK_-_Neo_Geo_CD", "SNK_-_Neo_Geo"],
    "NEC PC Engine":             ["NEC_-_PC_Engine_-_TurboGrafx_16"],
    "PCE":                       ["NEC_-_PC_Engine_-_TurboGrafx_16"],
    "NEC PC Engine CD":          ["NEC_-_PC_Engine_CD_-_TurboGrafx-CD", "NEC_-_PC_Engine_-_TurboGrafx_16"],
    "PCECD":                     ["NEC_-_PC_Engine_CD_-_TurboGrafx-CD", "NEC_-_PC_Engine_-_TurboGrafx_16"],
    "Arcade":                    ["FBNeo_-_Arcade_Games", "MAME"],
    "VARCADE":                   ["FBNeo_-_Arcade_Games", "MAME"],
    "FBA":                       ["FBNeo_-_Arcade_Games", "MAME"],
    "MAME":                      ["MAME", "FBNeo_-_Arcade_Games"],
}

# Common arcade / MAME shortname expansions for crisp display names & matching
ARCADE_NAMES = {
    "twineagl": "Twin Eagle - Revenge Joe's Brother",
    "mslug":    "Metal Slug - Super Vehicle-001",
    "mslug2":   "Metal Slug 2",
    "mslug3":   "Metal Slug 3",
    "mslugx":   "Metal Slug X",
    "kof98":    "The King of Fighters '98",
    "kof99":    "The King of Fighters '99",
    "garou":    "Garou - Mark of the Wolves",
    "samsho":   "Samurai Shodown",
    "sf2":      "Street Fighter II",
    "sf2ce":    "Street Fighter II - Champion Edition",
    "dino":     "Cadillacs and Dinosaurs",
    "ffight":   "Final Fight",
    "1942":     "1942",
    "1943":     "1943 - The Battle of Midway",
    "pacman":   "Pac-Man",
    "galaga":   "Galaga",
    "dkong":    "Donkey Kong",
    "aerofgt":  "Aero Fighters",
    "sonicwi2": "Aero Fighters 2",
    "sonicwi3": "Aero Fighters 3",
}


def _read_lines(path: str) -> list[str]:
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            return [ln.rstrip("\r\n") for ln in f]
    except OSError:
        return []


def clean_rom_name(raw_stem: str) -> str:
    """Clean a messy ROM filename into a crisp display title (e.g. strips (USA), (V1.1), fixes ', The')."""
    s = raw_stem.strip()
    if s.lower() in ARCADE_NAMES:
        return ARCADE_NAMES[s.lower()]
    # Normalize underscores to spaces if no spaces present
    if "_" in s and " " not in s:
        s = s.replace("_", " ")
    # Remove trailing region/rev/dump parentheticals and brackets: (USA), (U), (EU), (V1.1), [!]
    s = re.sub(r"\s*[\(\[][^\)\]]*[\)\]]", "", s)
    # Remove leftover dangling punctuation / extra whitespace
    s = re.sub(r"\s*~\s*", " - ", s)
    s = re.sub(r"\s+", " ", s).strip(" -_,")
    # Fix inverted trailing articles: "King of Fighters '99, The" -> "The King of Fighters '99"
    m = re.match(r"^(.+),\s*(The|A|An)$", s, flags=re.IGNORECASE)
    if m:
        s = f"{m.group(2).title()} {m.group(1).strip()}"
    # Clean stray trailing comma (e.g., "King of Fighters '95,")
    s = s.rstrip(", ").strip()
    return s or raw_stem


def _libretro_sanitize(name: str) -> str:
    return re.sub(r'[&*/:`<>?\\|"]', "_", name)


def _norm_tokens(s: str) -> list[str]:
    s = clean_rom_name(s).lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return [t for t in s.split() if t and t not in ("the", "a", "an", "of")]


def _region_bonus(fname: str) -> float:
    fl = fname.lower()
    if "(usa, europe)" in fl or "(world)" in fl:
        return 0.06
    if "(usa)" in fl or "(u)" in fl:
        return 0.05
    if "(europe)" in fl or "(eu)" in fl:
        return 0.03
    if "(japan, usa)" in fl:
        return 0.04
    if "(japan)" in fl:
        return 0.01
    return 0.0


def scan_all_roms() -> list[dict]:
    """Scan all ROMs on the Anbernic along with their muOS catalogue & existing boxart status."""
    rom_root = "/mnt/union/ROMS" if os.path.isdir("/mnt/union/ROMS") else (
        "/mnt/mmc/ROMS" if os.path.isdir("/mnt/mmc/ROMS") else "/mnt/sdcard/ROMS"
    )
    if not os.path.isdir(rom_root):
        return []
    out = []
    try:
        subdirs = sorted([d for d in os.listdir(rom_root)
                          if not d.startswith(".") and os.path.isdir(os.path.join(rom_root, d))],
                         key=lambda x: x.lower())
    except OSError:
        return []

    for sd in subdirs:
        sdir = os.path.join(rom_root, sd)
        cdir = os.path.join(CORE_INFO_ROOT, sd)
        ccfg = _read_lines(os.path.join(cdir, "core.cfg"))
        cat_nm = ccfg[2] if len(ccfg) > 2 else (ccfg[1] if len(ccfg) > 1 else sd)
        try:
            raw_files = sorted(os.listdir(sdir), key=lambda x: x.lower())
        except OSError:
            continue
        cue_stems = {os.path.splitext(fn)[0].lower() for fn in raw_files if fn.lower().endswith(".cue")}
        for fn in raw_files:
            if fn.startswith("."):
                continue
            fp = os.path.join(sdir, fn)
            if not os.path.isfile(fp):
                continue
            stem, ext = os.path.splitext(fn)
            el = ext.lower()
            if el in ROM_SKIP_EXTS:
                continue
            if el == ".bin" and stem.lower() in cue_stems:
                continue
            gcfg = _read_lines(os.path.join(cdir, stem + ".cfg"))
            g_cat = gcfg[3] if len(gcfg) > 3 and gcfg[3] else cat_nm
            if not g_cat and el == ".sh":
                g_cat = "External - Ports"
            box_path = os.path.join(CATALOGUE_ROOT, g_cat, "box", stem + ".png")
            out.append({
                "stem": stem,
                "filename": fn,
                "folder": sd,
                "catalogue": g_cat,
                "clean_name": clean_rom_name(stem),
                "box_path": box_path,
                "has_box": os.path.isfile(box_path),
            })
    return out


def apply_clean_names(roms: list[dict]) -> int:
    """Merge non-destructive cleaned display names into /mnt/mmc/MUOS/info/name/global.json."""
    existing = {}
    try:
        if os.path.isfile(NAME_GLOBAL):
            with open(NAME_GLOBAL, "r", encoding="utf-8", errors="ignore") as f:
                d = json.load(f)
            if isinstance(d, dict):
                existing = d
    except Exception:
        existing = {}

    updated = 0
    for r in roms:
        stem = r["stem"]
        cn = r["clean_name"]
        if cn and cn != stem and existing.get(stem) != cn:
            existing[stem] = cn
            updated += 1

    os.makedirs(os.path.dirname(NAME_GLOBAL), exist_ok=True)
    tmp = NAME_GLOBAL + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(existing, f, indent=2, ensure_ascii=False)
    os.replace(tmp, NAME_GLOBAL)
    return updated


class BoxartScraperEngine:
    """Async multi-tier Libretro Thumbnails boxart downloader with disk index cache."""

    def __init__(self):
        self.lock = threading.Lock()
        self.running = False
        self.stop_req = False
        self.total = 0
        self.done = 0
        self.found = 0
        self.skipped = 0
        self.failed = 0
        self.names_cleaned = 0
        self.current_label = "Ready to scan"
        self.last_image_path = ""
        self.last_image_title = ""
        self.logs = []
        self.downloaded_ids = set()  # {(folder, stem)} downloaded during this session
        self._repo_index_cache = {}  # repo_name -> list[str] (Named_Boxarts filenames)

    def _log(self, msg: str):
        with self.lock:
            self.logs.append(msg)
            if len(self.logs) > 80:
                del self.logs[:-80]

    def snapshot(self) -> dict:
        with self.lock:
            return {
                "running": self.running,
                "total": self.total,
                "done": self.done,
                "found": self.found,
                "skipped": self.skipped,
                "failed": self.failed,
                "names_cleaned": self.names_cleaned,
                "current_label": self.current_label,
                "last_image_path": self.last_image_path,
                "last_image_title": self.last_image_title,
                "logs": list(self.logs[-14:]),
                "downloaded_ids": set(self.downloaded_ids),
            }

    def stop(self):
        self.stop_req = True

    def _http_get(self, url: str, timeout: float = 12.0) -> bytes | None:
        req = urllib.request.Request(url, headers={"User-Agent": "Anbernic-Win8-BoxartScraper/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if resp.status == 200:
                    return resp.read()
        except Exception:
            return None
        return None

    def _get_repo_boxarts(self, repo: str) -> list[str]:
        if repo in self._repo_index_cache:
            return self._repo_index_cache[repo]
        os.makedirs(CACHE_DIR, exist_ok=True)
        cfile = os.path.join(CACHE_DIR, f"{repo}.json")
        if os.path.isfile(cfile):
            try:
                with open(cfile, "r", encoding="utf-8") as f:
                    arr = json.load(f)
                if isinstance(arr, list) and arr:
                    self._repo_index_cache[repo] = arr
                    return arr
            except Exception:
                pass

        # Fetch tree list ONCE from GitHub API and cache locally on SD card!
        self._log(f"Indexing {repo.replace('_', ' ')}...")
        url = f"https://api.github.com/repos/libretro-thumbnails/{repo}/git/trees/master?recursive=1"
        raw = self._http_get(url, timeout=18.0)
        names = []
        if raw:
            try:
                data = json.loads(raw.decode("utf-8", "ignore"))
                for item in data.get("tree", []):
                    p = item.get("path", "")
                    if p.startswith("Named_Boxarts/") and p.endswith(".png"):
                        names.append(p[len("Named_Boxarts/"):])
            except Exception:
                pass
        if names:
            try:
                with open(cfile, "w", encoding="utf-8") as f:
                    json.dump(names, f)
            except Exception:
                pass
        self._repo_index_cache[repo] = names
        return names

    def _download_exact(self, repo: str, png_name: str, dest_path: str) -> bool:
        enc = urllib.parse.quote(png_name, safe="")
        url = f"https://raw.githubusercontent.com/libretro-thumbnails/{repo}/master/Named_Boxarts/{enc}"
        data = self._http_get(url, timeout=12.0)
        if data and data[:8] == b"\x89PNG\r\n\x1a\n":
            os.makedirs(os.path.dirname(dest_path), exist_ok=True)
            tmp = dest_path + ".tmp"
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, dest_path)
            return True
        return False

    def _direct_candidates(self, stem: str, clean: str) -> list[str]:
        s_san = _libretro_sanitize(stem)
        cands = [f"{s_san}.png"]
        # Normalize common short region tags like (EU) -> (Europe), (U) -> (USA), missing space before (
        norm = re.sub(r"(?<!\s)\(", " (", s_san)
        norm = norm.replace("(EU)", "(Europe)").replace("(U)", "(USA)").replace("(J)", "(Japan)")
        norm = re.sub(r"\s*\(V\d+\.\d+\)", "", norm, flags=re.IGNORECASE).strip()
        if norm + ".png" not in cands:
            cands.append(norm + ".png")
        c_san = _libretro_sanitize(clean)
        for reg in ("(USA)", "(USA, Europe)", "(World)", "(Europe)", "(Japan, USA)"):
            cand = f"{c_san} {reg}.png"
            if cand not in cands:
                cands.append(cand)
        if f"{c_san}.png" not in cands:
            cands.append(f"{c_san}.png")
        return cands

    def _fuzzy_match(self, stem: str, clean: str, index_list: list[str]) -> str | None:
        if not index_list:
            return None
        q_toks = set(_norm_tokens(clean))
        if not q_toks:
            q_toks = set(_norm_tokens(stem))
        if not q_toks:
            return None
        q_str = " ".join(sorted(q_toks))
        q_joined = "".join(_norm_tokens(clean) or _norm_tokens(stem))

        best_name = None
        best_score = 0.0
        for fn in index_list:
            base = fn[:-4] if fn.lower().endswith(".png") else fn
            t_list = _norm_tokens(base)
            if not t_list:
                continue
            t_toks = set(t_list)
            inter = len(q_toks & t_toks)
            if inter == 0:
                # Handle compound-word differences (e.g. "Battletank" vs "Battle Tank" or "Garry Kitchen's Battletank")
                t_joined = "".join(t_list)
                if len(q_joined) >= 5 and (q_joined == t_joined or q_joined in t_joined or t_joined in q_joined):
                    ratio = min(len(q_joined), len(t_joined)) / float(max(len(q_joined), len(t_joined)))
                    score = 0.60 + 0.35 * ratio + _region_bonus(base)
                    if score > best_score:
                        best_score = score
                        best_name = fn
                continue
            # Balanced precision + recall (Jaccard + recall bias so exact title beats sequels)
            jacc = inter / float(len(q_toks | t_toks))
            rec = inter / float(len(q_toks))
            prec = inter / float(len(t_toks))
            score = 0.55 * jacc + 0.25 * rec + 0.20 * prec + _region_bonus(base)
            # Bonus for exact normalized title match
            if " ".join(sorted(t_toks)) == q_str:
                score += 0.35
            if score > best_score:
                best_score = score
                best_name = fn

        return best_name if best_score >= 0.62 else None

    def scrape_one(self, rom: dict) -> tuple[bool, str]:
        repos = SYSTEM_TO_REPOS.get(rom["catalogue"]) or SYSTEM_TO_REPOS.get(rom["folder"]) or []
        if not repos:
            return False, "No Libretro repo for system"

        # Tier 1: Fast direct URL hits (0 API calls!)
        for repo in repos:
            for cand in self._direct_candidates(rom["stem"], rom["clean_name"]):
                if self.stop_req:
                    return False, "Stopped"
                if self._download_exact(repo, cand, rom["box_path"]):
                    return True, cand[:-4]

        # Tier 2: Cached GitHub tree index + smart fuzzy matcher!
        for repo in repos:
            if self.stop_req:
                return False, "Stopped"
            idx = self._get_repo_boxarts(repo)
            hit = self._fuzzy_match(rom["stem"], rom["clean_name"], idx)
            if hit and self._download_exact(repo, hit, rom["box_path"]):
                return True, hit[:-4]

        return False, "No boxart match"

    def start_async(self, roms: list[dict], overwrite: bool = False, clean_names: bool = True, on_done=None):
        if self.running:
            return
        self.stop_req = False
        self.running = True
        with self.lock:
            self.total = len(roms)
            self.done = 0
            self.found = 0
            self.skipped = 0
            self.failed = 0
            self.names_cleaned = 0
            self.current_label = "Starting scrape..."
            self.logs = [f"Queued {len(roms)} ROM(s) across library"]

        def _worker():
            try:
                if clean_names and roms:
                    n_cl = apply_clean_names(roms)
                    with self.lock:
                        self.names_cleaned = n_cl
                    self._log(f"Cleaned {n_cl} display name(s) in global.json")

                for rom in roms:
                    if self.stop_req:
                        self._log("Stopped by user")
                        break
                    with self.lock:
                        self.current_label = f"[{rom['folder']}] {rom['clean_name']}"

                    if rom["has_box"] and not overwrite:
                        with self.lock:
                            self.skipped += 1
                            self.done += 1
                            self.last_image_path = rom["box_path"]
                            self.last_image_title = rom["clean_name"]
                        continue

                    ok, info = self.scrape_one(rom)
                    with self.lock:
                        self.done += 1
                        if ok:
                            self.found += 1
                            rom["has_box"] = True
                            self.downloaded_ids.add((rom["folder"], rom["stem"]))
                            self.last_image_path = rom["box_path"]
                            self.last_image_title = rom["clean_name"]
                        else:
                            self.failed += 1
                    self._log(f"{'OK ' if ok else '---'} [{rom['folder']}] {rom['clean_name']}")
            finally:
                with self.lock:
                    self.running = False
                    self.current_label = (
                        f"Complete! {self.found} downloaded, {self.skipped} existing, {self.failed} missing"
                    )
                if on_done:
                    on_done()

        threading.Thread(target=_worker, daemon=True).start()

    def scrape_single_async(self, rom: dict, clean_names: bool = True, on_done=None):
        """Scrape boxart (and optionally clean display name) for ONE single ROM only."""
        if self.running or not rom:
            return
        self.stop_req = False
        self.running = True
        with self.lock:
            self.total = 1
            self.done = 0
            self.current_label = f"Scraping [{rom['folder']}] {rom['clean_name']}..."
        self._log(f"Single scrape: [{rom['folder']}] {rom['clean_name']}")

        def _worker():
            ok = False
            info = ""
            try:
                if clean_names:
                    apply_clean_names([rom])
                ok, info = self.scrape_one(rom)
                with self.lock:
                    self.done = 1
                    if ok:
                        self.found += 1
                        rom["has_box"] = True
                        self.downloaded_ids.add((rom["folder"], rom["stem"]))
                        self.last_image_path = rom["box_path"]
                        self.last_image_title = rom["clean_name"]
                        self.current_label = f"Downloaded: {rom['clean_name']}"
                    else:
                        self.current_label = f"Not found ({info}): {rom['clean_name']}"
                self._log(f"{'OK ' if ok else '---'} [{rom['folder']}] {rom['clean_name']} ({info})")
            finally:
                with self.lock:
                    self.running = False
                if on_done:
                    on_done(rom, ok, info)

        threading.Thread(target=_worker, daemon=True).start()
