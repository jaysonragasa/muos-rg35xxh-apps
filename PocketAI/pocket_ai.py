#!/usr/bin/env python3
"""
Pocket AI — 100% Offline Local LLM Chat Application for Anbernic RG35XX H (muOS).

Runs quantized tiny GGUF models (SmolLM2 135M/360M, Gemma 3 270M, Qwen2.5 0.5B, Qwen3 0.6B)
natively on the Allwinner H700 quad-core Cortex-A53 via ARM64 llama.cpp (llama-server).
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
    OSK_ROWS,
    PERSONAS,
    QUICK_PROMPTS,
    STATE_PATH,
)
from ai_core.llm_engine import PocketLLMEngine
from ai_core.model_manager import ModelManager
from ai_core.renderer import PocketRenderer, SDL_Event, read_hw_telemetry, sdl
from ai_core.views import PocketViews


class PocketAIApp:
    def __init__(self):
        self.running = True
        self.view = "chat"  # chat | compose | models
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

        # Model manager state
        self.models = ModelManager()
        self.model_items = self.models.list_models()
        self.model_sel = 0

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
        self.dpad_prev = (0, 0)
        self.dpad_next_rep = 0.0

        # Auto-load last used (or first installed) local GGUF model on startup!
        self._autoload_installed_model()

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

    def show_toast(self, msg: str, dur: float = 2.2):
        self.toast_msg = msg
        self.toast_until = time.time() + dur

    def _autoload_installed_model(self):
        if not self.models.has_engine():
            return
        self.model_items = self.models.list_models()
        preferred = next((m for m in self.model_items if m["id"] == self.last_model_id and m["installed"]), None)
        if not preferred:
            preferred = next((m for m in self.model_items if m["installed"]), None)
        if preferred:
            self.last_model_id = preferred["id"]
            self.engine.load_model(preferred)

    def _on_reply_done(self, text: str, tps: float):
        self._pending_reply = (text, tps)

    def _send_prompt(self, text: str):
        prompt = text.strip()
        if not prompt:
            return
        snap = self.engine.snapshot()
        if snap["state"] != "ready":
            self.show_toast("Load a GGUF model first ([Y] Models)")
            return
        self.messages.append({"role": "user", "content": prompt})
        self.auto_scroll = True
        self.view = "chat"

        # Keep conversation window compact for 1 GB RAM fast prompt eval (last 6 turns)
        _, _, sys_prompt = PERSONAS[self.persona_idx]
        ctx_msgs = [{"role": "system", "content": sys_prompt}]
        for m in self.messages[-6:]:
            ctx_msgs.append({"role": m["role"], "content": m["content"]})

        self.engine.generate_async(ctx_msgs, max_tokens=200, temperature=0.7)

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
            if dy != 0 and self.model_items:
                self.model_sel = (self.model_sel + dy) % len(self.model_items)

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
                    self.model_items = self.models.list_models()
                    self.view = "models"
                else:
                    self.input_text = ""
                    self.osk_in_quick = True
                    self.view = "compose"
            elif btn == BTN_Y:
                self.model_items = self.models.list_models()
                self.view = "models"
            elif btn == BTN_X:
                self.messages.clear()
                self.chat_scroll = 0
                self.auto_scroll = True
                self.show_toast("Started new chat", 1.4)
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
            elif btn == BTN_SELECT:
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
                        self.show_toast(f"Loading {item['name']}...", 2.0)
                elif item.get("url"):
                    self.models.start_model_download(item)
            elif btn == BTN_X and self.model_items:
                item = self.model_items[self.model_sel]
                if item["installed"] and item["id"] != snap["model_id"]:
                    if self.models.delete_model(item):
                        self.model_items = self.models.list_models()
                        self.show_toast(f"Deleted {item['name']}")
                elif item["id"] == snap["model_id"]:
                    self.show_toast("Switch models before deleting active one")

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
                    if self.view == "chat" and self.engine.snapshot()["state"] == "ready":
                        self.view = "compose"
                        self.osk_in_quick = False
                    if self.view == "compose" and len(self.input_text) < 160:
                        self.input_text += txt
            elif etype == 0x300:  # SDL_KEYDOWN (USB keyboard nav / Enter / Backspace)
                sym = int.from_bytes(ev.raw[20:24], "little")
                if sym == 27:  # Esc
                    self._on_button(BTN_B)
                elif sym == 8 and self.view == "compose":  # Backspace
                    self.input_text = self.input_text[:-1]
                elif sym == 13:  # Enter
                    if self.view == "compose" and self.input_text.strip():
                        self._send_prompt(self.input_text)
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
                self._poll_inputs()
                if not self.running:
                    break

                # Commit finished streaming reply on main thread
                if self._pending_reply is not None:
                    txt, tps = self._pending_reply
                    self._pending_reply = None
                    self.messages.append({"role": "assistant", "content": txt, "tps": tps})
                    self.auto_scroll = True

                # Handle completed model/engine downloads
                dl = self.models.download_snapshot()
                if dl["finished_id"]:
                    fid = dl["finished_id"]
                    self.models.clear_finished()
                    self.model_items = self.models.list_models()
                    if fid == "__engine__":
                        self.show_toast("llama.cpp Engine Installed!", 2.2)
                        self._autoload_installed_model()
                    else:
                        item = next((m for m in self.model_items if m["id"] == fid), None)
                        if item and item["installed"] and self.models.has_engine():
                            self.last_model_id = item["id"]
                            self._save_state()
                            self.engine.load_model(item)
                            self.view = "chat"
                            self.show_toast(f"Downloaded & loading {item['name']}!", 2.4)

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
            self._save_state()
            self.models.cancel_download()
            self.engine.shutdown()
            if self.joy:
                sdl.SDL_JoystickClose(self.joy)
            self.gfx.shutdown()


def main():
    PocketAIApp().run()


if __name__ == "__main__":
    main()
