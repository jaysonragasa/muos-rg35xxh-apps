# MuOS Applications for Anbernic RG35XX H

A collection of native Python / SDL2 / OpenGL ES2 applications built for the **Anbernic RG35XX H** running **MustardOS (muOS)** (`640×480`, ARM64 / Mali-G31).

---

## Applications & Screenshots

### 1. MuOS Live Tiles (`Win8/`)
Modern Metro-style Start Screen shell for muOS with animated Live Tiles (`slide_up` & 3D cosine flip), custom Start Screen drag-and-drop & tile resizing, Charms Bar, A–Z **All Apps** directory with **Semantic Zoom** letter jump grid, Open-Meteo Weather, Live RSS News, Photos, **MuBox Games** (with Core / Governor / Control Scheme / Glyph Tag options), Task Manager, System Monitor, NTOSKRNL 6.2 kernel, **11 screensavers** (Bubbles, Mystify, Ribbons, 3D Maze, Custom 3D Text, Minecraft Open World & Skyblock, 3D Pipes Win 95, Matrix Reloaded, Neon Aquarium Top-Down, and Starfield + Asteroids), and the **Blue Dual-Boot Selection Manager** (*"Choose an operating system"*: **MuOS Live Tiles**, **MustardOS (muOS)**, or **Win3.1.Clone** with configurable default OS, auto-boot countdown timer, and instant `[B]` fail-safe to stock muOS).

> **Dual-Boot Selection Note:** `MuOS_Live_Tiles.muxapp` bundles `boot_manager.py` and the in-app Dual-Boot toggle in Settings. On a fresh muOS installation, run `python Win8/install_dualboot.py` once from your PC to safely hook `/opt/muos/script/mux/frontend.sh` (automatically preserves an untouched `/opt/muos/script/mux/frontend.sh.bak`, validates syntax with `sh -n`, and can be toggled OFF in Settings or completely removed anytime with `python Win8/install_dualboot.py --uninstall`).

| Start Screen & Charms Bar | Dual-Boot Selection Manager |
| :---: | :---: |
| ![MuOS Live Tiles Start Screen](screenshots/win8_start.png) | ![MuOS Live Tiles Dual-Boot Manager](screenshots/win8_dualboot.png) |

| All Apps (A–Z Letter Groups) | Semantic Zoom Jump to Letter |
| :---: | :---: |
| ![MuOS Live Tiles All Apps A-Z](screenshots/win8_allapps.png) | ![MuOS Live Tiles Semantic Zoom](screenshots/win8_allapps_zoom.png) |

| MuBox Games Library | Minecraft Open World Screensaver | Win 98 3D Maze Screensaver |
| :---: | :---: | :---: |
| ![MuBox Games](screenshots/win8_games.png) | ![Minecraft Open World](screenshots/win8_minecraft.png) | ![3D Maze Screensaver](screenshots/win8_maze3d.png) |

| 3D Pipes (Win 95) | Matrix Reloaded | Neon Aquarium (Top-Down) | Starfield + Asteroids |
| :---: | :---: | :---: | :---: |
| ![3D Pipes Win 95](screenshots/win8_pipes3d.png) | ![Matrix Reloaded](screenshots/win8_matrix.png) | ![Neon Aquarium Top-Down](screenshots/win8_neon_aquarium.png) | ![Starfield + Asteroids](screenshots/win8_starfield.png) |

---

### 2. Win3.1.Clone (`Win31/`)
Cooperative multitasking `KRNL386` kernel, classic 1992 VGA GDI window manager, SkiFree, Minesweeper, Program Manager, Notepad, Calculator, Clock, Paintbrush, File Manager, Control Panel, DOS Prompt, and Kernel Monitor.

| Classic Desktop & Multitasking | SkiFree |
| :---: | :---: |
| ![Win3.1.Clone Desktop](screenshots/win31_desktop.png) | ![Win3.1.Clone SkiFree](screenshots/win31_skifree.png) |

---

