#!/usr/bin/env python3
"""Native Wi-Fi Manager UI Views (Network List, Signal Bars, Badges & Password OSK Modal)."""

import time

from wifi_core.sdl_gfx import sdl


class WiFiViewsMixin:
    """Single-responsibility SDL2 UI renderer for WiFi Manager."""

    def draw_signal_bars(self, x, y, bars, is_active=False):
        # 4 bars indicator
        w = 4
        gap = 3
        h_max = 18
        for i in range(1, 5):
            bx = x + (i - 1) * (w + gap)
            bh = int(h_max * (i / 4.0))
            by = y + h_max - bh
            if i <= bars:
                if is_active:
                    self.fill_rect(bx, by, w, bh, 0, 230, 118) # Emerald Green
                else:
                    self.fill_rect(bx, by, w, bh, 0, 229, 255) # Cyan Accent
            else:
                self.fill_rect(bx, by, w, bh, 55, 71, 79) # Dim Gray

    def draw_badge(self, text, x, y, bg_rgb, fg_rgb=(255, 255, 255)):
        tw, th = self.measure_text(text, self.font_small)
        pad_x = 5
        pad_y = 2
        bw = tw + pad_x * 2
        bh = th + pad_y * 2
        self.fill_rect(x, y, bw, bh, bg_rgb[0], bg_rgb[1], bg_rgb[2])
        self.render_text(text, x + pad_x, y + pad_y, self.font_small, fg_rgb[0], fg_rgb[1], fg_rgb[2])
        return bw

    # Main Render Pipeline
    def draw_screen(self):
        # Clear Mali-G31 tile buffer every frame
        self.set_color(15, 17, 26, 255)
        sdl.SDL_RenderClear(self.rend)
        # 1. Background
        self.fill_rect(0, 0, 640, 480, 15, 17, 26) # Deep dark background

        # 2. Header Bar
        self.fill_rect(0, 0, 640, 42, 20, 23, 36)
        self.set_color(42, 47, 76)
        sdl.SDL_RenderDrawLine(self.rend, 0, 42, 640, 42)

        self.render_text("muOS Wi-Fi", 18, 11, self.font_title, 0, 229, 255)
        self.draw_badge("STANDALONE", 125, 13, (0, 70, 90), (0, 229, 255))

        # Scan Indicator
        if self.engine.is_scanning:
            dots = "." * (int(time.time() * 3) % 4)
            self.render_text(f"Scanning{dots}", 510, 13, self.font_small, 0, 229, 255)
        else:
            self.render_text("(X) Scan", 550, 13, self.font_small, 144, 164, 174)

        # 3. Connection Status Card
        card_y = 50
        st = self.engine.status
        is_conn = st.get("state") == "connected"

        if is_conn:
            self.fill_rect(14, card_y, 612, 48, 16, 38, 30) # Subtle green tint
            self.draw_rect(14, card_y, 612, 48, 0, 230, 118, 120)
            # Dot
            self.fill_rect(26, card_y + 19, 10, 10, 0, 230, 118)
            label = f"Connected: {st.get('ssid')}"
            self.render_text(label, 44, card_y + 14, self.font_bold, 255, 255, 255)

            details = f"IP: {st.get('ip') or '--'}  |  {st.get('signal_dbm')} dBm  |  {st.get('bitrate') or '--'}"
            self.render_text(details, 300, card_y + 16, self.font_small, 176, 190, 197)
        else:
            self.fill_rect(14, card_y, 612, 48, 26, 29, 45)
            self.draw_rect(14, card_y, 612, 48, 42, 47, 76)
            self.fill_rect(26, card_y + 19, 10, 10, 144, 164, 174)
            msg = self.engine.connecting_msg or "Not Connected"
            self.render_text(msg, 44, card_y + 14, self.font_bold, 176, 190, 197)
            if not self.engine.connecting_msg:
                self.render_text("Press (A) on any Saved network below to reconnect", 230, card_y + 16, self.font_small, 0, 229, 255)

        # 4. Network List
        list_y = 106
        item_h = 60
        gap = 6

        nets = self.engine.networks
        if not nets:
            self.render_text("No networks detected. Press (X) to Scan.", 320, 240, self.font_item, 144, 164, 174, align="center")
        else:
            # Scroll window clamping
            if self.selected_index < self.scroll_offset:
                self.scroll_offset = self.selected_index
            elif self.selected_index >= self.scroll_offset + self.visible_count:
                self.scroll_offset = self.selected_index - self.visible_count + 1

            active_ssid = self.engine.status.get("ssid") if self.engine.status.get("state") == "connected" else ""
            for i in range(self.visible_count):
                idx = self.scroll_offset + i
                if idx >= len(nets):
                    break
                net = nets[idx]
                iy = list_y + i * (item_h + gap)
                is_active = bool(active_ssid and net["ssid"] == active_ssid)
                is_sel = (idx == self.selected_index) and not self.in_modal

                # Background
                if is_sel:
                    self.fill_rect(14, iy, 612, item_h, 30, 36, 60)
                    self.draw_rect(14, iy, 612, item_h, 0, 229, 255) # Glowing cyan border
                else:
                    self.fill_rect(14, iy, 612, item_h, 24, 27, 42)
                    self.draw_rect(14, iy, 612, item_h, 38, 43, 68)

                # Saved indicator left bar
                if net.get("is_saved"):
                    self.fill_rect(14, iy, 4, item_h, 0, 229, 255)

                # Signal Bars
                self.draw_signal_bars(26, iy + 21, net.get("bars", 1), is_active=is_active)

                # SSID Title
                self.render_text(net["ssid"], 60, iy + 10, self.font_item, 255, 255, 255)

                # Badges row
                bx = 60
                by = iy + 33
                if is_active:
                    bx += self.draw_badge("CONNECTED", bx, by, (0, 70, 40), (0, 230, 118)) + 6
                if net.get("is_saved"):
                    bx += self.draw_badge("★ SAVED", bx, by, (0, 60, 80), (0, 229, 255)) + 6
                bx += self.draw_badge(net.get("band", "2.4G"), bx, by, (38, 44, 73), (144, 164, 174)) + 6
                bx += self.draw_badge(net.get("security", "WPA2"), bx, by, (32, 36, 59), (207, 216, 220)) + 6
                if net.get("band") == "Saved" and not is_active:
                    self.render_text("Profile Ready", bx + 4, by + 1, self.font_small, 0, 229, 255)
                else:
                    self.render_text(f"{net.get('signal_dbm')} dBm", bx + 4, by + 1, self.font_small, 120, 144, 156)

                # Action button hint on the right
                if is_active:
                    self.draw_badge("(A) Disconnect", 510, iy + 18, (70, 20, 20), (255, 82, 82))
                elif net.get("is_saved"):
                    self.draw_badge("(A) Connect", 530, iy + 18, (0, 80, 100), (0, 229, 255))
                else:
                    self.draw_badge("(A) Connect", 530, iy + 18, (38, 44, 73), (255, 255, 255))

        # 5. Footer Bar (Key Legend)
        self.fill_rect(0, 444, 640, 36, 20, 23, 36)
        self.set_color(42, 47, 76)
        sdl.SDL_RenderDrawLine(self.rend, 0, 444, 640, 444)

        legend = " (A) Select/Connect   (B) Disconnect   (X) Scan   (Y) Forget   (START) Exit"
        self.render_text(legend, 14, 453, self.font_small, 176, 190, 197)

        # 6. Password Modal Dialog & On-Screen Keyboard
        if self.in_modal:
            self.draw_modal()

        # Present
        sdl.SDL_RenderPresent(self.rend)

    def draw_modal(self):
        # Backdrop dimming
        self.fill_rect(0, 0, 640, 480, 0, 0, 0, 200)

        # Modal Window
        mx = 30
        my = 20
        mw = 580
        mh = 440
        self.fill_rect(mx, my, mw, mh, 20, 24, 38)
        self.draw_rect(mx, my, mw, mh, 0, 229, 255)

        # Title
        title = f"Connect to \"{self.modal_ssid}\""
        self.render_text(title, mx + 16, my + 14, self.font_bold, 0, 229, 255)

        # Subtitle / Security
        sec_info = f"Security: {self.modal_security}  |  (★ Password will be permanently saved)"
        self.render_text(sec_info, mx + 16, my + 34, self.font_small, 144, 164, 174)

        # Input Box
        ix = mx + 16
        iy = my + 54
        iw = mw - 32
        ih = 36
        self.fill_rect(ix, iy, iw, ih, 13, 16, 26)
        self.draw_rect(ix, iy, iw, ih, 42, 47, 76)

        # Display text (masked or plain)
        if self.input_text:
            disp_str = self.input_text if self.show_password else ("•" * len(self.input_text))
            self.render_text(disp_str, ix + 12, iy + 8, self.font_bold, 255, 255, 255)
        else:
            self.render_text("Enter password using D-Pad keyboard below...", ix + 12, iy + 9, self.font_small, 100, 116, 139)

        # Cursor bar blinking
        if int(time.time() * 2) % 2 == 0:
            cx = ix + 14 + len(self.input_text) * 9
            self.fill_rect(cx, iy + 7, 2, 22, 0, 229, 255)

        # Eye icon / mode
        eye_text = "[SHOW]" if self.show_password else "[HIDE]"
        self.render_text(f"(Y) {eye_text}", ix + iw - 80, iy + 9, self.font_small, 0, 229, 255)

        # Render On-Screen Keyboard Grid
        grid = self.get_osk_grid()
        ky_start = my + 104
        kh = 40
        gap = 6

        for r_idx, row in enumerate(grid):
            num_keys = len(row)
            kw = (mw - 32 - (num_keys - 1) * gap) // num_keys
            total_row_w = num_keys * kw + (num_keys - 1) * gap
            kx_start = mx + 16 + (mw - 32 - total_row_w) // 2
            ky = ky_start + r_idx * (kh + gap)

            for c_idx, key in enumerate(row):
                kx = kx_start + c_idx * (kw + gap)
                is_cur = (r_idx == self.osk_row and c_idx == self.osk_col)

                # Special action keys styling
                is_action = key in ("CONNECT", "CANCEL", "DEL", "CLEAR", "SPACE")
                if is_cur:
                    self.fill_rect(kx, ky, kw, kh, 0, 229, 255)
                    self.draw_rect(kx, ky, kw, kh, 255, 255, 255)
                    text_col = (0, 0, 0)
                else:
                    if key == "CONNECT":
                        self.fill_rect(kx, ky, kw, kh, 0, 80, 100)
                        text_col = (0, 229, 255)
                    elif key == "CANCEL":
                        self.fill_rect(kx, ky, kw, kh, 60, 20, 20)
                        text_col = (255, 82, 82)
                    elif key in ("DEL", "CLEAR"):
                        self.fill_rect(kx, ky, kw, kh, 45, 30, 45)
                        text_col = (255, 180, 200)
                    else:
                        self.fill_rect(kx, ky, kw, kh, 30, 36, 56)
                        text_col = (236, 239, 241)
                    self.draw_rect(kx, ky, kw, kh, 45, 52, 80)

                self.render_text(key, kx + kw // 2, ky + (kh - 16) // 2, self.font_key, text_col[0], text_col[1], text_col[2], align="center")

        # Modal Help Footer
        hint = "D-Pad: Move Cursor  |  (A): Type Key  |  (X): Backspace  |  (START): Connect  |  (B): Cancel"
        self.render_text(hint, mx + mw // 2, my + mh - 24, self.font_small, 144, 164, 174, align="center")

    # Input Handlers
