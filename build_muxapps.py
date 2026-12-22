#!/usr/bin/env python3
"""
Build official MustardOS (muOS) .muxapp installer packages for all 9 applications
in this repository.

muOS .muxapp Specification (verified against /opt/muos/script/mux/extract.sh):
  - Standard ZIP archive extracted directly into /mnt/mmc/MUOS/application/
  - Root entry is the target app directory (e.g. "Windows 8/mux_launch.sh")
  - Relative paths only (no leading '/' or '..'), Unix LF line endings on text files,
    and Unix 0755 executable permissions on mux_launch.sh and entrypoint .py scripts.

Usage:
  python build_muxapps.py            # builds all 9 .muxapp archives into dist/
"""

import glob
import json
import os
import sys
import time
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
DIST_DIR = os.path.join(ROOT, "dist")

TEXT_EXTS = {".py", ".sh", ".html", ".css", ".js", ".json", ".gptk", ".txt", ".md"}
EXEC_NAMES = {"mux_launch.sh"}

# Declarative manifest of all 9 apps -> .muxapp packaging + GitHub Release metadata
APP_SPECS = [
    {
        "slug": "muos-live-tiles",
        "title": "MuOS Live Tiles",
        "archive": "MuOS_Live_Tiles.muxapp",
        "muos_name": "MuOS Live Tiles",
        "src_dir": "Win8",
        "screenshot": "win8_start.png",
        "summary": (
            "Modern Metro-style Start Screen shell for muOS with animated Live Tiles (`slide_up` & "
            "3D cosine flip), drag-and-drop/resizing, Charms Bar, A–Z All Apps directory with "
            "Semantic Zoom jump grid, Open-Meteo Weather, Live RSS News, Photos, MuBox Games "
            "(with Core / Governor / Control Scheme / Glyph Tag options), Task Manager, System "
            "Monitor, NTOSKRNL 6.2 kernel, 11 screensavers (Bubbles, Mystify, Ribbons, 3D Maze, "
            "Custom 3D Text, Minecraft Open World & Skyblock, 3D Pipes Win 95, Matrix Reloaded, "
            "Neon Aquarium Top-Down, and Starfield + Asteroids), and the Blue Dual-Boot Selection "
            "Manager (MuOS Live Tiles, MustardOS, and Win3.1.Clone)."
        ),
        "extra_note": (
            "> **Dual-Boot Selection:** `boot_manager.py` and the Settings Dual-Boot toggle are "
            "bundled in this `.muxapp`. On a fresh muOS install, run `python Win8/install_dualboot.py` "
            "from the repository once to safely hook `/opt/muos/script/mux/frontend.sh` (creates a "
            "reversible backup at `frontend.sh.bak` and supports `--uninstall`)."
        ),
        "files": ["win8.py", "metro_gfx.py", "feeds.py", "nt_kernel.py", "boot_manager.py", "mux_launch.sh"],
        "pkg_dirs": ["shell", "apps", "screensavers"],
        "extra": [],
        "exec_files": {"mux_launch.sh", "win8.py"},
    },
    {
        "slug": "win31-clone",
        "title": "Win3.1.Clone",
        "archive": "Win3.1.Clone.muxapp",
        "muos_name": "Win3.1.Clone",
        "src_dir": "Win31",
        "screenshot": "win31_desktop.png",
        "summary": (
            "Cooperative multitasking `KRNL386` kernel, classic 1992 VGA GDI window manager, "
            "SkiFree, Minesweeper, Program Manager, Notepad, Calculator, Clock, "
            "Paintbrush, File Manager, Control Panel, DOS Prompt, and Kernel Monitor."
        ),
        "files": ["win31.py", "kernel.py", "gdi.py", "skifree.py", "mux_launch.sh"],
        "pkg_dirs": ["apps"],
        "extra": [],
        "exec_files": {"mux_launch.sh", "win31.py"},
    },
    {
        "slug": "file-explorer",
        "title": "File Explorer",
        "archive": "File_Explorer.muxapp",
        "muos_name": "File Explorer",
        "src_dir": "FileExplorer",
        "screenshot": "file_explorer.png",
        "summary": (
            "Windows 11 Dark Fluent UI file manager with expandable Left Folder Tree, "
            "USB/stick mouse + `B+Stick` precision mode, multi-select, drag-and-drop, inline "
            "syntax-highlighted Code Editor (Python/JSON/fold/unfold + resizable 40% OSK), "
            "Image Editor (crop, resize, brightness/contrast, anti-aliased pencil), inline "
            "thumbnails, and `.zip` / `.7z` / `.rar` archive extraction & compression."
        ),
        "files": ["file_explorer.py", "code_editor.py", "image_editor.py", "mux_launch.sh"],
        "pkg_dirs": ["explorer"],
        "extra": [],
        "exec_files": {"mux_launch.sh", "file_explorer.py"},
    },
    {
        "slug": "earth-radio",
        "title": "Earth Radio",
        "archive": "Earth_Radio.muxapp",
        "muos_name": "Earth Radio",
        "src_dir": "RadioGarden",
        "screenshot": "earth_radio_outline.png",
        "summary": (
            "3D OpenGL ES2 interactive globe (Vector Continent Outlines & Satellite styles) "
            "with 12,845 glowing city beacons, deep zoom, configurable World Tour random "
            "station jumper, live FFT spectrum analyzer, and mpv audio streaming."
        ),
        "files": ["radio_garden.py", "mux_launch.sh", "earth_2048.jpg", "coastlines.bin", "places.json"],
        "pkg_dirs": ["earth_radio"],
        "extra": [],
        "exec_files": {"mux_launch.sh", "radio_garden.py"},
    },
    {
        "slug": "ph-radio",
        "title": "PH Radio",
        "archive": "PH_Radio.muxapp",
        "muos_name": "PH Radio",
        "src_dir": "PHRadio",
        "screenshot": "ph_radio_player.png",
        "summary": (
            "Philippine online radio, podcasts, and Top 40 player featuring live Winamp / "
            "Bar / Sine-Wave FFT visualizers, full-screen Apple-style Cover-Flow, favorites, "
            "and Pocket Mode."
        ),
        "files": ["ph_radio.py", "mux_launch.sh", "stations.json", "podcasts.json", "top_songs.json"],
        "pkg_dirs": ["radio_core"],
        "extra": [],
        "exec_files": {"mux_launch.sh", "ph_radio.py"},
    },
    {
        "slug": "boxart-scraper",
        "title": "Boxart Scraper",
        "archive": "Boxart_Scraper.muxapp",
        "muos_name": "Boxart Scraper",
        "src_dir": "BoxartScraper",
        "screenshot": "boxart_scraper.png",
        "summary": (
            "Windows 8-style Libretro Thumbnails boxart downloader and non-destructive muOS "
            "`global.json` ROM name cleaner with clickable KPI panels (`ROMS IN SCOPE`, "
            "`HAVE BOXART`, `MISSING ART`, `DOWNLOADED`), multi-select checkboxes, "
            "`Select All`, and per-game scraping."
        ),
        "files": ["boxart_scraper.py", "scraper_engine.py", "mux_launch.sh"],
        "pkg_dirs": [],
        "extra": [(os.path.join("Win8", "metro_gfx.py"), "metro_gfx.py")],
        "exec_files": {"mux_launch.sh", "boxart_scraper.py"},
    },
    {
        "slug": "wifi-manager",
        "title": "WiFi Manager",
        "archive": "WiFi_Manager.muxapp",
        "muos_name": "WiFi Manager",
        "src_dir": "WiFiManager",
        "screenshot": "wifi_manager.png",
        "summary": (
            "Standalone native SDL2 Wi-Fi network scanner, saved profile manager, live "
            "signal strength indicator, and built-in on-screen password keyboard."
        ),
        "files": ["native_wifi.py", "wifi_manager.py", "wifi_server.py", "index.html", "mux_launch.sh"],
        "pkg_dirs": ["wifi_core"],
        "asset_dirs": ["fonts"],
        "extra": [],
        "exec_files": {"mux_launch.sh", "native_wifi.py"},
    },
    {
        "slug": "modern-web-browser",
        "title": "Modern Web Browser",
        "archive": "Modern_Web_Browser.muxapp",
        "muos_name": "Modern Web Browser",
        "src_dir": "ModernWebBrowser",
        "screenshot": "modern_web_browser.png",
        "summary": (
            "GTK3 + WebKit2 HTML5 web browser with Linux evdev gamepad cursor/scroll "
            "control and built-in virtual keyboard."
        ),
        "extra_note": (
            "> **Note:** Modern Web Browser requires the GTK3/WebKit2 SquashFS runtime "
            "(`browser_runtime.squashfs`) placed inside `/mnt/mmc/MUOS/application/Modern Web Browser/` "
            "on your SD card (not bundled in this lightweight `.muxapp` package due to size)."
        ),
        "files": ["browser.py", "browser.gptk", "mux_launch.sh", "home.html", "pipes.html", "weather.html"],
        "pkg_dirs": ["browser_core"],
        "extra": [],
        "exec_files": {"mux_launch.sh", "browser.py"},
    },
    {
        "slug": "bluetooth-audio-receiver",
        "title": "Bluetooth Audio Receiver",
        "archive": "Bluetooth_Audio_Receiver.muxapp",
        "muos_name": "Bluetooth Audio Receiver",
        "src_dir": "BluetoothAudioReceiver",
        "screenshot": "bluetooth_audio_receiver.png",
        "summary": (
            "Turns your Anbernic RG35XX H into a wireless Bluetooth A2DP Speaker & Media Controller "
            "for Spotify, YouTube, or any phone audio — featuring Just-Works auto-pairing, live AVRCP "
            "track metadata & Play/Pause/Next/Prev/Phone Volume remote controls, Controller Only Mode "
            "(toggle A2DP audio stream ON/OFF with `[Y]`), live CD / Album Cover Art (iTunes + Deezer "
            "lookup with offline disk cache), Software Amp Boost (1.0x–3.2x), 4 real-time PipeWire "
            "FFT visualizers, persistent paired devices, and Pocket Screen-Off mode."
        ),
        "files": ["bt_receiver.py", "mux_launch.sh"],
        "pkg_dirs": ["bt_core"],
        "extra": [],
        "exec_files": {"mux_launch.sh", "bt_receiver.py"},
    },
    {
        "slug": "gta-3d",
        "title": "Vice Blocks 3D (GTA 3D)",
        "archive": "GTA_3D.muxapp",
        "muos_name": "GTA 3D",
        "src_dir": "GTA3D",
        "screenshot": "gta3d.png",
        "summary": (
            "Hardware-accelerated OpenGL ES 2.0 low-poly 3D open-world GTA action game for "
            "Anbernic RG35XX H: explore a 6x6 block Vice City with beach & parks, walk/sprint/jump, "
            "punch & shoot (Fists, 9mm Pistol, Uzi SMG, Shotgun), steal & drive cars, outrun "
            "smart NPCs & 5-Star Police cruisers, with rotating radar minimap and procedural SFX."
        ),
        "files": ["gta3d.py", "mux_launch.sh"],
        "pkg_dirs": ["gta_core"],
        "extra": [],
        "exec_files": {"mux_launch.sh", "gta3d.py"},
    },
    {
        "slug": "cs-3d",
        "title": "Counter-Strike 3D (CS 3D)",
        "archive": "CS_3D.muxapp",
        "muos_name": "CS 3D",
        "src_dir": "CS3D",
        "screenshot": "cs3d.png",
        "summary": (
            "Zero-flicker Mali-G31 OpenGL ES 2.0 5v5 Counter-Strike tactical FPS for Anbernic "
            "RG35XX H: Dust2-style 3D arena (Site A, Site B, Mid Double Doors, Long A, B Tunnels), "
            "smart waypoint CT/T bots, Buy Menu (AK-47, M4A4, AWP w/ L2 Scope, MP9, Nova, HE Grenade, "
            "Armor, Defuse Kit), headshots, C4 plant/defuse, spectator bot takeover, killfeed & radar."
        ),
        "files": ["cs3d.py", "mux_launch.sh"],
        "pkg_dirs": ["cs_core"],
        "extra": [],
        "exec_files": {"mux_launch.sh", "cs3d.py"},
    },
    {
        "slug": "sea-simulator",
        "title": "Sea Simulator",
        "archive": "Sea_Simulator.muxapp",
        "muos_name": "Sea Simulator",
        "src_dir": "SeaSim",
        "screenshot": "sea_simulator_cove.png",
        "summary": (
            "Realistic top-down coastal cove & pixel ocean simulation powered by Mali-G31 OpenGL ES 2.0 "
            "shaders (60 FPS @ 640x480): aerial turquoise surf, billowing crashing whitewater, scalloped "
            "advancing/receding beach swash tongues, glistening wet sand, 3D coastal boulders & limestone "
            "cliffs, ocean-breeze swaying tropical jungle canopy, interactive joystick ripples & whirlpool "
            "vortices, 6 Sea Scenes (Tropical Cove, Sunset Cove, Bioluminescent Cove, Deep Pacific, Stormy "
            "Atlantic, Bioluminescent Sea), selectable Pixel Scale (1x Native..4x Chunky Pixel), and "
            "soothing procedural ambient surf audio."
        ),
        "files": ["sea_sim.py", "mux_launch.sh", "coast_terrain_v2.bin.z"],
        "pkg_dirs": ["sea_core"],
        "extra": [],
        "exec_files": {"mux_launch.sh", "sea_sim.py"},
    },
    {
        "slug": "task-switcher",
        "title": "Task Switcher",
        "archive": "Task_Switcher.muxapp",
        "muos_name": "Task Switcher",
        "src_dir": "TaskSwitcher",
        "screenshot": "task_switcher.png",
        "summary": (
            "System-wide ALT+TAB Task Switcher & Background Audio Manager for muOS: press MENU+R1 "
            "anywhere to bring up a 60 FPS SDL2 card carousel with live screen thumbnails, MRU app "
            "switching, Quick Launch drawer, and live Play/Pause + background playback support for "
            "PH Radio, Earth Radio, and Bluetooth Audio Receiver (plus MENU+Y instant media pause)."
        ),
        "extra_note": (
            "> **Global Hotkey Router:** Run `python TaskSwitcher/install_switcher.py` once from your PC "
            "to safely add the reversible ALT+TAB router hook to `/opt/muos/script/mux/frontend.sh` "
            "(coexists cleanly with MuOS Live Tiles Dual-Boot and supports `--uninstall`)."
        ),
        "files": ["switcher_ui.py", "task_daemon.py", "mux_launch.sh"],
        "pkg_dirs": ["switcher_core"],
        "extra": [],
        "exec_files": {"mux_launch.sh", "switcher_ui.py", "task_daemon.py"},
    },
    {
        "slug": "pocket-ai",
        "title": "Pocket AI",
        "archive": "Pocket_AI.muxapp",
        "muos_name": "Pocket AI",
        "src_dir": "PocketAI",
        "screenshot": "pocket_ai.png",
        "summary": (
            "Offline + Online hybrid LLM chat application for Anbernic RG35XX H: run 100% offline "
            "tiny GGUF models natively via ARM64 llama.cpp (SmolLM2 135M/360M, Gemma 3 270M, "
            "Qwen2.5 0.5B, Qwen3 0.6B) OR switch instantly to 5 zero-key FREE READY cloud models "
            "(OVHcloud Llama 3.3 70B, DeepSeek V4.1 Flash, Mistral Small 3.2 24B, Gemma 4 26B, "
            "GPT-OSS 120B), BYOK Cloud APIs (Google Gemini, Groq, OpenRouter, DeepSeek, OpenAI), "
            "and Home-PC LAN servers (Ollama & LM Studio with live model auto-discovery), "
            "automatically stopping local llama-server to save RAM & battery. Features real-time "
            "SSE token streaming, 5 AI Personas, Quick Prompts, OSK + USB Keyboard input, and live "
            "tok/s & RAM/thermal telemetry."
        ),
        "files": ["pocket_ai.py", "mux_launch.sh"],
        "pkg_dirs": ["ai_core"],
        "extra": [],
        "exec_files": {"mux_launch.sh", "pocket_ai.py"},
    },
]