### 3. File Explorer (`FileExplorer/`)
Windows 11 Dark Fluent UI with expandable Left Folder Tree, USB/stick mouse + `B+Stick` slow precision mode, multi-select, drag-and-drop, inline syntax-highlighted Code Editor (Python/JSON/fold/unfold + resizable 40% OSK), Image Editor (crop, resize, brightness/contrast, pencil + AA), inline thumbnails, and `.zip` / `.7z` / `.rar` extraction + `.zip` / `.7z` compression.

| Folder Tree & File List | Inline Code Editor | Image Editor |
| :---: | :---: | :---: |
| ![File Explorer](screenshots/file_explorer.png) | ![Code Editor](screenshots/file_explorer_editor.png) | ![Image Editor](screenshots/file_explorer_image.png) |

---

### 4. Earth Radio (`RadioGarden/`)
3D OpenGL ES2 globe (Vector Continent Outlines & Satellite styles), 12,845 glowing city beacons, deep zoom, World Tour random station jumper, live FFT spectrum analyzer, and seamless background `mpv` streaming with zero-gap ALT+TAB Task Switcher re-attach.

| Vector Continent Outlines | Satellite World Tour |
| :---: | :---: |
| ![Earth Radio Outline](screenshots/earth_radio_outline.png) | ![Earth Radio Satellite](screenshots/earth_radio_satellite.png) |

---

### 5. PH Radio (`PHRadio/`)
Philippine online radio, podcasts, and Top 40 player with live Winamp / Bar / Sine-Wave FFT visualizers, full-screen Apple-style Cover-Flow, favorites, Pocket Mode, and **seamless Background Playback** (keeps `mpv` playing with zero audio interruption when switching apps via ALT+TAB or returning to muOS, and re-attaches live when reopened).

| Live Winamp FFT Spectrum | Full-Screen Cover-Flow |
| :---: | :---: |
| ![PH Radio Player](screenshots/ph_radio_player.png) | ![PH Radio Cover-Flow](screenshots/ph_radio_coverflow.png) |

---

### 6. Boxart Scraper (`BoxartScraper/`)
Windows 8-style Libretro Thumbnails boxart downloader and non-destructive muOS `global.json` ROM name cleaner with clickable KPI panels (`ROMS IN SCOPE`, `HAVE BOXART`, `MISSING ART`, `DOWNLOADED`), multi-select checkboxes, `Select All`, and per-game scraping.

![Boxart Scraper](screenshots/boxart_scraper.png)

---

### 7. WiFi Manager (`WiFiManager/`)
Standalone native SDL2 Wi-Fi scanner, saved profile manager, signal strength indicator, and built-in password on-screen keyboard.

![WiFi Manager](screenshots/wifi_manager.png)

---

### 8. Modern Web Browser (`ModernWebBrowser/`)
GTK3 + WebKit2 HTML5 browser with Linux evdev gamepad cursor/scroll control and built-in virtual keyboard.

![Modern Web Browser](screenshots/modern_web_browser.png)

---

### 9. Bluetooth Audio Receiver (`BluetoothAudioReceiver/`)
Turns your Anbernic RG35XX H into a wireless **Bluetooth A2DP Speaker & Media Controller** for Spotify, YouTube, or any phone audio via the onboard RTL8821CS chip, BlueZ 5.72, and PipeWire. Features Just-Works auto-pairing, live AVRCP track metadata & Play/Pause/Next/Prev/Phone Volume remote controls, **Controller Only Mode (`[Y]` toggle)** that releases A2DP audio back to your phone/earbuds while switching to a full-screen Media Remote Deck, **live CD / Album Cover Art** (async iTunes + Deezer lookup with offline LRU disk cache and peeking spinning CD sleeve), automatic full-gain Bluetooth input unlock + **Software Amp Boost (`1.0x–3.2x`, `L2`/`R2`)**, 4 real-time PipeWire FFT visualizers (**Spotify EQ**, **Winamp LED**, **Oscilloscope**, **Neon Mirror**), persistent paired devices, background playback toggle, and **Battery-Saving Pocket Mode (`[START]` or configurable Auto Screen-Off)** with muOS idle-mute inhibition and paused FFT capture so audio never stops when the screen turns off.

