#!/usr/bin/env python3
"""Native X11/XTest Pointer & Key Injection + Linux evdev Gamepad Controller."""

import ctypes
import os
import struct

from gi.repository import Gtk

# ============================================================================
# Native X11 & XTest Pointer / Key Injection via ctypes
# ============================================================================
x11 = ctypes.CDLL("libX11.so.6")
xtest = ctypes.CDLL("libXtst.so.6")

x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
x11.XOpenDisplay.restype = ctypes.c_void_p

x11.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
x11.XDefaultRootWindow.restype = ctypes.c_ulong

x11.XWarpPointer.argtypes = [
    ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong,
    ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_uint,
    ctypes.c_int, ctypes.c_int
]
x11.XWarpPointer.restype = ctypes.c_int

x11.XFlush.argtypes = [ctypes.c_void_p]
x11.XFlush.restype = ctypes.c_int

x11.XQueryPointer.argtypes = [
    ctypes.c_void_p, ctypes.c_ulong,
    ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong),
    ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
    ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
    ctypes.POINTER(ctypes.c_uint)
]
x11.XQueryPointer.restype = ctypes.c_int

xtest.XTestFakeButtonEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
xtest.XTestFakeButtonEvent.restype = ctypes.c_int

xtest.XTestFakeKeyEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
xtest.XTestFakeKeyEvent.restype = ctypes.c_int

x11_disp = x11.XOpenDisplay(None)
x11_root = x11.XDefaultRootWindow(x11_disp) if x11_disp else 0

_xr_root = ctypes.c_ulong()
_xr_child = ctypes.c_ulong()
_xr_rx = ctypes.c_int()
_xr_ry = ctypes.c_int()
_xr_wx = ctypes.c_int()
_xr_wy = ctypes.c_int()
_xr_mask = ctypes.c_uint()


def x11_get_mouse():
    if not (x11_disp and x11_root):
        return 320, 240
    ret = x11.XQueryPointer(
        x11_disp, x11_root,
        ctypes.byref(_xr_root), ctypes.byref(_xr_child),
        ctypes.byref(_xr_rx), ctypes.byref(_xr_ry),
        ctypes.byref(_xr_wx), ctypes.byref(_xr_wy),
        ctypes.byref(_xr_mask),
    )
    return (_xr_rx.value, _xr_ry.value) if ret else (320, 240)

def x11_warp_mouse(x, y):
    if x11_disp and x11_root:
        x11.XWarpPointer(x11_disp, 0, x11_root, 0, 0, 0, 0, int(x), int(y))
        x11.XFlush(x11_disp)

def x11_button_event(btn, is_press):
    if x11_disp:
        xtest.XTestFakeButtonEvent(x11_disp, int(btn), 1 if is_press else 0, 0)
        x11.XFlush(x11_disp)

def x11_click(btn):
    x11_button_event(btn, True)
    x11_button_event(btn, False)




