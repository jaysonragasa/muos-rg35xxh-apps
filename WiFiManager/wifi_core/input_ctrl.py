#!/usr/bin/env python3
"""Wi-Fi Manager Gamepad & On-Screen Keyboard Input Controller."""

import time

from wifi_core.constants import OSK_ROWS_LOWER, OSK_ROWS_UPPER, OSK_ROWS_SYMS


class WiFiInputMixin:
    """Handles D-Pad navigation, A/B/X/Y actions, and password OSK input."""

    def get_osk_grid(self):
        if self.osk_syms: return OSK_ROWS_SYMS
        return OSK_ROWS_UPPER if self.osk_shift else OSK_ROWS_LOWER


    def handle_osk_key(self, key):
        if key == "DEL":
            self.input_text = self.input_text[:-1]
        elif key == "CLEAR":
            self.input_text = ""
        elif key == "SPACE":
            self.input_text += " "
        elif key in ("SHIFT", "shift"):
            self.osk_shift = not self.osk_shift
        elif key in ("!#", "ABC"):
            self.osk_syms = not self.osk_syms
        elif key == "SHOW":
            self.show_password = not self.show_password
        elif key == "CANCEL":
            self.in_modal = False
        elif key == "CONNECT":
            self.in_modal = False
            self.engine.connect_async(self.modal_ssid, self.input_text)
        else:
            self.input_text += key

    def handle_dpad(self, dx, dy):
        now = time.time()
        if now - self.last_nav_time < 0.15: # Debounce
            return
        self.last_nav_time = now

        if self.in_modal:
            grid = self.get_osk_grid()
            num_rows = len(grid)
            self.osk_row = max(0, min(num_rows - 1, self.osk_row + dy))
            num_cols = len(grid[self.osk_row])
            self.osk_col = max(0, min(num_cols - 1, self.osk_col + dx))
        else:
            nets = self.engine.networks
            if nets:
                self.selected_index = max(0, min(len(nets) - 1, self.selected_index + dy))

    def on_button_a(self):
        if self.in_modal:
            grid = self.get_osk_grid()
            key = grid[self.osk_row][self.osk_col]
            self.handle_osk_key(key)
        else:
            nets = self.engine.networks
            if not nets or self.selected_index >= len(nets):
                return
            net = nets[self.selected_index]
            ssid = net["ssid"]

            active_ssid = self.engine.status.get("ssid") if self.engine.status.get("state") == "connected" else ""
            is_active = bool(active_ssid and ssid == active_ssid)

            if is_active:
                self.engine.disconnect_async()
            elif net.get("is_saved"):
                # Fast connect using remembered password!
                self.engine.connect_async(ssid)
            elif net.get("security") == "Open":
                self.engine.connect_async(ssid, "")
            else:
                # Open on-screen keyboard modal
                self.in_modal = True
                self.modal_ssid = ssid
                self.modal_security = net.get("security", "WPA2")
                self.input_text = ""
                self.osk_row = 1
                self.osk_col = 0

    def on_button_b(self):
        if self.in_modal:
            self.in_modal = False
        else:
            # Disconnect
            self.engine.disconnect_async()

    def on_button_x(self):
        if self.in_modal:
            # Backspace in modal
            self.input_text = self.input_text[:-1]
        else:
            # Trigger fresh scan
            self.engine.trigger_scan()

    def on_button_y(self):
        if self.in_modal:
            self.show_password = not self.show_password
        else:
            # Forget saved network
            nets = self.engine.networks
            if nets and self.selected_index < len(nets):
                ssid = nets[self.selected_index]["ssid"]
                self.engine.delete_profile(ssid)
                nets[self.selected_index]["is_saved"] = False