| Bluetooth Speaker Mode (Album Cover + Live FFT) | Media Controller Mode (Audio on Phone) |
| :---: | :---: |
| ![Bluetooth Audio Receiver](screenshots/bluetooth_audio_receiver.png) | ![Bluetooth Media Controller Mode](screenshots/bluetooth_controller_mode.png) |

---

### 10. Vice Blocks 3D / GTA 3D (`GTA3D/`)
Hardware-accelerated OpenGL ES 2.0 low-poly 3D open-world GTA action game: explore a 6×6 block Vice City with parks, neon rooftops, and an ocean boardwalk; walk, sprint, jump, punch combo, and shoot (`Fists`, `9mm Pistol`, `Uzi SMG`, `Shotgun`); hijack & drive 3D cars with arcade drift physics; outrun smart civilians, lane-following traffic, and 5-Star Police cruisers with a live rotating radar minimap and procedural SFX.

![Vice Blocks 3D (GTA 3D)](screenshots/gta3d.png)

---

### 11. Counter-Strike 3D / CS 3D (`CS3D/`)
Zero-flicker Mali-G31 OpenGL ES 2.0 5v5 tactical first-person shooter on a Dust2-inspired 3D arena (`de_dustblocks`: Bombsites A & B, Mid Double Doors, Long A, B Tunnels). Includes smart BFS-waypoint CT/T bots, **Buy Menu** (`AK-47`, `M4A4`, `AWP` with `L2` sniper scope, `MP9`, `Nova`, `HE Grenade`, `Armor`, `Defuse Kit`), depth-cleared 3D weapon viewmodels, headshots with golden hitmarker & *"dink"* SFX, C4 plant/defuse, spectator bot takeover, rotating radar, killfeed, and live 5v5 K/D scoreboard.

![Counter-Strike 3D (CS 3D)](screenshots/cs3d.png)

---

### 12. Sea Simulator (`SeaSim/`)
Realistic top-down **Coastal Cove** & **Open Ocean** pixel simulation running natively on the Mali-G31 GPU via OpenGL ES 2.0 (60 FPS @ 640×480, `2.4 ms/frame`): deep sapphire reef troughs transitioning into electric-cyan shallows, billowing crashing whitewater surf, scalloped advancing/receding glassy beach swash tongues, glistening darkened wet sand, warm apricot-cream beach sand with 3D weathered coastal boulders & craggy limestone cliffs, ocean-breeze swaying tropical jungle canopy, interactive Left-Stick water wake & `[A]` ripple splashes, `[Hold X]` whirlpool vortices, `[Y]` rogue swell surges, **6 Sea Scenes** (*Tropical Cove*, *Sunset Cove*, *Bioluminescent Cove*, *Deep Pacific*, *Stormy Atlantic*, *Bioluminescent Sea*), selectable **Pixel Scale (`1x Native` .. `4x Chunky Pixel`)**, auto-hiding HUD, and procedural ambient ocean surf audio (`[SELECT]`).

| Tropical Cove (1x Native 640×480) | Tropical Cove (2x Crisp Pixel Mode) |
| :---: | :---: |
| ![Sea Simulator Tropical Cove](screenshots/sea_simulator_cove.png) | ![Sea Simulator Tropical Cove 2x Pixel](screenshots/sea_simulator_cove_pixel.png) |

| Bioluminescent Cove (Midnight Surf) | Deep Pacific Open Ocean (1x Native) |
| :---: | :---: |
| ![Sea Simulator Bioluminescent Cove](screenshots/sea_simulator_biolum_cove.png) | ![Sea Simulator Deep Pacific](screenshots/sea_simulator.png) |

---

