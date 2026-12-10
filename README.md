# Anbernic-Apps

A collection of native Python / SDL2 / OpenGL ES2 applications built for the **Anbernic RG35XX H** running **MustardOS (muOS)** (`640×480`, ARM64 / Mali-G31).

## Applications

| Folder | App | Highlights |
| :--- | :--- | :--- |
| **`Win8/`** | **Windows 8 Metro** | Live Tiles (`slide_up` & 3D flip), drag-and-drop & resizing, Charms Bar, Open-Meteo Weather, Live RSS News, Photos, Xbox Games (with Core/Governor/Control/Tag options), Task Manager, System Monitor, Dual-Boot Manager, NTOSKRNL 6.2 kernel, and 7 screensavers (Bubbles, Mystify, Ribbons, 3D Maze, Custom 3D Text, Minecraft Open World & Skyblock). |
| **`Win31/`** | **Windows 3.1** | Cooperative multitasking `KRNL386` kernel, classic 1992 VGA GDI window manager, Microsoft SkiFree, Minesweeper, Program Manager, Notepad, Calculator, Clock, Paintbrush, File Manager, Control Panel, MS-DOS Prompt, and Kernel Monitor. |
| **`FileExplorer/`** | **File Explorer** | Windows 11 Dark Fluent UI with expandable Left Folder Tree, USB/stick mouse + `B+Stick` slow precision mode, multi-select, drag-and-drop, inline syntax-highlighted Code Editor (Python/JSON/fold/unfold + resizable 40% OSK), Image Editor (crop, resize, brightness/contrast, pencil + AA), inline thumbnails, and `.zip`/`.7z`/`.rar` extraction + `.zip`/`.7z` compression. |
| **`RadioGarden/`** | **Earth Radio** | 3D OpenGL ES2 globe (Vector Continent Outlines & Satellite styles), 12,800+ glowing city beacons, deep zoom, World Tour random station jumper, live FFT spectrum analyzer, and mpv streaming. |
| **`PHRadio/`** | **PH Radio** | Philippine online radio, podcasts, and Top 40 player with live Winamp/Bar/Sine-Wave FFT visualizers, full-screen Apple-style Cover-Flow, favorites, and Pocket Mode. |
| **`BoxartScraper/`** | **Boxart Scraper** | Windows 8-style Libretro Thumbnails boxart downloader and non-destructive muOS `global.json` ROM name cleaner with clickable KPI panels (`MISSING ART`, `HAVE BOXART`, etc.), multi-select checkboxes, `Select All`, and per-game scraping. |
| **`RomDownloader/`** | **ROM Downloader** | Pluggable provider ROM downloader (`Internet Archive`, `Homebrew Hub`, and user-extensible `Custom HTTP Sites`) with live search OSK and automatic/on-demand `.zip`/`.7z`/`.rar` extraction straight into muOS ROM folders. |
| **`WiFiManager/`** | **WiFi Manager** | Standalone native SDL2 Wi-Fi scanner, saved profile manager, and password OSK. |
| **`ModernWebBrowser/`** | **Modern Web Browser** | GTK3 + WebKit2 HTML5 browser with evdev gamepad cursor/scroll and built-in virtual keyboard. |

## Deploying to Your Anbernic

Each app includes its own `deploy.py` script (uses SSH/SFTP via `paramiko`). Set `ANBERNIC_HOST` to your device's IP address:

```powershell
$env:ANBERNIC_HOST = "192.168.1.57"
python Win8/deploy.py
```

## Architecture & Standards

All apps follow modular **SOLID** package architecture (`apps/`, `screensavers/`, `explorer/`, `earth_radio/`, `radio_core/`, `wifi_core/`, `browser_core/`, `core/`, `providers/`, `ui/`) with ARM64/Mali-G31 optimizations (SDL2 blend-mode state caching, reusable rects/VBOs, text metric & texture caching, and safe `ondemand` CPU governor). See [.agents/rules/solid_anbernic.md](.agents/rules/solid_anbernic.md).
