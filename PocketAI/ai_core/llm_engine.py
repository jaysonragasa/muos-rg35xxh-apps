#!/usr/bin/env python3
"""Local llama-server Process Manager & Real-Time SSE Token-by-Token Streaming Client."""

import json
import os
import subprocess
import threading
import time
import urllib.request

from ai_core.constants import (
    APP_DIR,
    BIN_DIR,
    LLAMA_BASE_URL,
    LLAMA_PORT,
    LLAMA_SERVER_BIN,
)


class PocketLLMEngine:
    """
    Runs llama-server locally on 127.0.0.1:18088 (keeps tiny GGUF warm in RAM with
    Cortex-A53 4-thread CPU inference) and streams replies token-by-token via OpenAI SSE API.
    """

    def __init__(self):
        self.lock = threading.Lock()
        self.proc: subprocess.Popen | None = None
        self.state = "idle"  # idle | loading | ready | generating | error
        self.status_msg = "No model loaded"
        self.loaded_model_id = ""
        self.loaded_model_name = ""
        self.loaded_path = ""

        # Live streaming metrics
        self.stream_text = ""
        self.tok_count = 0
        self.tok_per_sec = 0.0
        self.gen_started_at = 0.0
        self._stop_gen = False
        self._gen_thread: threading.Thread | None = None
        self._load_thread: threading.Thread | None = None
        self._load_gen = 0
        self.on_reply_done = None  # optional callback(final_text: str, tok_s: float)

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
        """Start (or restart) llama-server asynchronously with the selected GGUF model."""
        path = model_item.get("local_path") or ""
        if not path or not os.path.isfile(path):
            with self.lock:
                self.state = "error"
                self.status_msg = "Model file missing — download in [Y] Models"
            return
        if not os.path.isfile(LLAMA_SERVER_BIN):
            with self.lock:
                self.state = "error"
                self.status_msg = "llama-server missing — install in [Y] Models"
            return

        self.stop_generation()
        with self.lock:
            self._load_gen += 1
            my_gen = self._load_gen
            self.state = "loading"
            self.status_msg = f"Loading {model_item['name']}..."
            self.loaded_model_id = model_item["id"]
            self.loaded_model_name = model_item["name"]
            self.loaded_path = path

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

            # Tuned specifically for Allwinner H700 (4x Cortex-A53 ARMv8.0, 1 GB RAM):
            # -t 3 leaves 1 core for OS/UI (+52% faster than -t 4!), -np 1 single slot, -nr, -fa off, -fit off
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
            # Poll /health up to 45s while GGUF loads on Cortex-A53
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
                                    self.status_msg = f"Ready • {model_item['name']} ({time.time()-t0:.1f}s)"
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

    def generate_async(self, messages: list[dict], max_tokens: int = 220, temperature: float = 0.7):
        """Stream a chat completion token-by-token in a background thread."""
        with self.lock:
            if self.state != "ready":
                return False
            self.state = "generating"
            self.stream_text = ""
            self.tok_count = 0
            self.tok_per_sec = 0.0
            self.gen_started_at = time.time()
            self._stop_gen = False
            self.status_msg = "Thinking..."

        payload = json.dumps({
            "messages": messages,
            "stream": True,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "top_p": 0.9,
            "repeat_penalty": 1.12,
        }).encode("utf-8")

        def _stream():
            final_text = ""
            first_tok_t = 0.0
            toks = 0
            try:
                req = urllib.request.Request(
                    f"{LLAMA_BASE_URL}/v1/chat/completions",
                    data=payload,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=60) as resp:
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
                            delta = chunk["choices"][0].get("delta", {})
                            piece = delta.get("content") or ""
                            if piece:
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
            except Exception as exc:
                if not final_text:
                    final_text = f"[Error: {str(exc)[:60]}]"
            finally:
                tps_final = self.tok_per_sec
                with self.lock:
                    if self.state == "generating":
                        self.state = "ready"
                        self.status_msg = f"Done • {tps_final:.1f} tok/s" if tps_final > 0 else "Ready"
                cb = self.on_reply_done
                if cb:
                    cb(final_text.strip() or "(stopped)", tps_final)

        self._gen_thread = threading.Thread(target=_stream, daemon=True)
        self._gen_thread.start()
        return True

    def stop_generation(self):
        self._stop_gen = True

    def snapshot(self) -> dict:
        with self.lock:
            return {
                "state": self.state,
                "status_msg": self.status_msg,
                "model_id": self.loaded_model_id,
                "model_name": self.loaded_model_name,
                "stream_text": self.stream_text,
                "tok_count": self.tok_count,
                "tok_per_sec": self.tok_per_sec,
            }

    def shutdown(self):
        self._stop_gen = True
        with self.lock:
            self._load_gen += 1
        self._kill_proc()
