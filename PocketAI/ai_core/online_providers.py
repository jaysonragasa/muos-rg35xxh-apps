#!/usr/bin/env python3
"""Online Cloud & Home-LAN Model Provider Manager (OpenAI-Compatible Endpoints)."""

import json
import os
import socket
import ssl
import threading
import urllib.error
import urllib.request

from ai_core.constants import ONLINE_CONFIG_PATH, ONLINE_MODEL_PRESETS


def _detect_lan_prefix() -> str:
    """Best-effort detection of the handheld's active Wi-Fi IPv4 /24 subnet prefix."""
    s = None
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.2)
        s.connect(("1.1.1.1", 80))
        ip = s.getsockname()[0]
        parts = ip.split(".")
        if len(parts) == 4 and not ip.startswith("127."):
            return f"{parts[0]}.{parts[1]}.{parts[2]}."
    except Exception:
        pass
    finally:
        if s is not None:
            try:
                s.close()
            except Exception:
                pass
    return "192.168.1."


def normalize_chat_url(base_or_full: str) -> str:
    """Turn a base host/URL like 'http://192.168.1.50:11434' into '.../v1/chat/completions'."""
    u = (base_or_full or "").strip().rstrip("/")
    if not u:
        return ""
    if not u.startswith(("http://", "https://")):
        u = "http://" + u
    if u.endswith("/chat/completions") or u.endswith("/openai"):
        return u
    if u.endswith("/v1") or u.endswith("/openai/v1"):
        return u + "/chat/completions"
    return u + "/v1/chat/completions"


def derive_models_url(chat_url: str) -> str:
    """Derive the OpenAI-compatible /models discovery URL from a chat completions URL."""
    u = (chat_url or "").strip().rstrip("/")
    if u.endswith("/chat/completions"):
        return u[: -len("/chat/completions")] + "/models"
    if u.endswith("/openai"):
        return u[: -len("/openai")] + "/models"
    return u + "/models"


def mask_secret(key: str) -> str:
    k = (key or "").strip()
    if not k:
        return ""
    if len(k) <= 8:
        return "*" * len(k)
    return f"{k[:4]}...{k[-4:]}"