class GamepadControllerMixin:
    """Polls Anbernic RG35XX H evdev gamepad for cursor warp, clicks, scroll & OSK nav."""

    # ------------------------------------------------------------------------
    # Gamepad Polling & Navigation
    # ------------------------------------------------------------------------
    def poll_gamepad(self):
        if self.ev_fd is None:
            return True

        # Read available input events
        try:
            while True:
                buf = os.read(self.ev_fd, 1024)
                if not buf:
                    break
                for idx in range(0, len(buf) - 23, 24):
                    sec, usec, etype, code, val = struct.unpack("<qqHHi", buf[idx:idx+24])

                    # Analog sticks & D-Pad (EV_ABS)
                    if etype == 3:
                        if code == 1:   # ABS_Y -> Left Stick X
                            self.stick_lx = val
                            if abs(val) > 400:
                                self.osk_dpad_active = False
                        elif code == 2: # ABS_Z -> Left Stick Y
                            self.stick_ly = val
                            if abs(val) > 400:
                                self.osk_dpad_active = False
                        elif code == 5: # ABS_RZ -> Right Stick Y (Scroll)
                            self.stick_ry = val
                        elif code == 16: # D-Pad X
                            if self.osk_visible:
                                self.osk_dpad_active = True
                                if val < 0: self.osk_col -= 1
                                elif val > 0: self.osk_col += 1
                                self.update_osk_highlight()
                            else:
                                if val < 0: self.webview.go_back()
                                elif val > 0: self.webview.go_forward()
                        elif code == 17: # D-Pad Y
                            if self.osk_visible:
                                self.osk_dpad_active = True
                                if val < 0: self.osk_row -= 1
                                elif val > 0: self.osk_row += 1
                                self.update_osk_highlight()
                            else:
                                if val < 0: x11_click(4) # Scroll up
                                elif val > 0: x11_click(5) # Scroll down

                    # Gamepad Buttons (EV_KEY)
                    elif etype == 1:
                        is_down = (val == 1)

                        # D-Pad typing mode: active only when D-Pad was used AND pointer is in OSK area
                        # If mouse pointer is in top/content area (< 300), Button A MUST be mouse left click!
                        in_keyboard_area = (self.mouse_y >= 300)
                        use_osk_dpad = self.osk_visible and self.osk_dpad_active and in_keyboard_area

                        if use_osk_dpad:
                            # OSK active button mappings (D-Pad navigation)
                            if code == 304 and is_down: # A Button -> Type selected key
                                self.trigger_current_osk_key()
                            elif code == 305 and is_down: # B Button -> Backspace
                                self.handle_osk_key("DEL")
                            elif code == 307 and is_down: # X Button -> Space
                                self.handle_osk_key("SPACE")
                            elif code == 306 and is_down: # Y Button -> Shift toggle
                                self.handle_osk_key("SHIFT")
                            elif (code == 310 or code == 312) and is_down: # SELECT / MENU -> Close OSK
                                self.hide_osk()
                        else:
                            # Normal pointer mouse mode: Button A ALWAYS clicks at mouse pointer!
                            if code == 304: # A Button -> Mouse Left Click
                                x11_button_event(1, is_down)
                            elif code == 305: # B Button -> Precision Mouse Mode (slow)
                                self.precision_mode = is_down
                            elif code == 307: # X Button -> Mouse Right Click
                                x11_button_event(3, is_down)
                            elif code == 306 and is_down: # Y Button -> Focus Address Bar
                                self.toggle_address_bar()
                            elif code == 308 and is_down: # L1 -> Back
                                self.webview.go_back()
                            elif code == 309 and is_down: # R1 -> Forward
                                self.webview.go_forward()
                            elif code == 314: # L2 -> Scroll Up
                                if is_down: x11_click(4)
                            elif code == 315: # R2 -> Scroll Down
                                if is_down: x11_click(5)
                            elif code == 310 and is_down: # SELECT -> Fullscreen
                                self.toggle_fullscreen()
                            elif code == 312 and is_down: # MENU -> Quit
                                Gtk.main_quit()
                                return False
        except BlockingIOError:
            pass
        except Exception:
            pass

        # Smooth Mouse Pointer Movement with proper deadzone subtraction
        deadzone = 400
        speed = 3.5 if self.precision_mode else 11.0

        moved = False
        dx = 0.0
        dy = 0.0

        if abs(self.stick_lx) > deadzone:
            val = (self.stick_lx - (deadzone if self.stick_lx > 0 else -deadzone)) / (4096.0 - deadzone)
            dx = val * speed
            moved = True

        if abs(self.stick_ly) > deadzone:
            val = (self.stick_ly - (deadzone if self.stick_ly > 0 else -deadzone)) / (4096.0 - deadzone)
            dy = val * speed
            moved = True

        if moved:
            self.mouse_x = max(0.0, min(639.0, self.mouse_x + dx))
            self.mouse_y = max(0.0, min(479.0, self.mouse_y + dy))
            x11_warp_mouse(self.mouse_x, self.mouse_y)
        else:
            rx, ry = x11_get_mouse()
            self.mouse_x = float(rx)
            self.mouse_y = float(ry)

        # Right Stick Page Scrolling (only when OSK is not active)
        if not self.osk_visible and abs(self.stick_ry) > 1800:
            self.scroll_counter += 1
            if self.scroll_counter >= 5:
                self.scroll_counter = 0
                btn = 5 if self.stick_ry > 0 else 4
                x11_click(btn)
        else:
            self.scroll_counter = 0

        return True

