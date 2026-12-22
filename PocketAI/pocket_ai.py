#!/usr/bin/env python3
"""
Pocket AI — Offline + Online Hybrid LLM Chat Application for Anbernic RG35XX H (muOS).

Switch seamlessly between:
  • 100% Offline local GGUF models via ARM64 llama.cpp (SmolLM2, Gemma 3, Qwen2.5, Qwen3)
  • Online Cloud APIs (Pollinations Free, Google Gemini, Groq, OpenRouter, OpenAI)
  • Home PC LAN servers (Ollama, LM Studio, or any custom OpenAI-compatible server)
"""

import ctypes
import json
import os
import signal
import sys
import time

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from ai_core.constants import (
    BTN_A,
    BTN_B,
    BTN_F,
    BTN_L1,
    BTN_L2,
    BTN_R1,
    BTN_R2,
    BTN_SELECT,
    BTN_START,
    BTN_X,
    BTN_Y,
    CFG_OSK_LOWER,
    CFG_OSK_UPPER,
    HISTORY_PATH,
    OSK_ROWS,
    PERSONAS,
    QUICK_PROMPTS,
    STATE_PATH,
)
from ai_core.llm_engine import PocketLLMEngine
from ai_core.model_manager import ModelManager
from ai_core.online_providers import OnlineProviderManager
from ai_core.renderer import PocketRenderer, SDL_Event, read_hw_telemetry, sdl
from ai_core.views import PocketViews


