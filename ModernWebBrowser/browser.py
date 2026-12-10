#!/usr/bin/env python3
"""
Modern WebKit HTML5 Browser for Anbernic RG35XX H (muOS).
Modular SOLID orchestrator delegating to browser_core/:
  - browser_core/styles.py    : Constants, OSK layouts, GTK3 CSS & WebKit JS focus bridge
  - browser_core/x11_input.py : Native X11/XTest pointer injection & evdev gamepad controller
  - browser_core/osk.py       : On-Screen Virtual Keyboard & WebKit text injection
"""

import os
import re
import sys

# WebKit & Mesa Rendering Environment (Software Compositing & WebGL SHM)
os.environ["WEBKIT_DISABLE_DMABUF_RENDERER"] = "1"
os.environ["WEBKIT_DMABUF_RENDERER_FORCE_SHM"] = "1"

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.0")
from gi.repository import Gtk, WebKit2, Gdk, GLib

from browser_core.osk import OskControllerMixin
from browser_core.styles import DEFAULT_UA, HOME_URL, JS_FOCUS_INJECT, OSK_CSS
from browser_core.x11_input import GamepadControllerMixin, x11_get_mouse, x11_warp_mouse


class HandheldBrowser(Gtk.Window, OskControllerMixin, GamepadControllerMixin):
    def __init__(self, start_url=None):
        super().__init__(title="Anbernic Browser")
        self.set_default_size(640, 480)
        self.connect("destroy", Gtk.main_quit)
        self.connect("key-press-event", self.on_key_press)
        self.connect("realize", self.on_realize)

        # Apply CSS
        css_prov = Gtk.CssProvider()
        css_prov.load_from_data(OSK_CSS.encode("utf-8"))
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(),
            css_prov,
            Gtk.STYLE_PROVIDER_PRIORITY_USER
        )

        # Web Settings
        self.settings = WebKit2.Settings()
        self.settings.set_user_agent(DEFAULT_UA)
        self.settings.set_enable_javascript(True)
        self.settings.set_enable_webgl(True)
        self.settings.set_enable_developer_extras(False)
        self.settings.set_enable_smooth_scrolling(True)
        self.settings.set_hardware_acceleration_policy(WebKit2.HardwareAccelerationPolicy.ON_DEMAND)
        self.settings.set_allow_file_access_from_file_urls(True)
        self.settings.set_allow_universal_access_from_file_urls(True)

        # Main Layout Box
        self.vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.add(self.vbox)

        # Top Navigation Toolbar
        self.toolbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self.toolbar.set_margin_start(4)
        self.toolbar.set_margin_end(4)
        self.toolbar.set_margin_top(3)
        self.toolbar.set_margin_bottom(3)
        self.vbox.pack_start(self.toolbar, False, False, 0)

        # Toolbar Buttons
        self.btn_back = Gtk.Button(label="<")
        self.btn_back.connect("clicked", lambda b: self.webview.go_back())
        self.toolbar.pack_start(self.btn_back, False, False, 0)

        self.btn_fwd = Gtk.Button(label=">")
        self.btn_fwd.connect("clicked", lambda b: self.webview.go_forward())
        self.toolbar.pack_start(self.btn_fwd, False, False, 0)

        self.btn_reload = Gtk.Button(label="⟳")
        self.btn_reload.connect("clicked", self.on_reload_clicked)
        self.toolbar.pack_start(self.btn_reload, False, False, 0)

        self.btn_home = Gtk.Button(label="⌂")
        self.btn_home.connect("clicked", lambda b: self.navigate_to(HOME_URL))
        self.toolbar.pack_start(self.btn_home, False, False, 0)

        self.url_entry = Gtk.Entry()
        self.url_entry.set_placeholder_text("Search or enter URL (Press Y / F6)")
        self.url_entry.connect("activate", self.on_url_activate)
        self.url_entry.connect("focus-in-event", self.on_url_focus_in)
        self.url_entry.connect("focus-out-event", self.on_url_focus_out)
        self.toolbar.pack_start(self.url_entry, True, True, 0)

        self.btn_zoom_out = Gtk.Button(label="-")
        self.btn_zoom_out.connect("clicked", lambda b: self.adjust_zoom(-0.1))
        self.toolbar.pack_start(self.btn_zoom_out, False, False, 0)

        self.btn_zoom_in = Gtk.Button(label="+")
        self.btn_zoom_in.connect("clicked", lambda b: self.adjust_zoom(0.1))
        self.toolbar.pack_start(self.btn_zoom_in, False, False, 0)

        self.btn_fs = Gtk.Button(label="⛶")
        self.btn_fs.connect("clicked", lambda b: self.toggle_fullscreen())
        self.toolbar.pack_start(self.btn_fs, False, False, 0)

        self.btn_quit = Gtk.Button(label="✕")
        self.btn_quit.connect("clicked", lambda b: Gtk.main_quit())
        self.toolbar.pack_start(self.btn_quit, False, False, 0)

        # Progress Bar
        self.progress_bar = Gtk.ProgressBar()
        self.vbox.pack_start(self.progress_bar, False, False, 0)

        # Setup UserContentManager & Injected Script
        self.ucm = WebKit2.UserContentManager()
        try:
            self.ucm.register_script_message_handler("osk")
            self.ucm.connect("script-message-received::osk", self.on_osk_script_message)

            user_script = WebKit2.UserScript(
                JS_FOCUS_INJECT,
                WebKit2.UserContentInjectedFrames.ALL_FRAMES,
                WebKit2.UserScriptInjectionTime.END,
                None, None
            )
            self.ucm.add_script(user_script)

            # Force cursor visibility
            css_style = (
                "* { cursor: default !important; } "
                "a, button, input[type='submit'], [role='button'] { cursor: pointer !important; } "
                "input[type='text'], input[type='search'], input[type='password'], textarea { cursor: text !important; }"
            )
            sheet = WebKit2.UserStyleSheet(
                css_style,
                WebKit2.UserContentInjectedFrames.ALL_FRAMES,
                WebKit2.UserStyleLevel.USER,
                None, None
            )
            self.ucm.add_style_sheet(sheet)
        except Exception as e:
            print("[UCM INIT ERROR]", e, flush=True)

        # Setup Persistent WebContext & Cookie Storage
        self.web_context = WebKit2.WebContext.get_default()
        try:
            cookie_mgr = self.web_context.get_cookie_manager()
            cookie_file = "/root/.cache/browser/cookies.txt"
            os.makedirs(os.path.dirname(cookie_file), exist_ok=True)
            cookie_mgr.set_persistent_storage(cookie_file, WebKit2.CookiePersistentStorage.TEXT)
            cookie_mgr.set_accept_policy(WebKit2.CookieAcceptPolicy.ALWAYS)
        except Exception as e:
            print("[COOKIE INIT ERROR]", e, flush=True)

        # Web View created with custom UserContentManager and persistent WebContext
        self.webview = WebKit2.WebView(web_context=self.web_context, user_content_manager=self.ucm)
        self.webview.set_settings(self.settings)
        self.vbox.pack_start(self.webview, True, True, 0)

        self.webview.connect("load-changed", self.on_load_changed)
        self.webview.connect("notify::estimated-load-progress", self.on_progress)
        self.webview.connect("notify::uri", self.on_uri_changed)

        # On-Screen Virtual Keyboard State
        self.osk_visible = False
        self.osk_shift = False
        self.osk_syms = False
        self.osk_row = 1
        self.osk_col = 0
        self.osk_buttons = []
        self.active_target = "web"
        self.osk_dpad_active = False

        # Build On-Screen Keyboard Container (Docked at Bottom)
        self.create_osk()
        self.vbox.pack_end(self.osk_frame, False, False, 0)

        self.is_fullscreen = False
        self.toolbar_visible = True

        # Mouse tracking
        self.mouse_x = 320.0
        self.mouse_y = 240.0
        self.stick_lx = 0
        self.stick_ly = 0
        self.stick_ry = 0
        self.precision_mode = False
        self.scroll_counter = 0

        # Open Gamepad device node
        self.ev_fd = None
        for dev_path in ["/dev/input/event1", "/dev/input/event2"]:
            try:
                self.ev_fd = os.open(dev_path, os.O_RDONLY | os.O_NONBLOCK)
                print(f"[GAMEPAD] Opened {dev_path} -> fd={self.ev_fd}", flush=True)
                break
            except Exception as e:
                print(f"[GAMEPAD] Failed to open {dev_path}: {e}", flush=True)

        if self.ev_fd is None:
            print("[GAMEPAD] ERROR: Could not open any gamepad device!", flush=True)

        # 60 FPS Gamepad Polling Loop
        GLib.timeout_add(16, self.poll_gamepad)

        target = start_url or HOME_URL
        self.navigate_to(target)

    def on_realize(self, widget):
        window = widget.get_window()
        if window:
            display = window.get_display()
            cursor = Gdk.Cursor.new_from_name(display, "default")
            if not cursor:
                cursor = Gdk.Cursor.new_for_display(display, Gdk.CursorType.LEFT_PTR)
            window.set_cursor(cursor)


    def toggle_address_bar(self):
        if self.url_entry.is_focus() or (self.active_target == "url" and self.osk_visible):
            self.active_target = "web"
            self.webview.grab_focus()
            self.hide_osk()
        else:
            self.active_target = "url"
            self.toolbar.show()
            self.toolbar_visible = True
            self.url_entry.grab_focus()
            self.url_entry.select_region(0, -1)
            self.show_osk()

    def navigate_to(self, text):
        text = text.strip()
        if not text:
            return
        if text.startswith("file://") or text.startswith("http://") or text.startswith("https://"):
            url = text
        elif re.match(r"^[a-zA-Z0-9-]+(\.[a-zA-Z0-9-]+)+", text):
            url = "https://" + text
        else:
            url = "https://duckduckgo.com/?q=" + GLib.uri_escape_string(text, None, True)
        self.webview.load_uri(url)

    def on_url_activate(self, entry):
        self.navigate_to(entry.get_text())
        self.webview.grab_focus()
        self.hide_osk()

    def on_reload_clicked(self, btn):
        if self.webview.is_loading():
            self.webview.stop_loading()
        else:
            self.webview.reload()

    def adjust_zoom(self, delta):
        cur = self.webview.get_zoom_level()
        new_val = max(0.5, min(2.5, cur + delta))
        self.webview.set_zoom_level(new_val)

    def toggle_fullscreen(self):
        if self.is_fullscreen:
            self.unfullscreen()
            self.toolbar.show()
            self.toolbar_visible = True
            self.is_fullscreen = False
        else:
            self.fullscreen()
            self.toolbar.hide()
            self.toolbar_visible = False
            self.is_fullscreen = True

    def on_progress(self, webview, param):
        prog = webview.get_estimated_load_progress()
        self.progress_bar.set_fraction(prog)
        if prog >= 1.0:
            self.progress_bar.hide()
        else:
            self.progress_bar.show()

    def on_load_changed(self, webview, event):
        if event == WebKit2.LoadEvent.FINISHED:
            self.progress_bar.hide()
            self.btn_reload.set_label("⟳")
            self.webview.run_javascript(JS_FOCUS_INJECT, None, None, None)
        elif event == WebKit2.LoadEvent.STARTED:
            self.btn_reload.set_label("■")

    def on_uri_changed(self, webview, param):
        uri = webview.get_uri()
        if uri:
            if uri.startswith("file://") and "home.html" in uri:
                self.url_entry.set_text("")
                if self.is_fullscreen:
                    self.toggle_fullscreen()
            elif uri.startswith("file://") and "pipes.html" in uri:
                self.url_entry.set_text("3D Pipes (Fullscreen)")
                if not self.is_fullscreen:
                    self.toggle_fullscreen()
            elif uri.startswith("file://") and "weather.html" in uri:
                self.url_entry.set_text("Weather Forecast")
            else:
                self.url_entry.set_text(uri)

    def on_key_press(self, widget, event):
        keyval = event.keyval
        if keyval in (Gdk.KEY_F6, Gdk.KEY_F10):
            self.toggle_address_bar()
            return True
        elif keyval == Gdk.KEY_F11:
            self.toggle_fullscreen()
            return True
        elif keyval == Gdk.KEY_Escape:
            if self.osk_visible:
                self.hide_osk()
            else:
                self.webview.grab_focus()
            return True
        return False

def main():
    url = sys.argv[1] if len(sys.argv) > 1 else None
    app = HandheldBrowser(url)
    app.show_all()
    app.progress_bar.hide()
    app.osk_frame.hide()
    x11_warp_mouse(320, 240)
    Gtk.main()

if __name__ == "__main__":
    main()
