#!/usr/bin/env python3
"""Modern Web Browser Constants, Virtual Keyboard Layouts, GTK CSS & WebKit Focus Bridge."""

HOME_URL = "file:///usr/local/share/browser/home.html"
DEFAULT_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/126.0.0.0 Safari/537.36"
)


# ============================================================================
# Virtual Keyboard Layouts (Matching Native WiFi Manager)
# ============================================================================
OSK_ROWS_LOWER = [
    ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "DEL"],
    ["q", "w", "e", "r", "t", "y", "u", "i", "o", "p", "-"],
    ["a", "s", "d", "f", "g", "h", "j", "k", "l", "_", "@"],
    ["SHIFT", "z", "x", "c", "v", "b", "n", "m", ".", "!#"],
    ["SPACE", "CLEAR", ".com", "/", "HIDE", "ENTER"]
]

OSK_ROWS_UPPER = [
    ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "DEL"],
    ["Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P", "-"],
    ["A", "S", "D", "F", "G", "H", "J", "K", "L", "_", "@"],
    ["shift", "Z", "X", "C", "V", "B", "N", "M", ".", "!#"],
    ["SPACE", "CLEAR", ".com", "/", "HIDE", "ENTER"]
]

OSK_ROWS_SYMS = [
    ["!", "@", "#", "$", "%", "^", "&", "*", "(", ")", "DEL"],
    ["~", "`", "+", "=", "{", "}", "[", "]", "|", "\\", "/"],
    [":", ";", "\"", "'", "<", ">", "?", ",", ".", "_", "-"],
    ["ABC", "=", "*", "/", "+", "#", "&", "$", "%", "ABC"],
    ["SPACE", "CLEAR", ".com", "/", "HIDE", "ENTER"]
]

OSK_CSS = """
window {
    background-color: #0b0e17;
}
.osk-frame {
    background-color: #141826;
    border-top: 2px solid #00e5ff;
    padding: 3px 6px 5px 6px;
}
.osk-box {
    background-color: #141826;
}
.osk-title {
    color: #00e5ff;
    font-weight: bold;
    font-size: 11px;
    font-family: sans-serif;
}
.osk-hint {
    color: #94a3b8;
    font-size: 10px;
    font-family: sans-serif;
}
button.osk-btn {
    background-color: #1e2538;
    background-image: none;
    border: 1px solid #334155;
    border-radius: 4px;
    box-shadow: none;
    text-shadow: none;
    min-height: 28px;
    min-width: 26px;
    padding: 1px 2px;
    margin: 1px;
}
button.osk-btn label {
    color: #f1f5f9;
    font-family: DejaVu Sans Mono, monospace, sans-serif;
    font-size: 13px;
    font-weight: bold;
}
button.osk-btn:hover {
    background-color: #00b4d8;
    background-image: none;
    border-color: #ffffff;
}
button.osk-btn:hover label {
    color: #0f172a;
}
button.osk-btn-active {
    background-color: #00e5ff;
    background-image: none;
    border: 2px solid #ffffff;
}
button.osk-btn-active label {
    color: #0a0e1a;
    font-weight: bold;
}
button.osk-btn-action {
    background-color: #27334d;
    background-image: none;
}
button.osk-btn-action label {
    color: #38bdf8;
    font-size: 11px;
}
button.osk-btn-del {
    background-color: #4c1d24;
    background-image: none;
}
button.osk-btn-del label {
    color: #f87171;
    font-size: 11px;
}
button.osk-btn-enter {
    background-color: #134e4a;
    background-image: none;
}
button.osk-btn-enter label {
    color: #34d399;
    font-size: 11px;
}
"""

JS_FOCUS_INJECT = """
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

    document.addEventListener('focusin', function(e) {
        if (isTextInput(e.target)) {
            window.__lastFocusedInput = e.target;
            try {
                window.webkit.messageHandlers.osk.postMessage(JSON.stringify({
                    action: 'show',
                    val: e.target.value || ''
                }));
            } catch(err) {}
        }
    }, true);

    document.addEventListener('click', function(e) {
        if (isTextInput(e.target)) {
            window.__lastFocusedInput = e.target;
            try {
                window.webkit.messageHandlers.osk.postMessage(JSON.stringify({
                    action: 'show',
                    val: e.target.value || ''
                }));
            } catch(err) {}
        }
    }, true);

    document.addEventListener('focusout', function(e) {
        setTimeout(function() {
            if (!isTextInput(document.activeElement)) {
                try {
                    window.webkit.messageHandlers.osk.postMessage(JSON.stringify({action: 'hide'}));
                } catch(err) {}
            }
        }, 200);
    }, true);
})();
"""

