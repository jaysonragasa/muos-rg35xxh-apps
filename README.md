# muos-rg35xxh-apps

A collection of native Python / SDL2 / OpenGL ES2 applications built for the **Anbernic RG35XX H** running **MustardOS (muOS)** (`640×480`, ARM64 / Mali-G31).

---

## Applications & Screenshots

### 1. Windows 8 Metro (`Win8/`)
Live Tiles (`slide_up` & 3D cosine flip), drag-and-drop & tile resizing, Charms Bar, Open-Meteo Weather, Live RSS News, Photos, Xbox Games (with Core / Governor / Control Scheme / Glyph Tag options), Task Manager, System Monitor, Dual-Boot Manager, NTOSKRNL 6.2 kernel, and 7 screensavers (Bubbles, Mystify, Ribbons, 3D Maze, Custom 3D Text, Minecraft Open World & Skyblock).

| Start Screen & Charms Bar | Xbox Games Library |
| :---: | :---: |
| ![Windows 8 Start Screen](screenshots/win8_start.png) | ![Windows 8 Xbox Games](screenshots/win8_games.png) |

| Minecraft Open World Screensaver | Win 98 3D Maze Screensaver |
| :---: | :---: |
| ![Minecraft Open World](screenshots/win8_minecraft.png) | ![3D Maze Screensaver](screenshots/win8_maze3d.png) |

---

### 2. Windows 3.1 (`Win31/`)
Cooperative multitasking `KRNL386` kernel, classic 1992 VGA GDI window manager, Microsoft SkiFree, Minesweeper, Program Manager, Notepad, Calculator, Clock, Paintbrush, File Manager, Control Panel, MS-DOS Prompt, and Kernel Monitor.

| Classic Desktop & Multitasking | Microsoft SkiFree |
| :---: | :---: |
| ![Windows 3.1 Desktop](screenshots/win31_desktop.png) | ![Windows 3.1 SkiFree](screenshots/win31_skifree.png) |

---

### 3. File Explorer (`FileExplorer/`)
Windows 11 Dark Fluent UI with expandable Left Folder Tree, USB/stick mouse + `B+Stick` slow precision mode, multi-select, drag-and-drop, inline syntax-highlighted Code Editor (Python/JSON/fold/unfold + resizable 40% OSK), Image Editor (crop, resize, brightness/contrast, pencil + AA), inline thumbnails, and `.zip` / `.7z` / `.rar` extraction + `.zip` / `.7z` compression.

| Folder Tree & File List | Inline Code Editor | Image Editor |
| :---: | :---: | :---: |
| ![File Explorer](screenshots/file_explorer.png) | ![Code Editor](screenshots/file_explorer_editor.png) | ![Image Editor](screenshots/file_explorer_image.png) |

---

### 4. Earth Radio (`RadioGarden/`)
3D OpenGL ES2 globe (Vector Continent Outlines & Satellite styles), 12,845 glowing city beacons, deep zoom, World Tour random station jumper, live FFT spectrum analyzer, and mpv streaming.

| Vector Continent Outlines | Satellite World Tour |
| :---: | :---: |
| ![Earth Radio Outline](screenshots/earth_radio_outline.png) | ![Earth Radio Satellite](screenshots/earth_radio_satellite.png) |

---

### 5. PH Radio (`PHRadio/`)
Philippine online radio, podcasts, and Top 40 player with live Winamp / Bar / Sine-Wave FFT visualizers, full-screen Apple-style Cover-Flow, favorites, and Pocket Mode.

| Live Winamp FFT Spectrum | Full-Screen Cover-Flow |
| :---: | :---: |
| ![PH Radio Player](screenshots/ph_radio_player.png) | ![PH Radio Cover-Flow](screenshots/ph_radio_coverflow.png) |

---

### 6. Boxart Scraper (`BoxartScraper/`)
Windows 8-style Libretro Thumbnails boxart downloader and non-destructive muOS `global.json` ROM name cleaner with clickable KPI panels (`ROMS IN SCOPE`, `HAVE BOXART`, `MISSING ART`, `DOWNLOADED`), multi-select checkboxes, `Select All`, and per-game scraping.

![Boxart Scraper](screenshots/boxart_scraper.png)

---

### 7. ROM Downloader (`RomDownloader/`)
Pluggable provider ROM downloader (`Internet Archive`, `Homebrew Hub`, and user-extensible `Custom HTTP Sites`) with live search OSK and automatic/on-demand `.zip` / `.7z` / `.rar` extraction straight into muOS ROM folders.

![ROM Downloader](screenshots/rom_downloader.png)

---

### 8. WiFi Manager (`WiFiManager/`)
Standalone native SDL2 Wi-Fi scanner, saved profile manager, signal strength indicator, and built-in password on-screen keyboard.

![WiFi Manager](screenshots/wifi_manager.png)

---

### 9. Modern Web Browser (`ModernWebBrowser/`)
GTK3 + WebKit2 HTML5 browser with Linux evdev gamepad cursor/scroll control and built-in virtual keyboard.

![Modern Web Browser](screenshots/modern_web_browser.png)

---

## Deploying to Your Anbernic

### Option 1: Install `.muxapp` Packages via muOS Archive Manager (Recommended)
1. Download any individual `.muxapp` package (or all 9 from the latest bundle) on the **[GitHub Releases](https://github.com/jaysonragasa/muos-rg35xxh-apps/releases)** page.
2. Copy the `.muxapp` file(s) to `/mnt/mmc/ARCHIVE/` on your SD card (via SD card reader or SFTP).
3. On your Anbernic, open **Applications → Archive Manager** and select each `.muxapp` to install directly into `/mnt/mmc/MUOS/application/`.

To build all 9 `.muxapp` packages locally from source:
```powershell
python build_muxapps.py
```
The verified `.muxapp` archives will be written to `dist/`.

### Option 2: Direct SSH/SFTP Deployment (Developers)
Each app includes its own `deploy.py` script (SSH/SFTP via `paramiko`). Set `ANBERNIC_HOST` to your device's IP address:

```powershell
$env:ANBERNIC_HOST = "192.168.1.57"
python Win8/deploy.py
```

## Architecture & Standards

All apps follow modular **SOLID** package architecture (`apps/`, `screensavers/`, `explorer/`, `earth_radio/`, `radio_core/`, `wifi_core/`, `browser_core/`, `core/`, `providers/`, `ui/`) with ARM64/Mali-G31 optimizations (SDL2 blend-mode state caching, reusable rects/VBOs, text metric & texture caching, and safe `ondemand` CPU governor). See [.agents/rules/solid_anbernic.md](.agents/rules/solid_anbernic.md).
