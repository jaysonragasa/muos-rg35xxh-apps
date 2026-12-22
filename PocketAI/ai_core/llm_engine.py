#!/usr/bin/env python3
"""Dual-Mode LLM Engine: Local ARM64 llama-server + Online OpenAI-Compatible Streaming Client."""

import json
import os
import ssl
import subprocess
import threading
import time
import urllib.error
import urllib.request

from ai_core.constants import (
    APP_DIR,
    BIN_DIR,
    LLAMA_BASE_URL,
    LLAMA_PORT,
    LLAMA_SERVER_BIN,
)


def _extract_http_error(exc: urllib.error.HTTPError) -> str:
    """Extract a concise, human-readable error message from OpenAI/Gemini/Groq JSON errors."""
    code = getattr(exc, "code", 0)
    raw = ""
    try:
        raw = exc.read(512).decode("utf-8", "ignore").strip()
    except Exception:
        pass
    if raw:
        try:
            obj = json.loads(raw)
            if isinstance(obj, list) and obj and isinstance(obj[0], dict):
                obj = obj[0]
            err = obj.get("error") if isinstance(obj, dict) else None
            if isinstance(err, dict) and err.get("message"):
                return f"HTTP {code}: {str(err['message'])[:110]}"
            if isinstance(err, str) and err:
                return f"HTTP {code}: {err[:110]}"
            if isinstance(obj, dict) and obj.get("message"):
                m_txt = str(obj["message"])[:90]
                if code == 429:
                    return f"HTTP 429: {m_txt} (free tier ~2/min — wait ~30s or use Offline)"
                return f"HTTP {code}: {m_txt}"
        except Exception:
            pass
    if code in (401, 403):
        return f"HTTP {code}: Invalid or missing API key (press [Y] -> [X] to configure)"
    if code == 429:
        return "HTTP 429: Free rate limit — wait ~30s or switch to another model ([Y])"
    return f"HTTP {code}: {str(exc.reason)[:80]}"