### 13. ALT+TAB Task Switcher (`TaskSwitcher/`)
System-wide **ALT+TAB Task Switcher & Background Audio Manager** for muOS (`640×480`, 60 FPS SDL2): press **`MENU + R1`** anywhere (configurable: `MENU+R1`, `MENU+L1`, `MENU+SELECT`, `SELECT+R1`) to open a smooth card carousel of your open & recent apps with live screen thumbnails, MRU app switching, a **Quick Launch Drawer (`[SELECT]`)** for all installed apps and muOS menus, a **Live Background Audio Bar** with instant `[Y]` Play/Pause (plus global **`MENU + Y`** Play/Pause without even switching apps!), `[X]` app closing, and RetroArch double-tap safety. Works seamlessly across both **stock MustardOS** and **MuOS Live Tiles** with zero-gap background audio handoff for **PH Radio**, **Earth Radio**, and **Bluetooth Audio Receiver**.

> **Global Hotkey Router Note:** Run `python TaskSwitcher/install_switcher.py` once from your PC to safely install the reversible ALT+TAB router hook into `/opt/muos/script/mux/frontend.sh` (coexists cleanly with MuOS Live Tiles Dual-Boot, validates with `sh -n`, and supports `--uninstall`).

![ALT+TAB Task Switcher](screenshots/task_switcher.png)

---

### 14. Pocket AI (`PocketAI/`)
**Offline + Online hybrid LLM chat** for the Anbernic RG35XX H: seamlessly switch between **100% offline local GGUF models** running natively on the Allwinner H700 ARM64 CPU via **`llama.cpp`** (*SmolLM2 135M/360M*, *Gemma 3 270M*, *Qwen2.5 0.5B*, *Qwen3 0.6B* — with resumable in-app downloader & auto ARM64 engine installer) AND **Online Cloud & Home-LAN OpenAI-compatible models** — including **5 zero-key `FREE READY` OVHcloud models** out of the box (*Llama 3.3 70B*, *DeepSeek V4.1 Flash*, *Mistral Small 3.2 24B*, *Gemma 4 26B*, *GPT-OSS 120B*), optional BYOK cloud APIs (*Google Gemini 2.5 Flash/Lite*, *Groq Llama 3.3 70B / 3.1 8B*, *OpenRouter Free Auto*, *DeepSeek V3*, *OpenAI GPT-4o Mini*), plus **Home PC Ollama & LM Studio** with `[SELECT]` live `/v1/models` auto-discovery and custom JSON endpoints. Switching to an online/LAN model automatically shuts down local `llama-server` to free RAM (~835 MB free) & save battery. Includes real-time SSE token streaming, **5 switchable AI Personas** (`[L1/R1]`), 1-tap **Quick Prompts** + QWERTY OSK + **USB Keyboard** support, and live `tok/s` / RAM / H700 thermal telemetry.

| Offline Local LLM Chat (`llama.cpp`) | Online Cloud & LAN Model Switcher (`[Y]`) |
| :---: | :---: |
| ![Pocket AI Offline Local LLM](screenshots/pocket_ai.png) | ![Pocket AI Online Cloud & LAN Models](screenshots/pocket_ai_online.png) |

---

## Deploying to Your Anbernic

### Option 1: Install `.muxapp` Packages via muOS Archive Manager (Recommended)
1. Download any individual `.muxapp` package (or all 14 from the latest bundle) on the **[GitHub Releases](https://github.com/jaysonragasa/muos-rg35xxh-apps/releases)** page.
2. Copy the `.muxapp` file(s) to `/mnt/mmc/ARCHIVE/` on your SD card (via SD card reader or SFTP).
3. On your Anbernic, open **Applications → Archive Manager** and select each `.muxapp` to install directly into `/mnt/mmc/MUOS/application/`.

To build all 14 `.muxapp` packages locally from source:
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

All apps follow modular **SOLID** package architecture (`shell/`, `apps/`, `screensavers/`, `explorer/`, `earth_radio/`, `radio_core/`, `wifi_core/`, `browser_core/`, `bt_core/`, `gta_core/`, `cs_core/`, `sea_core/`, `switcher_core/`, `ai_core/`) with ARM64/Mali-G31 optimizations (SDL2 blend-mode state caching, reusable rects/VBOs, text metric & texture caching, direct `dispdbg` backlight Pocket Mode, and safe `ondemand` CPU governor). See [.agents/rules/solid_anbernic.md](.agents/rules/solid_anbernic.md).
