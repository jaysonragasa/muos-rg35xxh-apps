#!/usr/bin/env python3
"""Windows 8 Xbox Games Library (Native muOS ROM Launching + Core/Governor/Control/Tag Options)."""

import json
import os

from apps.base import BaseMetroApp, MetroAppRegistry, draw_metro_header
from metro_gfx import SCREEN_W, SCREEN_H

ROM_SKIP_EXTS = {
    ".cfg", ".srm", ".sav", ".state", ".txt", ".nfo", ".xml", ".db",
    ".png", ".jpg", ".jpeg", ".bmp", ".webp", ".gif", ".mp4", ".ini",
    ".log", ".bak", ".tmp", ".rtc", ".oops", ".opt", ".remap", ".cht",
}
CORE_INFO_ROOT = "/opt/muos/share/info/core"
ASSIGN_ROOT    = "/opt/muos/share/info/assign"
CATALOGUE_ROOT = "/mnt/mmc/MUOS/info/catalogue"
NAME_GLOBAL    = "/mnt/mmc/MUOS/info/name/global.json"
TAG_TXT_PATH   = "/mnt/mmc/MUOS/info/name/tag.txt"

TAG_COLORS = {
    "Completed":    (0, 168, 84),
    "In Progress":  (27, 161, 226),
    "Backlog":      (240, 163, 10),
    "Cursed":       (196, 40, 56),
    "Homebrew":     (142, 68, 173),
    "Romhack":      (218, 92, 40),
    "Translated":   (0, 171, 169),
    "Replay":       (80, 180, 48),
    "Abandoned":    (110, 118, 130),
}


def _read_lines(path: str) -> list[str]:
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            return [ln.rstrip("\r\n") for ln in f]
    except OSError:
        return []


def _load_friendly_names() -> dict:
    try:
        if os.path.isfile(NAME_GLOBAL):
            with open(NAME_GLOBAL, "r", encoding="utf-8", errors="ignore") as f:
                d = json.load(f)
            if isinstance(d, dict):
                return d
    except Exception:
        pass
    return {}


def _load_available_govs() -> list[str]:
    try:
        with open("/sys/devices/system/cpu/cpu0/cpufreq/scaling_available_governors", "r") as f:
            g = [x.strip() for x in f.read().split() if x.strip()]
            if g:
                return g
    except OSError:
        pass
    return ["ondemand", "performance", "schedutil", "powersave", "interactive", "conservative"]


def _load_available_tags() -> list[str]:
    lns = [x.strip() for x in _read_lines(TAG_TXT_PATH) if x.strip()]
    if lns:
        out = []
        for x in lns:
            if x not in out:
                out.append(x)
        if "None" not in out:
            out.insert(0, "None")
        return out
    return ["None", "Completed", "In Progress", "Backlog", "Homebrew", "Romhack", "Translated", "Replay", "Cursed"]


def _load_assign_cores(assign_name: str) -> list[dict]:
    """Read all available muOS cores for a given system from /opt/muos/share/info/assign/<assign>/*.ini."""
    adir = os.path.join(ASSIGN_ROOT, assign_name)
    out = []
    if not os.path.isdir(adir):
        return out
    try:
        inis = sorted([f for f in os.listdir(adir) if f.endswith(".ini") and f != "global.ini"])
    except OSError:
        inis = []
    for fn in inis:
        launch_key = os.path.splitext(fn)[0]
        friendly = launch_key
        core_so = ""
        for ln in _read_lines(os.path.join(adir, fn)):
            s = ln.strip()
            if s.startswith("name=") and friendly == launch_key:
                friendly = s.split("=", 1)[1].strip()
            elif s.startswith("core=") and not core_so:
                core_so = s.split("=", 1)[1].strip()
        if core_so:
            out.append({"launch": launch_key, "name": friendly, "core": core_so})
    return out


def _find_boxart(catalogue: str, stem: str) -> str:
    if not catalogue or not stem:
        return ""
    for sub in ("box", "preview"):
        for ext in (".png", ".jpg", ".jpeg"):
            p = os.path.join(CATALOGUE_ROOT, catalogue, sub, stem + ext)
            if os.path.isfile(p):
                return p
    return ""