class PocketLLMEngine:
    """
    Unified LLM backend supporting BOTH:
      1. Offline Local Mode: manages llama-server on 127.0.0.1:18088 (Cortex-A53 tuned).
      2. Online / LAN Mode: shuts down local llama-server to free RAM/battery and streams
         from any OpenAI-compatible Cloud API (Gemini, Groq, OpenRouter, OpenAI, Pollinations)
         or Home-PC LAN Server (Ollama, LM Studio, custom vLLM/llama-server).
    """

    def __init__(self):
        self.lock = threading.Lock()
        self.proc: subprocess.Popen | None = None
        self.mode = "local"  # local | online
        self.state = "idle"  # idle | loading | ready | generating | error
        self.status_msg = "No model loaded"
        self.loaded_model_id = ""
        self.loaded_model_name = ""
        self.loaded_provider = "Offline GGUF"
        self.loaded_path = ""
        self.remote_cfg: dict | None = None

        # Live streaming metrics
        self.stream_text = ""
        self.tok_count = 0
        self.tok_per_sec = 0.0
        self.gen_started_at = 0.0
        self._stop_gen = False
        self._gen_thread: threading.Thread | None = None
        self._load_thread: threading.Thread | None = None
        self._load_gen = 0
        self.on_reply_done = None  # optional callback(final_text: str, tok_s: float, model_label: str, mode: str)

    def _kill_proc(self):
        if self.proc is not None:
            try:
                self.proc.terminate()
                self.proc.wait(timeout=2.0)
            except Exception:
                try:
                    self.proc.kill()
                except Exception:
                    pass
            self.proc = None

    def load_model(self, model_item: dict):
        """Activate either a local GGUF model or an online/LAN OpenAI-compatible model."""
        if model_item.get("mode") == "online":
            self._load_online_model(model_item)
        else:
            self._load_local_model(model_item)

    def _load_online_model(self, model_item: dict):
        """Switch immediately to an online cloud or LAN model & stop local llama-server."""
        self.stop_generation()
        with self.lock:
            self._load_gen += 1
        # Free ~150-350 MB RAM and stop background CPU usage immediately
        self._kill_proc()

        if model_item.get("requires_key") and not (model_item.get("api_key") or "").strip():
            with self.lock:
                self.mode = "online"
                self.state = "error"
                self.remote_cfg = dict(model_item)
                self.loaded_model_id = model_item["id"]
                self.loaded_model_name = model_item["name"]
                self.loaded_provider = model_item.get("provider", "Online")
                self.status_msg = f"Set {self.loaded_provider} API key ([Y] -> [X])"
            return

        with self.lock:
            self.mode = "online"
            self.state = "ready"
            self.remote_cfg = dict(model_item)
            self.loaded_model_id = model_item["id"]
            self.loaded_model_name = model_item["name"]
            self.loaded_provider = model_item.get("provider", "Online")
            self.loaded_path = ""
            self.tok_per_sec = 0.0
            self.status_msg = f"Online • {model_item['name']}"

    def _load_local_model(self, model_item: dict):
        """Start (or restart) llama-server asynchronously with the selected GGUF model."""
        path = model_item.get("local_path") or ""
        if not path or not os.path.isfile(path):
            with self.lock:
                self.mode = "local"
                self.state = "error"
                self.status_msg = "Model file missing — download in [Y] Models"
            return
        if not os.path.isfile(LLAMA_SERVER_BIN):
            with self.lock:
                self.mode = "local"
                self.state = "error"
                self.status_msg = "llama-server missing — install in [Y] Models"
            return

        self.stop_generation()
        with self.lock:
            self._load_gen += 1
            my_gen = self._load_gen
            self.mode = "local"
            self.remote_cfg = None
            self.state = "loading"
            self.status_msg = f"Loading {model_item['name']}..."
            self.loaded_model_id = model_item["id"]
            self.loaded_model_name = model_item["name"]
            self.loaded_provider = "Offline GGUF"
            self.loaded_path = path
            self.tok_per_sec = 0.0

        ctx_sz = int(model_item.get("ctx", 768))

        def _boot():
            self._kill_proc()
            env = os.environ.copy()
            ld = env.get("LD_LIBRARY_PATH", "")
            env["LD_LIBRARY_PATH"] = f"{BIN_DIR}:{ld}" if ld else BIN_DIR
            # Critical on Cortex-A53: prevent OpenMP spin-wait contention (3.4x faster gen!)
            env["OMP_WAIT_POLICY"] = "PASSIVE"
            env["GOMP_SPINCOUNT"] = "0"
            log_path = os.path.join(APP_DIR, "llama_server.log")

            cmd = [
                LLAMA_SERVER_BIN,
                "-m", path,
                "--host", "127.0.0.1",
                "--port", str(LLAMA_PORT),
                "-np", "1",
                "-t", "3",
                "-tb", "3",
                "-c", str(ctx_sz),
                "-b", "128",
                "-ub", "64",
                "-nr",
                "-fa", "off",
                "-fit", "off",
                "--no-ui",
                "--no-warmup",
            ]
            try:
                log_f = open(log_path, "wb")
                proc = subprocess.Popen(
                    cmd, cwd=BIN_DIR, env=env,
                    stdout=log_f, stderr=subprocess.STDOUT,
                )
            except Exception as exc:
                with self.lock:
                    if self._load_gen == my_gen:
                        self.state = "error"
                        self.status_msg = f"Failed to launch engine: {exc}"
                return

            self.proc = proc
            t0 = time.time()
            while time.time() - t0 < 45.0:
                with self.lock:
                    if self._load_gen != my_gen:
                        return
                if proc.poll() is not None:
                    err_tail = ""
                    try:
                        lines = open(log_path, "r", encoding="utf-8", errors="ignore").read().strip().splitlines()
                        if lines:
                            err_tail = lines[-1][-64:]
                    except OSError:
                        pass
                    with self.lock:
                        if self._load_gen == my_gen:
                            self.state = "error"
                            self.status_msg = f"Engine exited ({proc.returncode}): {err_tail}"
                    return
                try:
                    with urllib.request.urlopen(f"{LLAMA_BASE_URL}/health", timeout=1.0) as r:
                        data = json.loads(r.read().decode("utf-8", "ignore"))
                        if data.get("status") == "ok":
                            with self.lock:
                                if self._load_gen == my_gen:
                                    self.state = "ready"
                                    self.status_msg = f"Offline • {model_item['name']} ({time.time()-t0:.1f}s)"
                            return
                except Exception:
                    pass
                time.sleep(0.25)

            with self.lock:
                if self._load_gen == my_gen:
                    self.state = "error"
                    self.status_msg = "Timed out loading model"

        self._load_thread = threading.Thread(target=_boot, daemon=True)
        self._load_thread.start()

    def generate_async(self, messages: list[dict], max_tokens: int | None = None, temperature: float = 0.7):
        """Stream (or fetch) a chat completion asynchronously for either local or online mode."""
        with self.lock:
            if self.state != "ready":
                return False
            self.state = "generating"
            self.stream_text = ""
            self.tok_count = 0
            self.tok_per_sec = 0.0
            self.gen_started_at = time.time()
            self._stop_gen = False
            mode = self.mode
            remote = dict(self.remote_cfg) if self.remote_cfg else None
            model_label = self.loaded_model_name or "Pocket AI"
            self.status_msg = f"Asking {remote['provider']}..." if (mode == "online" and remote) else "Thinking..."

        if mode == "online" and remote:
            url = remote["url"]
            do_stream = bool(remote.get("stream", True))
            headers = {
                "Content-Type": "application/json",
                "User-Agent": "Mozilla/5.0 (Linux; aarch64) PocketAI/1.1",
            }
            key = (remote.get("api_key") or "").strip()
            if key:
                headers["Authorization"] = f"Bearer {key}"
            if remote.get("key_group") == "openrouter" or "openrouter.ai" in url:
                headers["HTTP-Referer"] = "https://github.com/jaysonragasa/muos-rg35xxh-apps"
                headers["X-Title"] = "Pocket AI (RG35XX H)"

            if remote.get("minimal_payload"):
                body_dict = {"messages": messages}
                am = (remote.get("api_model") or "").strip()
                if am and am.lower() not in ("auto", "default"):
                    body_dict["model"] = am
                elif key and remote.get("key_group") == "pollinations":
                    url = "https://gen.pollinations.ai/v1/chat/completions"
                    body_dict["model"] = "openai"
            else:
                body_dict = {
                    "model": remote["api_model"],
                    "messages": messages,
                    "stream": do_stream,
                    "max_tokens": max_tokens or 380,
                    "temperature": temperature,
                }
            timeout_s = 45
            ssl_ctx = ssl.create_default_context() if url.startswith("https://") else None
        else:
            url = f"{LLAMA_BASE_URL}/v1/chat/completions"
            do_stream = True
            headers = {"Content-Type": "application/json"}
            body_dict = {
                "messages": messages,
                "stream": True,
                "max_tokens": max_tokens or 200,
                "temperature": temperature,
                "top_p": 0.9,
                "repeat_penalty": 1.12,
                "chat_template_kwargs": {"enable_thinking": False},
            }
            timeout_s = 60
            ssl_ctx = None

        payload = json.dumps(body_dict).encode("utf-8")

        def _stream():
            final_text = ""
            first_tok_t = 0.0
            toks = 0
            t_req = time.time()
            try:
                req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
                open_kw = {"timeout": timeout_s}
                if ssl_ctx is not None:
                    open_kw["context"] = ssl_ctx
                with urllib.request.urlopen(req, **open_kw) as resp:
                    ct = (resp.headers.get("Content-Type") or "").lower()
                    if (not do_stream) or ("application/json" in ct and "event-stream" not in ct):
                        raw = resp.read().decode("utf-8", "ignore")
                        data = json.loads(raw)
                        msg_obj = data["choices"][0].get("message", {})
                        final_text = (msg_obj.get("content") or "").strip()
                        usage = data.get("usage") or {}
                        toks = int(usage.get("completion_tokens") or max(1, len(final_text) // 4))
                        elapsed = max(0.1, time.time() - t_req)
                        tps = toks / elapsed
                        with self.lock:
                            self.stream_text = final_text
                            self.tok_count = toks
                            self.tok_per_sec = tps
                            self.status_msg = f"Done • {tps:.1f} tok/s"
                    else:
                        while not self._stop_gen:
                            raw_line = resp.readline()
                            if not raw_line:
                                break
                            line = raw_line.decode("utf-8", "ignore").strip()
                            if not line.startswith("data:"):
                                continue
                            body = line[5:].strip()
                            if body == "[DONE]":
                                break
                            try:
                                chunk = json.loads(body)
                                choices = chunk.get("choices") or []
                                if not choices:
                                    continue
                                delta = choices[0].get("delta") or {}
                                piece = delta.get("content") or ""
                                r_piece = delta.get("reasoning_content") or delta.get("reasoning") or ""
                                if r_piece and not piece:
                                    toks += 1
                                    with self.lock:
                                        self.tok_count = toks
                                        self.status_msg = f"Thinking... ({toks} tok)"
                                elif piece:
                                    if not first_tok_t:
                                        first_tok_t = time.time()
                                    final_text += piece
                                    toks += 1
                                    elapsed = max(0.05, time.time() - first_tok_t)
                                    tps = toks / elapsed
                                    with self.lock:
                                        self.stream_text = final_text
                                        self.tok_count = toks
                                        self.tok_per_sec = tps
                                        self.status_msg = f"Streaming {tps:.1f} tok/s"
                            except Exception:
                                continue
            except urllib.error.HTTPError as he:
                if not final_text:
                    final_text = f"[{_extract_http_error(he)}]"
            except Exception as exc:
                if not final_text:
                    final_text = f"[Connection Error: {str(exc)[:85]}]"
            finally:
                tps_final = self.tok_per_sec
                with self.lock:
                    if self.state == "generating":
                        self.state = "ready"
                        tag = "Online" if mode == "online" else "Offline"
                        self.status_msg = (
                            f"{tag} • {tps_final:.1f} tok/s"
                            if tps_final > 0
                            else f"{tag} • {model_label}"
                        )
                cb = self.on_reply_done
                if cb:
                    cb(final_text.strip() or "(stopped)", tps_final, model_label, mode)

        self._gen_thread = threading.Thread(target=_stream, daemon=True)
        self._gen_thread.start()
        return True

    def stop_generation(self):
        self._stop_gen = True

    def snapshot(self) -> dict:
        with self.lock:
            return {
                "mode": self.mode,
                "state": self.state,
                "status_msg": self.status_msg,
                "model_id": self.loaded_model_id,
                "model_name": self.loaded_model_name,
                "provider": self.loaded_provider,
                "stream_text": self.stream_text,
                "tok_count": self.tok_count,
                "tok_per_sec": self.tok_per_sec,
            }

    def shutdown(self):
        self._stop_gen = True
        with self.lock:
            self._load_gen += 1
        self._kill_proc()
