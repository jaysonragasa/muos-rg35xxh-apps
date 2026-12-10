#!/usr/bin/env python3
"""
Native Graphical Wi-Fi Manager for muOS (Anbernic RG35XX H)
Modular SOLID orchestrator delegating to wifi_core/:
  - wifi_core/constants.py  : Paths & OSK keyboard layouts
  - wifi_core/sdl_gfx.py    : Optimized SDL2/TTF renderer (LRU text cache + blend/rect cache)
  - wifi_core/engine.py     : Wi-Fi scanning, saved profiles & async muOS connection engine
  - wifi_core/views.py      : Network list, signal bars, badges & password OSK modal
  - wifi_core/input_ctrl.py : Gamepad D-Pad, A/B/X/Y & OSK key controller
"""

import ctypes
import os
import sys
import time

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from wifi_core.engine import WiFiEngine
from wifi_core.input_ctrl import WiFiInputMixin
from wifi_core.sdl_gfx import WiFiGfxMixin, sdl, ttf
from wifi_core.views import WiFiViewsMixin


class NativeWiFiApp(WiFiGfxMixin, WiFiViewsMixin, WiFiInputMixin):
    def __init__(self):
        # 1. Initialize SDL & TTF
        sdl.SDL_Init(0x00000220) # VIDEO | JOYSTICK
        ttf.TTF_Init()

        # 2. Window & Renderer
        self.win = sdl.SDL_CreateWindow(b"muOS Native Wi-Fi", 0, 0, 640, 480, 0)
        self.rend = sdl.SDL_CreateRenderer(self.win, -1, 0x00000002) # ACCELERATED
        if not self.rend:
            self.rend = sdl.SDL_CreateRenderer(self.win, -1, 0x00000001) # SOFTWARE

        # Blend mode for alpha transparency
        sdl.SDL_SetRenderDrawBlendMode(self.rend, 1)
        self._init_gfx_caches()

        # 3. Load Fonts
        app_dir = os.path.dirname(os.path.abspath(__file__))
        cand_sans = [
            os.path.join(app_dir, "fonts", "DejaVuSans.ttf"),
            "/mnt/mmc/MUOS/application/WiFi Manager/fonts/DejaVuSans.ttf",
            "/opt/muos/share/emulator/mreader/resources/fonts/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
        cand_mono = [
            os.path.join(app_dir, "fonts", "DejaVuSansMono.ttf"),
            "/mnt/mmc/MUOS/application/WiFi Manager/fonts/DejaVuSansMono.ttf",
            "/opt/muos/share/emulator/mreader/resources/fonts/DejaVuSansMono.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        ]

        font_base = None
        for p in cand_sans:
            if os.path.exists(p):
                font_base = p.encode("utf-8")
                break
        if not font_base:
            font_base = b"/opt/muos/share/emulator/mreader/resources/fonts/DejaVuSans.ttf"

        font_mono = None
        for p in cand_mono:
            if os.path.exists(p):
                font_mono = p.encode("utf-8")
                break
        if not font_mono:
            font_mono = b"/opt/muos/share/emulator/mreader/resources/fonts/DejaVuSansMono.ttf"

        self.font_title = ttf.TTF_OpenFont(font_base, 18)
        self.font_item = ttf.TTF_OpenFont(font_base, 15)
        self.font_bold = ttf.TTF_OpenFont(font_base, 14)
        self.font_small = ttf.TTF_OpenFont(font_base, 11)
        self.font_key = ttf.TTF_OpenFont(font_mono, 13)

        # 4. Open Joystick
        self.joy = sdl.SDL_JoystickOpen(0) if sdl.SDL_NumJoysticks() > 0 else None

        # 5. Engine
        self.engine = WiFiEngine()
        self.engine.update_status()
        self.engine.trigger_scan()

        # 6. UI State
        self.running = True
        self.selected_index = 0
        self.scroll_offset = 0
        self.visible_count = 5

        # Modal Keyboard State
        self.in_modal = False
        self.modal_ssid = ""
        self.modal_security = ""
        self.input_text = ""
        self.show_password = False
        self.osk_shift = False
        self.osk_syms = False
        self.osk_row = 1
        self.osk_col = 0

        # Input debounce
        self.last_nav_time = 0


    def run(self):
        ev = ctypes.create_string_buffer(64)
        last_status_poll = time.time()

        while self.running:
            # Event polling
            while sdl.SDL_PollEvent(ev):
                etype = int.from_bytes(ev.raw[0:4], "little")

                if etype == 0x100: # SDL_QUIT
                    self.running = False

                elif etype == 0x300: # SDL_KEYDOWN
                    sym = int.from_bytes(ev.raw[20:24], "little")
                    if sym in (27, 113): # Esc or 'q'
                        if self.in_modal: self.in_modal = False
                        else: self.running = False
                    elif sym == 1073741906: # Up
                        self.handle_dpad(0, -1)
                    elif sym == 1073741905: # Down
                        self.handle_dpad(0, 1)
                    elif sym == 1073741904: # Left
                        self.handle_dpad(-1, 0)
                    elif sym == 1073741903: # Right
                        self.handle_dpad(1, 0)
                    elif sym in (13, 32): # Enter / Space
                        self.on_button_a()

                elif etype == 0x603: # SDL_JOYBUTTONDOWN
                    btn = int(ev.raw[12])
                    if btn in (10, 11): # START / MENU
                        if self.in_modal:
                            self.in_modal = False
                            self.engine.connect_async(self.modal_ssid, self.input_text)
                        else:
                            self.running = False
                    elif btn == 3: # A
                        self.on_button_a()
                    elif btn == 4: # B
                        self.on_button_b()
                    elif btn == 6: # X
                        self.on_button_x()
                    elif btn == 5: # Y
                        self.on_button_y()

            # Joystick D-Pad Hat & Analog Stick Polling
            if self.joy:
                hat = sdl.SDL_JoystickGetHat(self.joy, 0)
                if hat & 1: self.handle_dpad(0, -1)
                elif hat & 4: self.handle_dpad(0, 1)
                elif hat & 8: self.handle_dpad(-1, 0)
                elif hat & 2: self.handle_dpad(1, 0)

                # Analog left stick
                ax0 = sdl.SDL_JoystickGetAxis(self.joy, 0)
                ax1 = sdl.SDL_JoystickGetAxis(self.joy, 1)
                if abs(ax0) > 16000:
                    self.handle_dpad(1 if ax0 > 0 else -1, 0)
                elif abs(ax1) > 16000:
                    self.handle_dpad(0, 1 if ax1 > 0 else -1)

            # Periodic status poll (every 3 seconds)
            if time.time() - last_status_poll > 3.0:
                self.engine.update_status()
                last_status_poll = time.time()

            # Render frame
            self.draw_screen()
            time.sleep(0.033) # Smooth & thermally cool ~30 FPS

        # Cleanup
        self._clear_gfx_caches()
        if self.joy:
            sdl.SDL_JoystickClose(self.joy)
        ttf.TTF_CloseFont(self.font_title)
        ttf.TTF_CloseFont(self.font_item)
        ttf.TTF_CloseFont(self.font_bold)
        ttf.TTF_CloseFont(self.font_small)
        ttf.TTF_CloseFont(self.font_key)
        ttf.TTF_Quit()
        sdl.SDL_DestroyRenderer(self.rend)
        sdl.SDL_DestroyWindow(self.win)
        sdl.SDL_Quit()

def main():
    app = NativeWiFiApp()
    app.run()

if __name__ == "__main__":
    main()