class OnlineProviderManager:
    """
    Manages persistent cloud API keys, LAN Ollama/LM Studio hosts, custom OpenAI
    endpoints, and non-blocking live endpoint testing & LAN model discovery.
    """

    def __init__(self):
        self.lock = threading.Lock()
        self.lan_prefix = _detect_lan_prefix()
        self.config = self._default_config()
        self.discovered_models: list[dict] = []

        # Async probe / discovery status
        self.probing = False
        self.probe_msg = ""
        self.probe_ok = False
        self.probe_done_flag = False

        self.load_config()

    def _default_config(self) -> dict:
        return {
            "_note": (
                "Paste API keys into provider_keys (Gemini, Groq, OpenRouter, DeepSeek, OpenAI) "
                "or set your PC IP in lan_hosts for Ollama/LM Studio. Never share this file publicly."
            ),
            "provider_keys": {
                "ovh": "",
                "gemini": "",
                "groq": "",
                "openrouter": "",
                "deepseek": "",
                "openai": "",
            },
            "lan_hosts": {
                "ollama": f"http://{self.lan_prefix}100:11434",
                "lmstudio": f"http://{self.lan_prefix}100:1234",
            },
            "model_overrides": {},
            "custom_models": [],
        }

    def load_config(self):
        """Load online_providers.json (creating a clean starter file on first run)."""
        cfg = self._default_config()
        if os.path.isfile(ONLINE_CONFIG_PATH):
            try:
                with open(ONLINE_CONFIG_PATH, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                if isinstance(raw, dict):
                    if isinstance(raw.get("provider_keys"), dict):
                        cfg["provider_keys"].update(
                            {str(k): str(v or "").strip() for k, v in raw["provider_keys"].items()}
                        )
                    if isinstance(raw.get("lan_hosts"), dict):
                        cfg["lan_hosts"].update(
                            {str(k): str(v or "").strip() for k, v in raw["lan_hosts"].items()}
                        )
                    if isinstance(raw.get("model_overrides"), dict):
                        cfg["model_overrides"] = {
                            str(k): str(v or "").strip()
                            for k, v in raw["model_overrides"].items()
                            if str(v or "").strip()
                        }
                    if isinstance(raw.get("custom_models"), list):
                        cfg["custom_models"] = [
                            m for m in raw["custom_models"] if isinstance(m, dict)
                        ]
            except Exception:
                pass
            self.config = cfg
        else:
            self.config = cfg
            self.save_config()

    def save_config(self):
        try:
            tmp = ONLINE_CONFIG_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.config, f, indent=2)
            os.replace(tmp, ONLINE_CONFIG_PATH)
        except OSError:
            pass

    def get_key_for(self, item: dict) -> str:
        inline = (item.get("inline_key") or "").strip()
        if inline:
            return inline
        grp = item.get("key_group") or ""
        if grp:
            return (self.config.get("provider_keys", {}).get(grp) or "").strip()
        return ""

    def get_lan_base_for(self, item: dict) -> str:
        lg = item.get("lan_group") or ""
        if lg:
            cfg_host = (self.config.get("lan_hosts", {}).get(lg) or "").strip()
            if cfg_host:
                return cfg_host
        url = (item.get("url") or "").strip().rstrip("/")
        if url.endswith("/v1/chat/completions"):
            return url[: -len("/v1/chat/completions")]
        return url

    def list_models(self) -> list[dict]:
        """Return built-in online presets + live discovered LAN models + custom JSON models."""
        items: list[dict] = []
        overrides = self.config.get("model_overrides", {})

        for preset in ONLINE_MODEL_PRESETS:
            ent = dict(preset)
            ent["mode"] = "online"
            ent["installed"] = True  # No download needed

            # Apply LAN host override
            lg = ent.get("lan_group") or ""
            if lg:
                base = self.config.get("lan_hosts", {}).get(lg, "")
                if base:
                    ent["lan_base"] = base.rstrip("/")
                    ent["url"] = normalize_chat_url(base)

            # Apply custom model ID override
            if ent["id"] in overrides:
                ent["api_model"] = overrides[ent["id"]]

            key = self.get_key_for(ent)
            ent["api_key"] = key
            ent["masked_key"] = mask_secret(key)
            ent["configured"] = (not ent["requires_key"]) or bool(key)
            if ent["is_lan"]:
                host_disp = ent.get("lan_base", ent["url"]).replace("http://", "").replace("https://", "")
                ent["ram_note"] = f"{host_disp} • {ent['api_model']}"
            else:
                k_note = f"Key {ent['masked_key']}" if key else ("No key needed" if not ent["requires_key"] else "Needs API key")
                ent["ram_note"] = f"{ent['api_model']} • {k_note}"
            items.append(ent)

        # Append live-discovered LAN models (e.g. from Ollama / LM Studio [SELECT] scan)
        with self.lock:
            disc = list(self.discovered_models)
        for dm in disc:
            items.append(dict(dm))

        # Append user-defined custom_models from online_providers.json
        for idx, cm in enumerate(self.config.get("custom_models", [])):
            url = normalize_chat_url(cm.get("url") or cm.get("base_url") or "")
            api_model = (cm.get("model") or cm.get("api_model") or "").strip()
            if not url or not api_model:
                continue
            key = (cm.get("api_key") or "").strip()
            name = (cm.get("name") or api_model)[:34]
            items.append({
                "id": cm.get("id") or f"online::custom::{idx}",
                "name": name,
                "provider": (cm.get("provider") or "Custom API")[:18],
                "key_group": "",
                "inline_key": key,
                "api_key": key,
                "masked_key": mask_secret(key),
                "badge": "CUSTOM",
                "url": url,
                "api_model": api_model,
                "requires_key": False,
                "is_lan": url.startswith("http://"),
                "stream": bool(cm.get("stream", True)),
                "mode": "online",
                "installed": True,
                "configured": True,
                "ram_note": f"{api_model} • Custom Endpoint",
                "desc": (cm.get("desc") or url)[:64],
                "custom_idx": idx,
            })

        return items

    def update_item_config(
        self,
        item: dict,
        api_key: str | None = None,
        lan_base: str | None = None,
        api_model: str | None = None,
    ):
        """Persist updated API key, LAN host, or model ID into online_providers.json."""
        if item.get("custom_idx") is not None:
            idx = int(item["custom_idx"])
            customs = self.config.get("custom_models", [])
            if 0 <= idx < len(customs):
                if api_key is not None:
                    customs[idx]["api_key"] = api_key.strip()
                if lan_base is not None and lan_base.strip():
                    customs[idx]["url"] = normalize_chat_url(lan_base.strip())
                if api_model is not None and api_model.strip():
                    customs[idx]["model"] = api_model.strip()
        else:
            grp = item.get("key_group") or ""
            if api_key is not None and grp:
                self.config.setdefault("provider_keys", {})[grp] = api_key.strip()
            lg = item.get("lan_group") or ""
            if lan_base is not None and lg and lan_base.strip():
                b = lan_base.strip().rstrip("/")
                if not b.startswith(("http://", "https://")):
                    b = "http://" + b
                self.config.setdefault("lan_hosts", {})[lg] = b
            if api_model is not None and api_model.strip():
                self.config.setdefault("model_overrides", {})[item["id"]] = api_model.strip()

        self.save_config()

    def probe_snapshot(self) -> dict:
        with self.lock:
            return {
                "active": self.probing,
                "msg": self.probe_msg,
                "ok": self.probe_ok,
                "done": self.probe_done_flag,
            }

    def clear_probe_done(self):
        with self.lock:
            self.probe_done_flag = False

    def probe_async(self, item: dict):
        """Reload online_providers.json and test connectivity or discover LAN models."""
        with self.lock:
            if self.probing:
                return
            self.probing = True
            self.probe_msg = f"Testing {item['provider']}..."
            self.probe_ok = False
            self.probe_done_flag = False

        # Reload disk config first in case user edited online_providers.json over SSH/SD
        self.load_config()
        refreshed = next((m for m in self.list_models() if m["id"] == item["id"]), item)

        def _worker():
            ok = False
            msg = ""
            try:
                ctx = ssl.create_default_context()
                headers = {"User-Agent": "Mozilla/5.0 PocketAI/1.0"}
                key = refreshed.get("api_key") or ""
                if key:
                    headers["Authorization"] = f"Bearer {key}"

                if refreshed.get("is_lan"):
                    base = self.get_lan_base_for(refreshed).rstrip("/")
                    found: list[str] = []
                    # Try OpenAI /v1/models first
                    try:
                        req = urllib.request.Request(f"{base}/v1/models", headers=headers)
                        with urllib.request.urlopen(req, timeout=4.0) as r:
                            data = json.loads(r.read().decode("utf-8", "ignore"))
                            for ent in data.get("data", []):
                                mid = ent.get("id")
                                if mid:
                                    found.append(str(mid))
                    except Exception:
                        pass

                    # Ollama fallback: /api/tags
                    if not found and refreshed.get("lan_group") == "ollama":
                        try:
                            req = urllib.request.Request(f"{base}/api/tags", headers=headers)
                            with urllib.request.urlopen(req, timeout=4.0) as r:
                                data = json.loads(r.read().decode("utf-8", "ignore"))
                                for ent in data.get("models", []):
                                    mid = ent.get("name")
                                    if mid:
                                        found.append(str(mid))
                        except Exception:
                            pass

                    if found:
                        lg = refreshed.get("lan_group") or "lan"
                        prov = refreshed["provider"]
                        chat_u = normalize_chat_url(base)
                        new_disc = []
                        for mid in found[:8]:
                            new_disc.append({
                                "id": f"online::disc::{lg}::{mid}",
                                "name": f"{mid[:26]} ({prov.split()[0]})",
                                "provider": prov,
                                "key_group": "",
                                "lan_group": lg,
                                "lan_base": base,
                                "api_key": key,
                                "masked_key": mask_secret(key),
                                "badge": "LAN",
                                "url": chat_u,
                                "api_model": mid,
                                "requires_key": False,
                                "is_lan": True,
                                "stream": True,
                                "mode": "online",
                                "installed": True,
                                "configured": True,
                                "ram_note": f"{base.replace('http://', '')} • Discovered",
                                "desc": f"Auto-discovered model from {base}",
                            })
                        with self.lock:
                            self.discovered_models = [
                                d for d in self.discovered_models if d.get("lan_group") != lg
                            ] + new_disc
                        # Also update default preset's model to first discovered model
                        self.config.setdefault("model_overrides", {})[refreshed["id"]] = found[0]
                        self.save_config()
                        ok = True
                        msg = f"Connected! Found {len(found)} model(s) on {base.replace('http://', '')}"
                    else:
                        msg = f"No server at {base.replace('http://', '')} — press [X] to edit IP"
                else:
                    if refreshed.get("requires_key") and not key:
                        msg = f"No {refreshed['provider']} API key — press [X] or edit online_providers.json"
                    else:
                        # Gemini needs Authorization header on /v1beta/openai/models
                        test_url = derive_models_url(refreshed["url"])
                        req = urllib.request.Request(test_url, headers=headers)
                        try:
                            with urllib.request.urlopen(req, timeout=8.0, context=ctx) as r:
                                ok = (200 <= r.status < 300)
                                msg = f"{refreshed['provider']} connected & ready!"
                        except urllib.error.HTTPError as he:
                            if he.code in (401, 403):
                                msg = f"{refreshed['provider']}: Invalid API key (HTTP {he.code})"
                            elif he.code == 404 and refreshed.get("key_group") == "gemini":
                                # Gemini OpenAI compat works on /chat/completions; test tiny request? No, report reachable
                                ok = True
                                msg = f"Gemini endpoint reachable (Key {mask_secret(key)})"
                            else:
                                msg = f"{refreshed['provider']} returned HTTP {he.code}"
            except Exception as exc:
                msg = f"Connection failed: {str(exc)[:54]}"
            finally:
                with self.lock:
                    self.probing = False
                    self.probe_ok = ok
                    self.probe_msg = msg
                    self.probe_done_flag = True

        threading.Thread(target=_worker, daemon=True).start()