class PocketAIApp:
    def __init__(self):
        self.running = True
        self.view = "chat"  # chat | compose | models | online_cfg
        self.persona_idx = 0
        self.last_model_id = "smollm2-135m"

        self.messages: list[dict] = []
        self.chat_scroll = 0
        self.chat_max_scroll = 0
        self.auto_scroll = True

        # Compose / OSK state
        self.input_text = ""
        self.osk_in_quick = True
        self.quick_idx = 0
        self.osk_row = 1
        self.osk_col = 0

        # Model manager state (Tab 0 = Offline GGUF, Tab 1 = Online Cloud & LAN)
        self.models = ModelManager()
        self.online = OnlineProviderManager()
        self.models_tab = 0
        self.model_items = self.models.list_models()
        self.online_items = self.online.list_models()
        self.model_sel = 0
        self.online_sel = 0

        # Online Provider Config Modal state
        self.cfg_item: dict | None = None
        self.cfg_field = 0  # 0 = API Key or LAN Base URL, 1 = Model ID
        self.cfg_val0 = ""
        self.cfg_val1 = ""
        self.cfg_shift = False
        self.cfg_osk_row = 1
        self.cfg_osk_col = 0

        self._load_state()

        self.gfx = PocketRenderer()
        self.views = PocketViews()
        self.joy = sdl.SDL_JoystickOpen(0) if sdl.SDL_NumJoysticks() > 0 else None

        self.engine = PocketLLMEngine()
        self.engine.on_reply_done = self._on_reply_done
        self._pending_reply = None

        self.ram_free_mb, self.cpu_temp_c = read_hw_telemetry()
        self.last_hw_poll = time.time()
        self.toast_msg = ""
        self.toast_until = 0.0
        self.exit_confirm_until = 0.0
        self.clear_confirm_until = 0.0
        self.dpad_prev = (0, 0)
        self.dpad_next_rep = 0.0

        self._load_history()
        self._autoload_last_model()

    def _load_state(self):
        try:
            if os.path.isfile(STATE_PATH):
                with open(STATE_PATH, "r", encoding="utf-8") as f:
                    st = json.load(f)
                self.persona_idx = int(st.get("persona_idx", 0)) % len(PERSONAS)
                self.last_model_id = st.get("last_model_id", self.last_model_id)
        except Exception:
            pass

    def _save_state(self):
        try:
            tmp = STATE_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({
                    "persona_idx": self.persona_idx,
                    "last_model_id": self.last_model_id,
                }, f, indent=2)
            os.replace(tmp, STATE_PATH)
        except OSError:
            pass

    def _load_history(self):
        try:
            if os.path.isfile(HISTORY_PATH):
                with open(HISTORY_PATH, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                if isinstance(raw, list):
                    cleaned = []
                    for m in raw[-60:]:
                        if isinstance(m, dict) and m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str):
                            cleaned.append(m)
                    self.messages = cleaned
        except Exception:
            pass

    def _save_history(self):
        try:
            tmp = HISTORY_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.messages[-60:], f, indent=2)
            os.replace(tmp, HISTORY_PATH)
        except OSError:
            pass

    def show_toast(self, msg: str, dur: float = 2.2):
        self.toast_msg = msg
        self.toast_until = time.time() + dur

    def _refresh_lists(self):
        self.model_items = self.models.list_models()
        self.online_items = self.online.list_models()
        if self.model_items:
            self.model_sel = min(self.model_sel, len(self.model_items) - 1)
        if self.online_items:
            self.online_sel = min(self.online_sel, len(self.online_items) - 1)

    def _autoload_last_model(self):
        self._refresh_lists()
        # 1. If last selected model was an online/LAN model and is configured, activate immediately!
        if self.last_model_id.startswith("online::"):
            om = next((m for m in self.online_items if m["id"] == self.last_model_id), None)
            if om and om.get("configured"):
                self.models_tab = 1
                self.engine.load_model(om)
                return

        # 2. Otherwise load last local GGUF model (or first installed GGUF)
        if self.models.has_engine():
            preferred = next((m for m in self.model_items if m["id"] == self.last_model_id and m["installed"]), None)
            if not preferred:
                preferred = next((m for m in self.model_items if m["installed"]), None)
            if preferred:
                self.last_model_id = preferred["id"]
                self.engine.load_model(preferred)
                return

    def _on_reply_done(self, text: str, tps: float, model_label: str, mode: str, is_error: bool = False):
        self._pending_reply = (text, tps, model_label, mode, is_error)

    def _commit_pending_reply(self):
        if self._pending_reply is None:
            return
        txt, tps, m_lbl, m_mode, is_err = self._pending_reply
        self._pending_reply = None
        self.messages.append({
            "role": "assistant",
            "content": txt,
            "tps": tps,
            "model": m_lbl,
            "mode": m_mode,
            "is_error": bool(is_err),
        })
        self.auto_scroll = True
        self._save_history()

    def _build_context_messages(self, mode: str) -> list[dict]:
        """Build a clean, strictly alternating [system, user, assistant, ..., user] prompt window."""
        _, _, sys_prompt = PERSONAS[self.persona_idx]
        max_msgs = 40 if mode == "online" else 12
        max_chars = 24000 if mode == "online" else 2800

        # Filter out error/stopped assistant placeholders and normalize strict alternation
        clean: list[dict] = []
        for m in self.messages:
            role = m.get("role")
            content = (m.get("content") or "").strip()
            if role not in ("user", "assistant") or not content:
                continue
            if role == "assistant":
                if m.get("is_error") or content == "(stopped)" or content.startswith(("[HTTP ", "[Connection Error:")):
                    continue
            if clean and clean[-1]["role"] == role:
                # Merge consecutive same-role entries so strict user/assistant templates never break
                clean[-1]["content"] += "\n" + content
            else:
                clean.append({"role": role, "content": content})

        # Keep recent window within message & char budget while guaranteeing we start on 'user'
        window = clean[-max_msgs:]
        while window and window[0]["role"] != "user":
            window.pop(0)

        # Trim oldest user+assistant pairs if over character budget (protecting the latest user turn)
        total_chars = sum(len(x["content"]) for x in window)
        while total_chars > max_chars and len(window) >= 3:
            removed = window.pop(0)
            total_chars -= len(removed["content"])
            while window and window[0]["role"] != "user":
                r2 = window.pop(0)
                total_chars -= len(r2["content"])

        return [{"role": "system", "content": sys_prompt}] + window

    def _send_prompt(self, text: str):
        # Always flush any just-completed assistant reply BEFORE appending the new user turn!
        self._commit_pending_reply()
        prompt = text.strip()
        if not prompt:
            return
        snap = self.engine.snapshot()
        if snap["state"] != "ready":
            self.show_toast("Select an Offline or Online model first ([Y])")
            return
        self.messages.append({"role": "user", "content": prompt})
        self._save_history()
        self.auto_scroll = True
        self.view = "chat"

        ctx_msgs = self._build_context_messages(snap["mode"])
        self.engine.generate_async(ctx_msgs, temperature=0.7)

    def _open_online_cfg(self, item: dict):
        self.cfg_item = dict(item)
        self.cfg_field = 0
        self.cfg_val0 = self.online.get_lan_base_for(item) if item.get("is_lan") else (item.get("api_key") or "")
        self.cfg_val1 = item.get("api_model") or ""
        self.cfg_shift = False
        self.cfg_osk_row = 1
        self.cfg_osk_col = 0
        self.view = "online_cfg"

    def _save_online_cfg(self, activate: bool = True):
        item = self.cfg_item
        if not item:
            self.view = "models"
            return
        if item.get("is_lan"):
            self.online.update_item_config(item, lan_base=self.cfg_val0, api_model=self.cfg_val1)
        else:
            self.online.update_item_config(item, api_key=self.cfg_val0, api_model=self.cfg_val1)

        self._refresh_lists()
        updated = next((m for m in self.online_items if m["id"] == item["id"]), None)
        self.cfg_item = None
        if activate and updated and updated.get("configured"):
            self.last_model_id = updated["id"]
            self._save_state()
            self.engine.load_model(updated)
            self.view = "chat"
            self.show_toast(f"Saved & switched to {updated['name']}!", 2.2)
        else:
            self.view = "models"
            self.show_toast("Saved online_providers.json", 1.8)

    def _cfg_get_val(self) -> str:
        return self.cfg_val0 if self.cfg_field == 0 else self.cfg_val1

    def _cfg_set_val(self, val: str):
        if self.cfg_field == 0:
            self.cfg_val0 = val[:220]
        else:
            self.cfg_val1 = val[:96]

    def _on_dir(self, dx: int, dy: int):
        if self.view == "chat":
            if dy != 0:
                self.auto_scroll = False
                self.chat_scroll = max(0, min(self.chat_max_scroll, self.chat_scroll + dy * 42))
                if self.chat_scroll >= self.chat_max_scroll - 4:
                    self.auto_scroll = True

        elif self.view == "compose":
            if self.osk_in_quick:
                if dy > 0:
                    self.osk_in_quick = False
                    self.osk_row = 0
                elif dx != 0:
                    self.quick_idx = (self.quick_idx + dx) % len(QUICK_PROMPTS)
            else:
                if dy < 0 and self.osk_row == 0:
                    self.osk_in_quick = True
                elif dy != 0:
                    self.osk_row = (self.osk_row + dy) % len(OSK_ROWS)
                    self.osk_col = min(self.osk_col, len(OSK_ROWS[self.osk_row]) - 1)
                elif dx != 0:
                    self.osk_col = (self.osk_col + dx) % len(OSK_ROWS[self.osk_row])

        elif self.view == "models":
            if dx != 0:
                self.models_tab = 1 - self.models_tab
            elif dy != 0:
                if self.models_tab == 0 and self.model_items:
                    self.model_sel = (self.model_sel + dy) % len(self.model_items)
                elif self.models_tab == 1 and self.online_items:
                    self.online_sel = (self.online_sel + dy) % len(self.online_items)

        elif self.view == "online_cfg":
            rows = CFG_OSK_UPPER if self.cfg_shift else CFG_OSK_LOWER
            if dy != 0:
                self.cfg_osk_row = (self.cfg_osk_row + dy) % len(rows)
                self.cfg_osk_col = min(self.cfg_osk_col, len(rows[self.cfg_osk_row]) - 1)
            elif dx != 0:
                self.cfg_osk_col = (self.cfg_osk_col + dx) % len(rows[self.cfg_osk_row])

    def _on_button(self, btn: int):
        snap = self.engine.snapshot()
        dl = self.models.download_snapshot()

        if self.view == "chat":
            if snap["state"] == "generating":
                if btn == BTN_B:
                    self.engine.stop_generation()
                    self.show_toast("Stopped generation", 1.2)
                return

            if btn == BTN_A:
                if snap["state"] != "ready":
                    self._refresh_lists()
                    self.view = "models"
                else:
                    self.input_text = ""
                    self.osk_in_quick = True
                    self.view = "compose"
            elif btn == BTN_Y:
                self.online.load_config()
                self._refresh_lists()
                self.models_tab = 1 if snap["mode"] == "online" else 0
                self.view = "models"
                self.online.auto_discover_lan_async(force=False)
            elif btn == BTN_X:
                now = time.time()
                if not self.messages:
                    self.show_toast("Chat is already empty", 1.2)
                elif now < self.clear_confirm_until:
                    self.messages.clear()
                    self._save_history()
                    self.chat_scroll = 0
                    self.auto_scroll = True
                    self.clear_confirm_until = 0.0
                    self.show_toast("Cleared chat history", 1.5)
                else:
                    self.clear_confirm_until = now + 2.5
                    self.show_toast("Press [X] again to Clear Chat", 2.5)
            elif btn in (BTN_L1, BTN_L2):
                self.persona_idx = (self.persona_idx - 1) % len(PERSONAS)
                self._save_state()
                self.show_toast(f"Persona: {PERSONAS[self.persona_idx][1]}", 1.6)
            elif btn in (BTN_R1, BTN_R2):
                self.persona_idx = (self.persona_idx + 1) % len(PERSONAS)
                self._save_state()
                self.show_toast(f"Persona: {PERSONAS[self.persona_idx][1]}", 1.6)
            elif btn in (BTN_B, BTN_F):
                now = time.time()
                if btn == BTN_F or now < self.exit_confirm_until:
                    self.running = False
                else:
                    self.exit_confirm_until = now + 2.2
                    self.show_toast("Press [B] again to Exit", 2.2)

        elif self.view == "compose":
            if btn == BTN_B:
                self.view = "chat"
            elif btn == BTN_START:
                if self.input_text.strip():
                    self._send_prompt(self.input_text)
                elif self.osk_in_quick:
                    self._send_prompt(QUICK_PROMPTS[self.quick_idx])
            elif btn == BTN_Y:
                self.input_text = self.input_text[:-1]
            elif btn == BTN_X:
                self.input_text = ""
            elif btn == BTN_A:
                if self.osk_in_quick:
                    self._send_prompt(QUICK_PROMPTS[self.quick_idx])
                else:
                    key = OSK_ROWS[self.osk_row][self.osk_col]
                    if key == "SPACE":
                        if len(self.input_text) < 160:
                            self.input_text += " "
                    elif key == "BKSP":
                        self.input_text = self.input_text[:-1]
                    elif key == "CLEAR":
                        self.input_text = ""
                    elif key == "SEND":
                        if self.input_text.strip():
                            self._send_prompt(self.input_text)
                    else:
                        if len(self.input_text) < 160:
                            ch = key if (not self.input_text or self.input_text.endswith((". ", "? ", "! "))) else key.lower()
                            self.input_text += ch

        elif self.view == "models":
            if dl["active"]:
                if btn == BTN_B:
                    self.models.cancel_download()
                return
            if btn in (BTN_B, BTN_Y):
                self.view = "chat"
                return
            if btn in (BTN_L1, BTN_L2):
                self.models_tab = 0
                return
            if btn in (BTN_R1, BTN_R2):
                self.models_tab = 1
                self.online.auto_discover_lan_async(force=False)
                return

            if self.models_tab == 0:
                if btn == BTN_SELECT:
                    self.models.start_engine_download()
                elif btn == BTN_A and self.model_items:
                    item = self.model_items[self.model_sel]
                    if item["installed"]:
                        if not self.models.has_engine():
                            self.show_toast("Installing llama.cpp engine first...", 2.0)
                            self.models.start_engine_download()
                        else:
                            self.last_model_id = item["id"]
                            self._save_state()
                            self.engine.load_model(item)
                            self.view = "chat"
                            self.show_toast(f"Loading {item['name']} (Offline)...", 2.0)
                    elif item.get("url"):
                        self.models.start_model_download(item)
                elif btn == BTN_X and self.model_items:
                    item = self.model_items[self.model_sel]
                    if item["installed"] and item["id"] != snap["model_id"]:
                        if self.models.delete_model(item):
                            self._refresh_lists()
                            self.show_toast(f"Deleted {item['name']}")
                    elif item["id"] == snap["model_id"]:
                        self.show_toast("Switch models before deleting active one")
            else:
                if not self.online_items:
                    return
                item = self.online_items[self.online_sel]
                if btn == BTN_A:
                    if item.get("requires_key") and not item.get("configured"):
                        self._open_online_cfg(item)
                        self.show_toast(f"Enter {item['provider']} API key", 2.2)
                    else:
                        self.last_model_id = item["id"]
                        self._save_state()
                        self.engine.load_model(item)
                        self.view = "chat"
                        self.show_toast(f"Switched to {item['name']} (Online)", 2.0)
                elif btn == BTN_X:
                    self._open_online_cfg(item)
                elif btn == BTN_SELECT:
                    self.online.probe_async(item)

        elif self.view == "online_cfg":
            if btn == BTN_B:
                self.cfg_item = None
                self.view = "models"
            elif btn in (BTN_L1, BTN_R1, BTN_L2, BTN_R2):
                self.cfg_field = 1 - self.cfg_field
            elif btn == BTN_Y:
                self._cfg_set_val(self._cfg_get_val()[:-1])
            elif btn == BTN_X:
                self.cfg_shift = not self.cfg_shift
            elif btn == BTN_START:
                self._save_online_cfg(activate=True)
            elif btn == BTN_A:
                rows = CFG_OSK_UPPER if self.cfg_shift else CFG_OSK_LOWER
                key = rows[self.cfg_osk_row][self.cfg_osk_col]
                if key in ("SHIFT", "shift"):
                    self.cfg_shift = not self.cfg_shift
                elif key == "BKSP":
                    self._cfg_set_val(self._cfg_get_val()[:-1])
                elif key == "CLEAR":
                    self._cfg_set_val("")
                elif key == "SAVE":
                    self._save_online_cfg(activate=True)
                else:
                    self._cfg_set_val(self._cfg_get_val() + key)

    def _poll_inputs(self):
        ev = SDL_Event()
        while sdl.SDL_PollEvent(ctypes.byref(ev)):
            etype = int.from_bytes(ev.raw[0:4], "little")
            if etype == 0x100:  # SDL_QUIT
                self.running = False
            elif etype == 0x603:  # SDL_JOYBUTTONDOWN
                self._on_button(int(ev.raw[12]))
            elif etype == 0x303:  # SDL_TEXTINPUT (USB keyboard!)
                txt = bytes(ev.raw[12:44]).split(b"\x00", 1)[0].decode("utf-8", "ignore")
                if txt:
                    if self.view == "online_cfg":
                        self._cfg_set_val(self._cfg_get_val() + txt)
                    elif self.view == "chat" and self.engine.snapshot()["state"] == "ready":
                        self.view = "compose"
                        self.osk_in_quick = False
                        self.input_text += txt
                    elif self.view == "compose" and len(self.input_text) < 160:
                        self.input_text += txt
            elif etype == 0x300:  # SDL_KEYDOWN (USB keyboard nav / Enter / Backspace / Tab)
                sym = int.from_bytes(ev.raw[20:24], "little")
                if sym == 27:  # Esc
                    self._on_button(BTN_B)
                elif sym == 9 and self.view == "online_cfg":  # Tab switches field
                    self.cfg_field = 1 - self.cfg_field
                elif sym == 8:  # Backspace
                    if self.view == "compose":
                        self.input_text = self.input_text[:-1]
                    elif self.view == "online_cfg":
                        self._cfg_set_val(self._cfg_get_val()[:-1])
                elif sym == 13:  # Enter
                    if self.view == "compose" and self.input_text.strip():
                        self._send_prompt(self.input_text)
                    elif self.view == "online_cfg":
                        self._save_online_cfg(activate=True)
                    else:
                        self._on_button(BTN_A)
                elif sym == 1073741906:
                    self._on_dir(0, -1)
                elif sym == 1073741905:
                    self._on_dir(0, 1)
                elif sym == 1073741904:
                    self._on_dir(-1, 0)
                elif sym == 1073741903:
                    self._on_dir(1, 0)

        if self.joy:
            hat = sdl.SDL_JoystickGetHat(self.joy, 0)
            dx = -1 if (hat & 8) else (1 if (hat & 2) else 0)
            dy = -1 if (hat & 1) else (1 if (hat & 4) else 0)
            if dx == 0 and dy == 0:
                ax0 = sdl.SDL_JoystickGetAxis(self.joy, 0)
                ax1 = sdl.SDL_JoystickGetAxis(self.joy, 1)
                if abs(ax0) > 16000:
                    dx = 1 if ax0 > 0 else -1
                elif abs(ax1) > 16000:
                    dy = 1 if ax1 > 0 else -1

            now = time.time()
            cur = (dx, dy)
            if cur != (0, 0):
                if cur != self.dpad_prev:
                    self.dpad_prev = cur
                    self.dpad_next_rep = now + 0.28
                    self._on_dir(dx, dy)
                elif now >= self.dpad_next_rep:
                    self.dpad_next_rep = now + 0.09
                    self._on_dir(dx, dy)
            else:
                self.dpad_prev = (0, 0)

    def run(self):
        def _stop(_s, _f):
            self.running = False

        signal.signal(signal.SIGTERM, _stop)
        signal.signal(signal.SIGINT, _stop)

        try:
            while self.running:
                t0 = time.perf_counter()
                # Commit finished reply BEFORE polling inputs so rapid follow-ups never drop prior turns!
                self._commit_pending_reply()
                self._poll_inputs()
                if not self.running:
                    break
                self._commit_pending_reply()

                # Handle completed model/engine downloads
                dl = self.models.download_snapshot()
                if dl["finished_id"]:
                    fid = dl["finished_id"]
                    self.models.clear_finished()
                    self._refresh_lists()
                    if fid == "__engine__":
                        self.show_toast("llama.cpp Engine Installed!", 2.2)
                        self._autoload_last_model()
                    else:
                        item = next((m for m in self.model_items if m["id"] == fid), None)
                        if item and item["installed"] and self.models.has_engine():
                            self.last_model_id = item["id"]
                            self._save_state()
                            self.engine.load_model(item)
                            self.view = "chat"
                            self.show_toast(f"Downloaded & loading {item['name']}!", 2.4)

                # Refresh online list after live LAN discovery / probe finishes
                probe = self.online.probe_snapshot()
                if probe["done"]:
                    self.online.clear_probe_done()
                    self._refresh_lists()

                # Poll HW telemetry every 2.5s
                now = time.time()
                if now - self.last_hw_poll > 2.5:
                    self.ram_free_mb, self.cpu_temp_c = read_hw_telemetry()
                    self.last_hw_poll = now

                self.views.render(self)
                dt = time.perf_counter() - t0
                if dt < 0.016:
                    time.sleep(0.016 - dt)
        finally:
            self._commit_pending_reply()
            self._save_state()
            self._save_history()
            self.models.cancel_download()
            self.engine.shutdown()
            if self.joy:
                sdl.SDL_JoystickClose(self.joy)
            self.gfx.shutdown()


def main():
    PocketAIApp().run()


if __name__ == "__main__":
    main()
