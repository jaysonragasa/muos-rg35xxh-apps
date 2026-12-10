#!/usr/bin/env python3
"""Modern Web Browser On-Screen Virtual Keyboard & WebKit JS Input Injection."""

import json

from gi.repository import Gtk, GLib

from browser_core.styles import OSK_ROWS_LOWER, OSK_ROWS_UPPER, OSK_ROWS_SYMS


class OskControllerMixin:
    """Single-responsibility virtual keyboard widget & WebKit form input bridge."""

    # ------------------------------------------------------------------------
    # On-Screen Virtual Keyboard UI & Mechanics
    # ------------------------------------------------------------------------
    def create_osk(self):
        self.osk_frame = Gtk.EventBox()
        self.osk_frame.get_style_context().add_class("osk-frame")

        self.osk_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.osk_box.get_style_context().add_class("osk-box")
        self.osk_frame.add(self.osk_box)

        # Header Bar
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        header.set_margin_bottom(2)
        
        lbl_title = Gtk.Label(label="⌨ VIRTUAL KEYBOARD")
        lbl_title.get_style_context().add_class("osk-title")
        header.pack_start(lbl_title, False, False, 2)

        lbl_hint = Gtk.Label(label="(D-Pad) Move  |  (A) Type  |  (B) Backspace  |  (Y) Shift")
        lbl_hint.get_style_context().add_class("osk-hint")
        header.pack_start(lbl_hint, True, True, 0)

        btn_close = Gtk.Button(label="✕ Close")
        btn_close.set_can_focus(False)
        btn_close.set_focus_on_click(False)
        btn_close.get_style_context().add_class("osk-btn")
        btn_close.get_style_context().add_class("osk-btn-del")
        btn_close.connect("clicked", lambda b: self.hide_osk())
        header.pack_end(btn_close, False, False, 2)

        self.osk_box.pack_start(header, False, False, 0)

        # Key Rows Container
        self.osk_grid_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.osk_box.pack_start(self.osk_grid_box, True, True, 0)

        self.rebuild_osk_keys()
        self.osk_box.hide()

    def get_current_osk_layout(self):
        if self.osk_syms:
            return OSK_ROWS_SYMS
        return OSK_ROWS_UPPER if self.osk_shift else OSK_ROWS_LOWER

    def rebuild_osk_keys(self):
        # Clear previous rows
        for child in self.osk_grid_box.get_children():
            self.osk_grid_box.remove(child)

        self.osk_buttons = []
        layout = self.get_current_osk_layout()

        for r_idx, row in enumerate(layout):
            row_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
            row_btns = []

            for c_idx, key in enumerate(row):
                btn = Gtk.Button(label=key)
                btn.set_can_focus(False)
                btn.set_focus_on_click(False)
                btn.get_style_context().add_class("osk-btn")

                # Action specific classes
                if key in ("SHIFT", "shift", "!#", "ABC", "CLEAR"):
                    btn.get_style_context().add_class("osk-btn-action")
                elif key in ("DEL", "HIDE"):
                    btn.get_style_context().add_class("osk-btn-del")
                elif key == "ENTER":
                    btn.get_style_context().add_class("osk-btn-enter")

                # Key sizing
                if key == "SPACE":
                    btn.set_hexpand(True)
                elif key in ("SHIFT", "shift", "ENTER", "CLEAR", "HIDE"):
                    btn.set_hexpand(False)
                    btn.set_size_request(52, 28)
                else:
                    btn.set_hexpand(True)

                btn.connect("clicked", self.on_osk_btn_clicked, key)
                row_box.pack_start(btn, True, True, 0)
                row_btns.append(btn)

            self.osk_buttons.append(row_btns)
            self.osk_grid_box.pack_start(row_box, False, False, 0)

        self.update_osk_highlight()
        self.osk_grid_box.show_all()

    def update_osk_highlight(self):
        if not self.osk_buttons:
            return
        layout = self.get_current_osk_layout()
        self.osk_row = max(0, min(len(layout) - 1, self.osk_row))
        self.osk_col = max(0, min(len(layout[self.osk_row]) - 1, self.osk_col))

        for r_idx, row in enumerate(self.osk_buttons):
            for c_idx, btn in enumerate(row):
                sc = btn.get_style_context()
                if r_idx == self.osk_row and c_idx == self.osk_col:
                    sc.add_class("osk-btn-active")
                else:
                    sc.remove_class("osk-btn-active")

    def show_osk(self):
        if not self.osk_visible:
            self.osk_visible = True
            self.osk_dpad_active = False
            self.osk_row = 1
            self.osk_col = 0
            self.update_osk_highlight()
            self.osk_frame.show_all()

    def hide_osk(self):
        if self.osk_visible:
            self.osk_visible = False
            self.osk_dpad_active = False
            self.osk_frame.hide()
            # Blur active web element
            js_blur = "if (document.activeElement) document.activeElement.blur();"
            self.webview.run_javascript(js_blur, None, None, None)
            if self.url_entry.is_focus() or self.url_entry.has_focus():
                self.webview.grab_focus()
            self.active_target = "web"

    def on_url_focus_in(self, widget, event):
        self.active_target = "url"
        self.show_osk()
        return False

    def on_url_focus_out(self, widget, event):
        GLib.timeout_add(150, self._check_url_focus_out)
        return False

    def _check_url_focus_out(self):
        if not (self.url_entry.has_focus() or self.url_entry.is_focus()):
            if self.active_target == "url":
                self.hide_osk()
        return False

    def on_osk_script_message(self, ucm, js_result):
        try:
            val_str = js_result.get_js_value().to_string()
            print(f"[OSK] Message received: {val_str}", flush=True)
            if "show" in val_str:
                self.active_target = "web"
                self.show_osk()
            elif "hide" in val_str:
                if self.active_target == "web":
                    self.hide_osk()
        except Exception as e:
            print(f"[OSK] Message error: {e}", flush=True)
            pass

    def on_osk_btn_clicked(self, widget, key):
        self.handle_osk_key(key)

    def trigger_current_osk_key(self):
        layout = self.get_current_osk_layout()
        if 0 <= self.osk_row < len(layout):
            row = layout[self.osk_row]
            if 0 <= self.osk_col < len(row):
                key = row[self.osk_col]
                self.handle_osk_key(key)

    def handle_osk_key(self, key):
        if key in ("SHIFT", "shift"):
            self.osk_shift = not self.osk_shift
            self.rebuild_osk_keys()
            return

        if key in ("!#", "ABC"):
            self.osk_syms = not self.osk_syms
            self.rebuild_osk_keys()
            return

        if key == "HIDE":
            self.hide_osk()
            return

        # Target 1: URL Entry has focus
        is_url_target = (self.active_target == "url")

        if is_url_target:
            if key == "ENTER":
                self.on_url_activate(self.url_entry)
            elif key == "DEL":
                text = self.url_entry.get_text()
                pos = self.url_entry.get_position()
                bounds = self.url_entry.get_selection_bounds()
                if bounds:
                    start, end = bounds
                    text = text[:start] + text[end:]
                    pos = start
                elif pos > 0:
                    text = text[:pos - 1] + text[pos:]
                    pos = pos - 1
                self.url_entry.set_text(text)
                self.url_entry.set_position(pos)
            elif key == "CLEAR":
                self.url_entry.set_text("")
                self.url_entry.set_position(0)
            else:
                char = " " if key == "SPACE" else key
                text = self.url_entry.get_text()
                pos = self.url_entry.get_position()
                bounds = self.url_entry.get_selection_bounds()
                if bounds:
                    start, end = bounds
                    text = text[:start] + char + text[end:]
                    pos = start + len(char)
                else:
                    text = text[:pos] + char + text[pos:]
                    pos = pos + len(char)
                self.url_entry.set_text(text)
                self.url_entry.set_position(pos)
                if self.osk_shift:
                    self.osk_shift = False
                    self.rebuild_osk_keys()
            return

        # Target 2: Web View active element
        if key == "ENTER":
            js_enter = """
            (function() {
                function isTextInput(el) {
                    if (!el) return false;
                    var tag = (el.tagName || '').toUpperCase();
                    if (tag === 'TEXTAREA' || el.isContentEditable) return true;
                    if (tag === 'INPUT') {
                        var type = (el.type || 'text').toLowerCase();
                        var nonText = ['button', 'submit', 'checkbox', 'radio', 'file', 'image', 'reset', 'range', 'color', 'hidden'];
                        return nonText.indexOf(type) === -1;
                    }
                    return false;
                }

                var el = (window.__lastFocusedInput && isTextInput(window.__lastFocusedInput))
                    ? window.__lastFocusedInput
                    : (isTextInput(document.activeElement) ? document.activeElement : null);

                var host = (window.location.hostname || '').toLowerCase();

                // If on DuckDuckGo search page:
                if (host.includes('duckduckgo.com')) {
                    var input = el || document.querySelector('input[name="q"], input[type="text"], input[type="search"]');
                    var val = input ? (input.value || '').trim() : '';
                    if (val) {
                        window.location.href = 'https://duckduckgo.com/?q=' + encodeURIComponent(val);
                        return;
                    }
                }

                // If on Google search page:
                if (host.includes('google.com')) {
                    var input = el || document.querySelector('textarea[name="q"], input[name="q"]');
                    var val = input ? (input.value || '').trim() : '';
                    if (val) {
                        window.location.href = 'https://www.google.com/search?q=' + encodeURIComponent(val);
                        return;
                    }
                }

                if (!el) return;

                // Generic form submission:
                var form = el.form || el.closest('form');
                if (form) {
                    var btn = form.querySelector('button[type="submit"], input[type="submit"], button:not([type="button"])');
                    if (btn) {
                        btn.click();
                        return;
                    }
                    try {
                        if (typeof form.requestSubmit === 'function') {
                            form.requestSubmit();
                            return;
                        }
                    } catch(e) {}
                    form.submit();
                    return;
                }

                try {
                    var ev = new KeyboardEvent('keydown', {key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true});
                    el.dispatchEvent(ev);
                } catch(e) {}
            })();
            """
            self.webview.run_javascript(js_enter, None, None, None)
            self.hide_osk()
            return

        if key == "DEL":
            js_del = """
            (function() {
                function isTextInput(el) {
                    if (!el) return false;
                    var tag = (el.tagName || '').toUpperCase();
                    if (tag === 'TEXTAREA' || el.isContentEditable) return true;
                    if (tag === 'INPUT') {
                        var type = (el.type || 'text').toLowerCase();
                        var nonText = ['button', 'submit', 'checkbox', 'radio', 'file', 'image', 'reset', 'range', 'color', 'hidden'];
                        return nonText.indexOf(type) === -1;
                    }
                    return false;
                }

                var el = (window.__lastFocusedInput && isTextInput(window.__lastFocusedInput))
                    ? window.__lastFocusedInput
                    : (isTextInput(document.activeElement) ? document.activeElement : null);
                if (!el) return;
                try { el.focus(); } catch(e) {}

                var ok = false;
                try { ok = document.execCommand('delete', false, null); } catch(e) {}
                if (!ok && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA')) {
                    var start = el.selectionStart || 0;
                    var end = el.selectionEnd || 0;
                    var val = el.value || '';
                    if (start === end && start > 0) {
                        var newVal = val.slice(0, start - 1) + val.slice(end);
                        var proto = (el.tagName === 'TEXTAREA') ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
                        var desc = Object.getOwnPropertyDescriptor(proto, 'value');
                        if (desc && desc.set) desc.set.call(el, newVal);
                        else el.value = newVal;
                        try { el.selectionStart = el.selectionEnd = start - 1; } catch(e) {}
                        el.dispatchEvent(new Event('input', {bubbles: true, cancelable: true}));
                        el.dispatchEvent(new Event('change', {bubbles: true, cancelable: true}));
                    } else if (start !== end) {
                        var newVal = val.slice(0, start) + val.slice(end);
                        var proto = (el.tagName === 'TEXTAREA') ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
                        var desc = Object.getOwnPropertyDescriptor(proto, 'value');
                        if (desc && desc.set) desc.set.call(el, newVal);
                        else el.value = newVal;
                        try { el.selectionStart = el.selectionEnd = start; } catch(e) {}
                        el.dispatchEvent(new Event('input', {bubbles: true, cancelable: true}));
                        el.dispatchEvent(new Event('change', {bubbles: true, cancelable: true}));
                    }
                }
            })();
            """
            self.webview.run_javascript(js_del, None, None, None)
            return

        if key == "CLEAR":
            js_clear = """
            (function() {
                function isTextInput(el) {
                    if (!el) return false;
                    var tag = (el.tagName || '').toUpperCase();
                    if (tag === 'TEXTAREA' || el.isContentEditable) return true;
                    if (tag === 'INPUT') {
                        var type = (el.type || 'text').toLowerCase();
                        var nonText = ['button', 'submit', 'checkbox', 'radio', 'file', 'image', 'reset', 'range', 'color', 'hidden'];
                        return nonText.indexOf(type) === -1;
                    }
                    return false;
                }

                var el = (window.__lastFocusedInput && isTextInput(window.__lastFocusedInput))
                    ? window.__lastFocusedInput
                    : (isTextInput(document.activeElement) ? document.activeElement : null);
                if (el) {
                    var proto = (el.tagName === 'TEXTAREA') ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
                    var desc = Object.getOwnPropertyDescriptor(proto, 'value');
                    if (desc && desc.set) desc.set.call(el, '');
                    else el.value = '';
                    el.dispatchEvent(new Event('input', {bubbles: true, cancelable: true}));
                    el.dispatchEvent(new Event('change', {bubbles: true, cancelable: true}));
                }
            })();
            """
            self.webview.run_javascript(js_clear, None, None, None)
            return

        # Regular character insertion
        char = " " if key == "SPACE" else key
        js_ins = f"""
        (function() {{
            function isTextInput(el) {{
                if (!el) return false;
                var tag = (el.tagName || '').toUpperCase();
                if (tag === 'TEXTAREA' || el.isContentEditable) return true;
                if (tag === 'INPUT') {{
                    var type = (el.type || 'text').toLowerCase();
                    var nonText = ['button', 'submit', 'checkbox', 'radio', 'file', 'image', 'reset', 'range', 'color', 'hidden'];
                    return nonText.indexOf(type) === -1;
                }}
                return false;
            }}

            var el = (window.__lastFocusedInput && isTextInput(window.__lastFocusedInput))
                ? window.__lastFocusedInput
                : (isTextInput(document.activeElement) ? document.activeElement : null);
            if (!el) return;
            try {{ el.focus(); }} catch(e) {{}}

            var text = {json.dumps(char)};
            var ok = false;
            try {{ ok = document.execCommand('insertText', false, text); }} catch(e) {{}}
            if (!ok && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA')) {{
                var start = (typeof el.selectionStart === 'number') ? el.selectionStart : el.value.length;
                var end = (typeof el.selectionEnd === 'number') ? el.selectionEnd : el.value.length;
                var val = el.value || '';
                var newVal = val.slice(0, start) + text + val.slice(end);
                
                var proto = (el.tagName === 'TEXTAREA') ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
                var desc = Object.getOwnPropertyDescriptor(proto, 'value');
                if (desc && desc.set) desc.set.call(el, newVal);
                else el.value = newVal;
                
                try {{ el.selectionStart = el.selectionEnd = start + text.length; }} catch(e) {{}}
                el.dispatchEvent(new Event('input', {{bubbles: true, cancelable: true}}));
                el.dispatchEvent(new Event('change', {{bubbles: true, cancelable: true}}));
            }}
        }})();
        """
        self.webview.run_javascript(js_ins, None, None, None)

        if self.osk_shift:
            self.osk_shift = False
            self.rebuild_osk_keys()