@MetroAppRegistry.register
class MetroGamesApp(BaseMetroApp):
    app_id = "games"

    """Native Windows 8 Xbox-style ROM Library with muOS Core/Governor/Control/Tag Options
    and direct launch.sh play-and-return!"""

    def __init__(self, shell):
        self.shell = shell
        self.systems = []
        self.sys_idx = 0
        self.sys_scroll = 0
        self.game_idx = 0
        self.game_scroll = 0
        self.focus_col = 1    # 0=Systems, 1=Games
        self.total_games = 0
        self.hits = []
        self._scanned = False

        # Options Modal State (Core, Governor, Control Scheme, Glyph Tag)
        self.opt_open = False
        self.opt_row = 0
        self.opt_cores = []
        self.opt_core_idx = 0
        self.opt_govs = _load_available_govs()
        self.opt_gov_idx = 0
        self.opt_cons = ["system", "retro", "modern"]
        self.opt_con_idx = 0
        self.opt_tags = _load_available_tags()
        self.opt_tag_idx = 0

    def on_open(self):
        self.opt_open = False
        self.scan_roms()  # Refresh boxart, tags & cleaned names on open!

    def scan_roms(self):
        rom_root = "/mnt/union/ROMS" if os.path.isdir("/mnt/union/ROMS") else (
            "/mnt/mmc/ROMS" if os.path.isdir("/mnt/mmc/ROMS") else "/mnt/sdcard/ROMS"
        )
        friendly_map = _load_friendly_names()
        systems = []
        tot_g = 0
        if os.path.isdir(rom_root):
            try:
                subdirs = sorted([d for d in os.listdir(rom_root)
                                  if not d.startswith(".") and os.path.isdir(os.path.join(rom_root, d))],
                                 key=lambda s: s.lower())
            except OSError:
                subdirs = []
            for sd in subdirs:
                sdir = os.path.join(rom_root, sd)
                cdir = os.path.join(CORE_INFO_ROOT, sd)
                ccfg = _read_lines(os.path.join(cdir, "core.cfg"))
                core_so   = ccfg[0] if len(ccfg) > 0 else ""
                assign_nm = ccfg[1] if len(ccfg) > 1 else sd
                cat_nm    = ccfg[2] if len(ccfg) > 2 else assign_nm
                cache_flg = ccfg[3] if len(ccfg) > 3 else "0"
                launch_nm = ccfg[4] if len(ccfg) > 4 else ""
                f_gov_l = _read_lines(os.path.join(cdir, "core.gov"))
                f_con_l = _read_lines(os.path.join(cdir, "core.con"))
                f_gov = f_gov_l[0] if f_gov_l else "ondemand"
                f_con = f_con_l[0] if f_con_l else "system"

                try:
                    raw_files = sorted(os.listdir(sdir), key=lambda s: s.lower())
                except OSError:
                    raw_files = []
                cue_stems = {os.path.splitext(fn)[0].lower() for fn in raw_files if fn.lower().endswith(".cue")}
                games = []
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

                    # Per-game governor, control scheme, and glyph tag overrides
                    g_gov_l = _read_lines(os.path.join(cdir, stem + ".gov"))
                    g_con_l = _read_lines(os.path.join(cdir, stem + ".con"))
                    g_tag_l = _read_lines(os.path.join(cdir, stem + ".tag"))
                    gov = g_gov_l[0] if g_gov_l else f_gov
                    con = g_con_l[0] if g_con_l else f_con
                    tag = g_tag_l[0] if (g_tag_l and g_tag_l[0] != "None") else ""

                    gcfg = _read_lines(os.path.join(cdir, stem + ".cfg"))
                    if len(gcfg) >= 9:
                        raw_nm = gcfg[0] or stem
                        g_entry = {
                            "stem": stem,
                            "name": raw_nm,
                            "display": friendly_map.get(stem, friendly_map.get(raw_nm, raw_nm)),
                            "filename": gcfg[8] or fn,
                            "subdir": gcfg[7] or sd,
                            "mount": gcfg[6] or (rom_root + "/"),
                            "core": gcfg[1],
                            "assign": gcfg[2],
                            "catalogue": gcfg[3],
                            "cache": gcfg[4],
                            "launch": gcfg[5],
                            "gov": gov,
                            "con": con,
                            "tag": tag,
                            "boxart": _find_boxart(gcfg[3], stem) or _find_boxart(gcfg[3], raw_nm),
                        }
                    else:
                        if not core_so and el == ".sh":
                            g_core, g_assign, g_cat, g_cache, g_launch = "external", "External - Ports", "External - Ports", "0", "external"
                        elif core_so:
                            g_core, g_assign, g_cat, g_cache, g_launch = core_so, assign_nm, cat_nm, cache_flg, launch_nm
                        else:
                            continue
                        g_entry = {
                            "stem": stem,
                            "name": stem,
                            "display": friendly_map.get(stem, stem),
                            "filename": fn,
                            "subdir": sd,
                            "mount": rom_root + "/",
                            "core": g_core,
                            "assign": g_assign,
                            "catalogue": g_cat,
                            "cache": g_cache,
                            "launch": g_launch,
                            "gov": gov,
                            "con": con,
                            "tag": tag,
                            "boxart": _find_boxart(g_cat, stem),
                        }
                    games.append(g_entry)

                if games:
                    games.sort(key=lambda x: x["display"].lower())
                    systems.append({
                        "folder": sd,
                        "title": assign_nm or sd,
                        "core": core_so or ("Ports" if sd.lower() == "ports" else "Auto"),
                        "games": games,
                    })
                    tot_g += len(games)

        self.systems = systems
        self.total_games = tot_g
        self._scanned = True
        self.shell.sys_stats["games_count"] = tot_g
        self.shell.sys_stats["systems_count"] = len(systems)
        if self.systems:
            self.sys_idx = max(0, min(self.sys_idx, len(self.systems) - 1))
            cur_g = self.systems[self.sys_idx]["games"]
            self.game_idx = max(0, min(self.game_idx, len(cur_g) - 1))

    def _cur_games(self):
        if 0 <= self.sys_idx < len(self.systems):
            return self.systems[self.sys_idx]["games"]
        return []

    def _cur_game(self):
        gs = self._cur_games()
        return gs[self.game_idx] if 0 <= self.game_idx < len(gs) else None

    def _select_system(self, idx: int):
        if 0 <= idx < len(self.systems):
            self.sys_idx = idx
            self.game_idx = 0
            self.game_scroll = 0

    def _open_options(self):
        gm = self._cur_game()
        if not gm:
            return
        self.opt_open = True
        self.opt_row = 0
        self.opt_cores = _load_assign_cores(gm["assign"])
        if not self.opt_cores:
            self.opt_cores = [{"launch": gm["launch"], "name": gm["core"], "core": gm["core"]}]
        self.opt_core_idx = 0
        for i, c in enumerate(self.opt_cores):
            if c["core"] == gm["core"] or c["launch"] == gm["launch"]:
                self.opt_core_idx = i
                break
        self.opt_govs = _load_available_govs()
        self.opt_gov_idx = self.opt_govs.index(gm["gov"]) if gm["gov"] in self.opt_govs else 0
        self.opt_con_idx = self.opt_cons.index(gm["con"]) if gm["con"] in self.opt_cons else 0
        self.opt_tags = _load_available_tags()
        cur_tag = gm.get("tag") or "None"
        self.opt_tag_idx = self.opt_tags.index(cur_tag) if cur_tag in self.opt_tags else 0

    def _save_options(self, apply_folder: bool = False):
        gm = self._cur_game()
        if not gm:
            return
        cinfo = self.opt_cores[self.opt_core_idx]
        gov = self.opt_govs[self.opt_gov_idx]
        con = self.opt_cons[self.opt_con_idx]
        tag = self.opt_tags[self.opt_tag_idx]

        cdir = os.path.join(CORE_INFO_ROOT, gm["subdir"])
        try:
            os.makedirs(cdir, exist_ok=True)
            if apply_folder:
                # Folder-wide core.cfg, core.gov, core.con
                with open(os.path.join(cdir, "core.cfg"), "w", encoding="utf-8") as f:
                    f.write("\n".join([cinfo["core"], gm["assign"], gm["catalogue"],
                                       str(gm.get("cache", "0")), cinfo["launch"]]) + "\n")
                with open(os.path.join(cdir, "core.gov"), "w", encoding="utf-8") as f:
                    f.write(gov + "\n")
                with open(os.path.join(cdir, "core.con"), "w", encoding="utf-8") as f:
                    f.write(con + "\n")
            else:
                # Per-game 9-line <stem>.cfg, <stem>.gov, <stem>.con
                lines9 = [
                    gm["name"], cinfo["core"], gm["assign"], gm["catalogue"],
                    str(gm.get("cache", "0")), cinfo["launch"],
                    gm["mount"], gm["subdir"], gm["filename"],
                ]
                with open(os.path.join(cdir, gm["stem"] + ".cfg"), "w", encoding="utf-8") as f:
                    f.write("\n".join(lines9) + "\n")
                with open(os.path.join(cdir, gm["stem"] + ".gov"), "w", encoding="utf-8") as f:
                    f.write(gov + "\n")
                with open(os.path.join(cdir, gm["stem"] + ".con"), "w", encoding="utf-8") as f:
                    f.write(con + "\n")

            # Glyph Tag is always per-game (<stem>.tag)
            tag_path = os.path.join(cdir, gm["stem"] + ".tag")
            if tag == "None":
                if os.path.exists(tag_path):
                    os.remove(tag_path)
            else:
                with open(tag_path, "w", encoding="utf-8") as f:
                    f.write(tag + "\n")

            self.opt_open = False
            self.scan_roms()
            scope = f"Folder {gm['subdir']}" if apply_folder else gm["display"]
            self.shell.show_toast(f"Saved options for {scope}")
        except Exception as ex:
            self.shell.show_toast(f"Save failed: {ex}")

    def _launch_selected(self):
        gm = self._cur_game()
        if gm:
            self.shell.launch_rom(gm)

    def _opt_step(self, row: int, delta: int):
        if row == 0 and self.opt_cores:
            self.opt_core_idx = (self.opt_core_idx + delta) % len(self.opt_cores)
        elif row == 1 and self.opt_govs:
            self.opt_gov_idx = (self.opt_gov_idx + delta) % len(self.opt_govs)
        elif row == 2 and self.opt_cons:
            self.opt_con_idx = (self.opt_con_idx + delta) % len(self.opt_cons)
        elif row == 3 and self.opt_tags:
            self.opt_tag_idx = (self.opt_tag_idx + delta) % len(self.opt_tags)

    def on_dpad(self, dx, dy):
        if self.opt_open:
            if dy != 0:
                self.opt_row = (self.opt_row + dy) % 4
            if dx != 0:
                self._opt_step(self.opt_row, dx)
            return
        if not self.systems:
            return
        if dx != 0:
            self.focus_col = 0 if dx < 0 else 1
        if dy != 0:
            if self.focus_col == 0:
                self._select_system((self.sys_idx + dy) % len(self.systems))
            else:
                gs = self._cur_games()
                if gs:
                    self.game_idx = (self.game_idx + dy) % len(gs)

    def on_button(self, btn):
        if self.opt_open:
            if btn == "B":
                self.opt_open = False
            elif btn == "A":
                self._save_options(apply_folder=False)
            elif btn == "Y":
                self._save_options(apply_folder=True)
            elif btn == "L1":
                self._opt_step(self.opt_row, -1)
            elif btn == "R1":
                self._opt_step(self.opt_row, 1)
            return

        if btn == "B":
            self.shell.close_app()
        elif btn == "L1" and self.systems:
            self._select_system((self.sys_idx - 1) % len(self.systems))
        elif btn == "R1" and self.systems:
            self._select_system((self.sys_idx + 1) % len(self.systems))
        elif btn == "A":
            if self.focus_col == 0:
                self.focus_col = 1
            else:
                self._launch_selected()
        elif btn == "X":
            self._open_options()
        elif btn == "Y":
            self.scan_roms()
            self.shell.show_toast(f"Scanned {self.total_games} games across {len(self.systems)} systems")

    def on_click(self, mx, my):
        for x1, y1, x2, y2, kind, val in reversed(self.hits):
            if x1 <= mx < x2 and y1 <= my < y2:
                if kind == "back":
                    if self.opt_open:
                        self.opt_open = False
                    else:
                        self.shell.close_app()
                elif kind == "opt_close":
                    self.opt_open = False
                elif kind == "opt_prev":
                    self.opt_row = val
                    self._opt_step(val, -1)
                elif kind == "opt_next":
                    self.opt_row = val
                    self._opt_step(val, 1)
                elif kind == "opt_save_game":
                    self._save_options(apply_folder=False)
                elif kind == "opt_save_dir":
                    self._save_options(apply_folder=True)
                elif kind == "options":
                    self._open_options()
                elif kind == "rescan":
                    self.scan_roms()
                    self.shell.show_toast(f"Found {self.total_games} games")
                elif kind == "sys":
                    self._select_system(val)
                    self.focus_col = 1
                elif kind == "game":
                    if self.game_idx == val:
                        self._launch_selected()
                    else:
                        self.game_idx = val
                        self.focus_col = 1
                elif kind == "play":
                    self._launch_selected()
                return

    def _render_options_modal(self, g):
        gm = self._cur_game()
        if not gm:
            return
        g.fill_rect(0, 0, SCREEN_W, SCREEN_H, (0, 0, 0), 175)
        mx, my, mw, mh = 72, 68, SCREEN_W - 144, 344
        g.fill_rect(mx, my, mw, mh, (18, 28, 36), 248)
        g.fill_rect(mx, my, 6, mh, (16, 168, 48))
        g.draw_rect(mx, my, mw, mh, (255, 255, 255), 110)

        g.draw_text("Game Options", mx + 20, my + 14, g.f_h1, (255, 255, 255))
        g.draw_text(gm["display"], mx + 20, my + 42, g.f_small, (165, 235, 185), max_w=mw - 40)

        cinfo = self.opt_cores[self.opt_core_idx]
        rows = [
            ("Core",           f"{cinfo['name']} ({cinfo['core']})"),
            ("CPU Governor",   self.opt_govs[self.opt_gov_idx]),
            ("Control Scheme", self.opt_cons[self.opt_con_idx].title()),
            ("Glyph Tag",      self.opt_tags[self.opt_tag_idx]),
        ]
        for i, (lbl, val) in enumerate(rows):
            ry = my + 74 + i * 50
            sel = (i == self.opt_row)
            g.fill_rect(mx + 18, ry, mw - 36, 42, (20, 138, 48) if sel else (255, 255, 255), 185 if sel else 18)
            if sel:
                g.draw_rect(mx + 18, ry, mw - 36, 42, (255, 255, 255), 220)
            g.draw_text(lbl, mx + 28, ry + 6, g.f_micro, (200, 238, 210))
            g.draw_text(val, mx + 28, ry + 20, g.f_sbold, (255, 255, 255), max_w=mw - 130)

            # Left / Right cycle buttons
            bx = mx + mw - 78
            g.fill_rect(bx, ry + 8, 24, 26, (0, 0, 0), 110)
            g.draw_text("<", bx + 12, ry + 21, g.f_bold, (255, 255, 255), align="center_both")
            self.hits.append((bx, ry + 8, bx + 24, ry + 34, "opt_prev", i))
            g.fill_rect(bx + 28, ry + 8, 24, 26, (0, 0, 0), 110)
            g.draw_text(">", bx + 40, ry + 21, g.f_bold, (255, 255, 255), align="center_both")
            self.hits.append((bx + 28, ry + 8, bx + 52, ry + 34, "opt_next", i))

        # Action Buttons
        by = my + mh - 52
        g.fill_rect(mx + 18, by, 178, 34, (16, 158, 48), 240)
        g.draw_text("Save Game [A]", mx + 107, by + 17, g.f_sbold, (255, 255, 255), align="center_both")
        self.hits.append((mx + 18, by, mx + 196, by + 34, "opt_save_game", None))

        g.fill_rect(mx + 206, by, 184, 34, (27, 138, 198), 240)
        g.draw_text("Save Folder [Y]", mx + 298, by + 17, g.f_sbold, (255, 255, 255), align="center_both")
        self.hits.append((mx + 206, by, mx + 390, by + 34, "opt_save_dir", None))

        g.fill_rect(mx + 400, by, 78, 34, (110, 48, 56), 230)
        g.draw_text("Cancel", mx + 439, by + 17, g.f_sbold, (255, 255, 255), align="center_both")
        self.hits.append((mx + 400, by, mx + 478, by + 34, "opt_close", None))

    def render(self, g, anim_t: float):
        self.hits = []
        g.fill_vgrad(0, 0, SCREEN_W, SCREEN_H, (10, 58, 22), (16, 98, 36), steps=16)
        draw_metro_header(g, "Xbox Games", (16, 124, 16), self.hits,
                           right_btns=[("options", "Options [X]"), ("rescan", "Rescan")])

        if not self.systems:
            g.draw_text("No ROMs with assigned cores found in /mnt/mmc/ROMS.",
                        SCREEN_W // 2, 230, g.f_h2, (225, 250, 230), align="center")
            g.draw_text("[B] Back to Start", SCREEN_W // 2, SCREEN_H - 18, g.f_small, (210, 240, 215), align="center_both")
            return

        # ---- LEFT COLUMN: SYSTEMS ----
        sx, sy, sw, sh = 18, 66, 134, 378
        g.fill_rect(sx, sy, sw, sh, (0, 0, 0), 95)
        g.draw_text(f"SYSTEMS ({len(self.systems)})", sx + 10, sy + 8, g.f_micro, (170, 235, 185))
        s_vis = 11
        s_rh = 30
        if self.sys_idx < self.sys_scroll:
            self.sys_scroll = self.sys_idx
        elif self.sys_idx >= self.sys_scroll + s_vis:
            self.sys_scroll = self.sys_idx - s_vis + 1
        for r in range(s_vis):
            idx = self.sys_scroll + r
            if idx >= len(self.systems):
                break
            sys_e = self.systems[idx]
            ry = sy + 28 + r * s_rh
            act = (idx == self.sys_idx)
            if act:
                g.fill_rect(sx + 4, ry, sw - 8, s_rh - 2, (16, 148, 44), 220 if self.focus_col == 0 else 155)
            g.draw_text(sys_e["folder"], sx + 10, ry + 6, g.f_sbold, (255, 255, 255), max_w=sw - 42)
            g.draw_text(str(len(sys_e["games"])), sx + sw - 10, ry + 7, g.f_micro, (200, 245, 210), align="right")
            self.hits.append((sx + 4, ry, sx + sw - 4, ry + s_rh - 2, "sys", idx))

        # ---- CENTER COLUMN: GAMES LIST ----
        cur_sys = self.systems[self.sys_idx]
        gs = cur_sys["games"]
        gx, gy, gw, gh = 162, 66, 260, 378
        g.fill_rect(gx, gy, gw, gh, (0, 0, 0), 95)
        g.draw_text(f"{cur_sys['title']} ({len(gs)})", gx + 10, gy + 8, g.f_micro, (170, 235, 185), max_w=gw - 20)
        g_vis = 12
        g_rh = 28
        if self.game_idx < self.game_scroll:
            self.game_scroll = self.game_idx
        elif self.game_idx >= self.game_scroll + g_vis:
            self.game_scroll = self.game_idx - g_vis + 1
        for r in range(g_vis):
            idx = self.game_scroll + r
            if idx >= len(gs):
                break
            gm = gs[idx]
            ry = gy + 28 + r * g_rh
            sel = (idx == self.game_idx)
            if sel:
                g.fill_rect(gx + 4, ry, gw - 8, g_rh - 2, (20, 156, 48), 225 if self.focus_col == 1 else 135)
                if self.focus_col == 1:
                    g.draw_rect(gx + 4, ry, gw - 8, g_rh - 2, (255, 255, 255), 210)
            tag_w = 0
            if gm.get("tag"):
                tc = TAG_COLORS.get(gm["tag"], (0, 130, 153))
                tw = min(68, g.measure_text(gm["tag"], g.f_micro)[0] + 10)
                g.fill_rect(gx + gw - tw - 8, ry + 5, tw, 16, tc, 230)
                g.draw_text(gm["tag"], gx + gw - tw // 2 - 8, ry + 13, g.f_micro, (255, 255, 255),
                            align="center_both", max_w=tw - 4)
                tag_w = tw + 6
            g.draw_text(gm["display"], gx + 10, ry + 6, g.f_small, (255, 255, 255), max_w=gw - 20 - tag_w)
            self.hits.append((gx + 4, ry, gx + gw - 4, ry + g_rh - 2, "game", idx))

        # ---- RIGHT PANEL: BOXART + DETAILS + PLAY / OPTIONS ----
        px, py, pw, ph = 432, 66, 190, 378
        g.fill_rect(px, py, pw, ph, (0, 0, 0), 95)
        if 0 <= self.game_idx < len(gs):
            gm = gs[self.game_idx]
            ax, ay, aw, ah = px + 12, py + 12, pw - 24, 156
            g.fill_rect(ax, ay, aw, ah, (14, 42, 22), 235)
            has_art = False
            if gm["boxart"]:
                g.set_clip((ax, ay, aw, ah))
                has_art = g.blit_image_cover(gm["boxart"], ax, ay, aw, ah)
                g.set_clip(None)
            if not has_art:
                g.fill_vgrad(ax, ay, aw, ah, (18, 118, 36), (10, 68, 22), steps=10)
                g.draw_metro_icon("games", ax + aw // 2, ay + ah // 2 - 14, 48, anim_t)
                g.draw_text(cur_sys["folder"], ax + aw // 2, ay + ah - 22, g.f_sbold, (215, 250, 220), align="center")
            g.draw_rect(ax, ay, aw, ah, (255, 255, 255), 110)

            for li, ln in enumerate(g.wrap_text(gm["display"], g.f_bold, pw - 24, max_lines=2)):
                g.draw_text(ln, px + 12, py + 174 + li * 16, g.f_bold, (255, 255, 255))

            g.draw_text(f"CORE: {gm['core']}", px + 12, py + 214, g.f_micro, (195, 240, 208), max_w=pw - 24)
            g.draw_text(f"GOV: {gm['gov']}  •  CTRL: {gm['con']}", px + 12, py + 230, g.f_micro, (180, 228, 195), max_w=pw - 24)
            if gm.get("tag"):
                tc = TAG_COLORS.get(gm["tag"], (0, 130, 153))
                g.fill_rect(px + 12, py + 250, pw - 24, 20, tc, 230)
                g.draw_text(f"TAG: {gm['tag']}", px + pw // 2, py + 260, g.f_micro, (255, 255, 255), align="center_both")
            else:
                g.draw_text("TAG: None  ([X] Options)", px + 12, py + 252, g.f_micro, (155, 205, 170))

            # Options Button
            g.fill_rect(px + 12, py + ph - 82, pw - 24, 30, (28, 92, 148), 235)
            g.draw_text("Options [X]", px + pw // 2, py + ph - 67, g.f_sbold, (255, 255, 255), align="center_both")
            self.hits.append((px + 12, py + ph - 82, px + pw - 12, py + ph - 52, "options", None))

            # Play Game Button
            g.fill_rect(px + 12, py + ph - 44, pw - 24, 34, (16, 168, 48), 245)
            g.draw_text("Play Game [A]", px + pw // 2, py + ph - 27, g.f_bold, (255, 255, 255), align="center_both")
            self.hits.append((px + 12, py + ph - 44, px + pw - 12, py + ph - 10, "play", None))

        if self.opt_open:
            self._render_options_modal(g)
            g.draw_text("[Up/Down] Field   [Left/Right] Change   [A] Save Game   [Y] Save Folder   [B] Cancel",
                        SCREEN_W // 2, SCREEN_H - 14, g.f_micro, (220, 248, 226), align="center_both")
        else:
            g.draw_text("[L1/R1] System   [A] Play   [X] Core/Gov/Ctrl/Tag   [Y] Rescan   [B] Back",
                        SCREEN_W // 2, SCREEN_H - 14, g.f_small, (215, 245, 222), align="center_both")