def _add_file(zf: zipfile.ZipFile, local_path: str, arc_path: str, is_exec: bool):
    ext = os.path.splitext(local_path)[1].lower()
    with open(local_path, "rb") as f:
        data = f.read()
    if ext in TEXT_EXTS:
        data = data.replace(b"\r\n", b"\n")

    st = time.localtime(os.path.getmtime(local_path))
    date_time = (max(1980, st.tm_year), st.tm_mon, st.tm_mday, st.tm_hour, st.tm_min, st.tm_sec)
    zi = zipfile.ZipInfo(arc_path.replace("\\", "/"), date_time=date_time)
    zi.create_system = 3  # Unix
    mode = 0o100755 if is_exec else 0o100644
    zi.external_attr = mode << 16
    # Use STORE for already-compressed images/fonts, DEFLATE for code/JSON/binaries
    comp = zipfile.ZIP_STORED if ext in {".jpg", ".jpeg", ".png", ".webp"} else zipfile.ZIP_DEFLATED
    zf.writestr(zi, data, compress_type=comp)


def build_one(spec: dict) -> str:
    os.makedirs(DIST_DIR, exist_ok=True)
    out_path = os.path.join(DIST_DIR, spec["archive"])
    src_root = os.path.join(ROOT, spec["src_dir"])
    muos_dir = spec["muos_name"]
    exec_files = spec.get("exec_files", EXEC_NAMES)

    entries: list[tuple[str, str]] = []

    for rel in spec["files"]:
        lp = os.path.join(src_root, rel)
        if not os.path.isfile(lp):
            raise FileNotFoundError(f"Missing {lp}")
        entries.append((lp, f"{muos_dir}/{rel}"))

    for pkg in spec.get("pkg_dirs", []):
        pdir = os.path.join(src_root, pkg)
        pys = sorted(glob.glob(os.path.join(pdir, "*.py")))
        if not pys:
            raise FileNotFoundError(f"No .py files in {pdir}")
        for lp in pys:
            entries.append((lp, f"{muos_dir}/{pkg}/{os.path.basename(lp)}"))

    for adir in spec.get("asset_dirs", []):
        full_ad = os.path.join(src_root, adir)
        for lp in sorted(glob.glob(os.path.join(full_ad, "*"))):
            if os.path.isfile(lp):
                entries.append((lp, f"{muos_dir}/{adir}/{os.path.basename(lp)}"))

    for src_rel, dest_rel in spec.get("extra", []):
        lp = os.path.join(ROOT, src_rel)
        if not os.path.isfile(lp):
            raise FileNotFoundError(f"Missing extra file {lp}")
        entries.append((lp, f"{muos_dir}/{dest_rel}"))

    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for lp, arc in entries:
            bn = os.path.basename(arc)
            _add_file(zf, lp, arc, is_exec=(bn in exec_files))

    # Self-verify ZIP integrity & muOS SAFE_ARCHIVE rules (no leading '/' or '..')
    with zipfile.ZipFile(out_path, "r") as zf:
        bad = zf.testzip()
        if bad:
            raise RuntimeError(f"Corrupt entry {bad} in {out_path}")
        for nm in zf.namelist():
            if nm.startswith("/") or ".." in nm.split("/"):
                raise RuntimeError(f"Unsafe path in {out_path}: {nm}")
            if not nm.startswith(muos_dir + "/"):
                raise RuntimeError(f"Path outside {muos_dir}/: {nm}")

    sz_kb = os.path.getsize(out_path) / 1024.0
    print(f"  BUILT {spec['archive']:28s} ({sz_kb:7.1f} KB, {len(entries):2d} files) -> {muos_dir}/")
    return out_path


def main():
    write_manifest = "--manifest" in sys.argv[1:]
    print(f"Building {len(APP_SPECS)} muOS .muxapp packages into {DIST_DIR}...")
    built = [build_one(s) for s in APP_SPECS]
    if write_manifest:
        manifest = [
            {
                "slug": s["slug"],
                "title": s["title"],
                "archive": s["archive"],
                "muos_name": s["muos_name"],
                "src_dir": s["src_dir"],
                "screenshot": s["screenshot"],
                "summary": s["summary"],
                "extra_note": s.get("extra_note", ""),
            }
            for s in APP_SPECS
        ]
        mpath = os.path.join(DIST_DIR, "manifest.json")
        with open(mpath, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2)
        print(f"Wrote release manifest: {mpath}")
    print(f"\nALL {len(built)} .muxapp packages built & verified successfully!")


if __name__ == "__main__":
    main()
