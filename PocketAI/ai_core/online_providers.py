#!/usr/bin/env python3
"""Online Cloud & Home-LAN Model Provider Manager (with Auto-Scan for Ollama & LM Studio)."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
import socket
import ssl
import threading
import urllib.error
import urllib.request

from ai_core.constants import ONLINE_CONFIG_PATH, ONLINE_MODEL_PRESETS


def _detect_lan_info() -> tuple[str, str]:
    """Return (my_ip, subnet_prefix) e.g. ('192.168.1.57', '192.168.1.')."""
    s = None
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.2)
        s.connect(("1.1.1.1", 80))
        ip = s.getsockname()[0]
        parts = ip.split(".")
        if len(parts) == 4 and not ip.startswith("127."):
            return ip, f"{parts[0]}.{parts[1]}.{parts[2]}."
    except Exception:
        pass
    finally:
        if s is not None:
            try:
                s.close()
            except Exception:
                pass
    return "", "192.168.1."


def _scan_lan_port(prefix: str, port: int, skip_ip: str = "", timeout: float = 0.22) -> list[str]:
    """Fast parallel TCP /24 scan (<0.7s) to auto-discover Ollama (:11434) or LM Studio (:1234)."""
    if not prefix:
        return []
    hosts = [f"{prefix}{i}" for i in range(1, 255) if f"{prefix}{i}" != skip_ip]

    def _check(ip: str) -> str | None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        try:
            if sock.connect_ex((ip, port)) == 0:
                return ip
        except Exception:
            pass
        finally:
            try:
                sock.close()
            except Exception:
                pass
        return None

    found: list[str] = []
    with ThreadPoolExecutor(max_workers=48) as ex:
        for res in ex.map(_check, hosts):
            if res:
                found.append(res)
    return found


def normalize_chat_url(base_or_full: str) -> str:
    """Turn a base host/URL like 'http://192.168.1.56:11434' into '.../v1/chat/completions'."""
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
    Manages persistent cloud API keys, auto-discovered Home PC Ollama/LM Studio LAN
    models, custom OpenAI endpoints, and non-blocking live endpoint testing.
    """

    def __init__(self):
        self.lock = threading.Lock()
        self.my_ip, self.lan_prefix = _detect_lan_info()
        self.config = self._default_config()
        self.discovered_models: list[dict] = []

        self.probing = False
        self.probe_msg = ""
        self.probe_ok = False
        self.probe_done_flag = False
        self._auto_scanned = False

        self.load_config()

    def _default_config(self) -> dict:
        return {
            "_note": (
                "Ollama & LM Studio on your PC are auto-discovered on Wi-Fi with zero API key! "
                "For cloud APIs (Gemini, Groq, OpenRouter, DeepSeek, OpenAI), paste keys below."
            ),
            "provider_keys": {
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
            "discovered_lan": [],
        }

    def load_config(self):
        cfg = self._default_config()
        if os.path.isfile(ONLINE_CONFIG_PATH):
            try:
                with open(ONLINE_CONFIG_PATH, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                if isinstance(raw, dict):
                    if isinstance(raw.get("provider_keys"), dict):
                        for k, v in raw["provider_keys"].items():
                            if k in cfg["provider_keys"] or (v or "").strip():
                                cfg["provider_keys"][str(k)] = str(v or "").strip()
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
                    if isinstance(raw.get("discovered_lan"), list):
                        cfg["discovered_lan"] = [
                            m for m in raw["discovered_lan"] if isinstance(m, dict)
                        ]
                        with self.lock:
                            self.discovered_models = list(cfg["discovered_lan"])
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
        """Return discovered PC LAN models first, then presets + custom JSON models."""
        items: list[dict] = []
        overrides = self.config.get("model_overrides", {})

        # 1. Put live auto-discovered Home PC Ollama / LM Studio models right at the top!
        with self.lock:
            disc = list(self.discovered_models)
        for dm in disc:
            items.append(dict(dm))

        # 2. Built-in LAN & Cloud presets
        for preset in ONLINE_MODEL_PRESETS:
            ent = dict(preset)
            ent["mode"] = "online"
            ent["installed"] = True

            lg = ent.get("lan_group") or ""
            if lg:
                base = self.config.get("lan_hosts", {}).get(lg, "")
                if base:
                    ent["lan_base"] = base.rstrip("/")
                    ent["url"] = normalize_chat_url(base)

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
                k_note = f"Key {ent['masked_key']}" if key else ("No key needed" if not ent["requires_key"] else "Free key / BYOK")
                ent["ram_note"] = f"{ent['api_model']} • {k_note}"
            items.append(ent)

        # 3. User-defined custom_models from online_providers.json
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

    def _query_lan_models(self, base: str, is_ollama: bool, headers: dict) -> list[str]:
        """Query /v1/models (and /api/tags for Ollama) on a LAN host."""
        found: list[str] = []
        try:
            req = urllib.request.Request(f"{base}/v1/models", headers=headers)
            with urllib.request.urlopen(req, timeout=2.5) as r:
                data = json.loads(r.read().decode("utf-8", "ignore"))
                for ent in data.get("data", []):
                    mid = ent.get("id")
                    if mid:
                        found.append(str(mid))
        except Exception:
            pass
        if not found and is_ollama:
            try:
                req = urllib.request.Request(f"{base}/api/tags", headers=headers)
                with urllib.request.urlopen(req, timeout=2.5) as r:
                    data = json.loads(r.read().decode("utf-8", "ignore"))
                    for ent in data.get("models", []):
                        mid = ent.get("name")
                        if mid:
                            found.append(str(mid))
            except Exception:
                pass
        return found

    def _register_lan_models(self, lg: str, prov: str, base: str, found: list[str], key: str = ""):
        chat_u = normalize_chat_url(base)
        host_short = base.replace("http://", "").replace("https://", "")

        # Prefer mid/large chat models (e.g. 7B-14B) ahead of ultra-tiny <2B models for better memory
        def _rank_model(mid: str) -> tuple[int, str]:
            lo = mid.lower()
            if any(k in lo for k in ("embed", "bge", "nomic")):
                return (9, lo)
            if any(k in lo for k in (":7b", ":8b", ":9b", ":12b", ":14b")):
                return (0, lo)
            if any(k in lo for k in (":20b", ":24b", ":27b", ":30b", ":32b", ":70b")):
                return (1, lo)
            if any(k in lo for k in (":3b", ":4b")):
                return (2, lo)
            if any(k in lo for k in (":0.5b", ":0.6b", ":0.8b", ":1b", ":1.5b")):
                return (4, lo)
            return (3, lo)

        ordered = sorted(found, key=_rank_model)
        new_disc = []
        for mid in ordered[:10]:
            new_disc.append({
                "id": f"online::disc::{lg}::{mid}",
                "name": f"{mid[:26]} ({prov.split()[0]})",
                "provider": prov,
                "key_group": "",
                "lan_group": lg,
                "lan_base": base,
                "api_key": key,
                "masked_key": mask_secret(key),
                "badge": "PC FREE",
                "url": chat_u,
                "api_model": mid,
                "requires_key": False,
                "is_lan": True,
                "stream": True,
                "mode": "online",
                "installed": True,
                "configured": True,
                "ram_note": f"{host_short} • Zero key / Zero limit",
                "desc": f"Auto-discovered on Home PC ({host_short})",
            })
        with self.lock:
            self.discovered_models = [
                d for d in self.discovered_models if d.get("lan_group") != lg
            ] + new_disc
            self.config["discovered_lan"] = list(self.discovered_models)
        if lg in ("ollama", "lmstudio"):
            self.config.setdefault("lan_hosts", {})[lg] = base
            preset_id = f"online::{lg}-lan"
            if found:
                self.config.setdefault("model_overrides", {})[preset_id] = found[0]
            self.save_config()

    def auto_discover_lan_async(self, force: bool = False):
        """Background Wi-Fi LAN scan for Ollama (:11434) and LM Studio (:1234) on user's PC."""
        if self._auto_scanned and not force:
            return
        with self.lock:
            if self.probing:
                return
            self._auto_scanned = True
            self.probing = True
            self.probe_msg = f"Scanning Wi-Fi ({self.lan_prefix}*) for PC Ollama / LM Studio..."
            self.probe_ok = False
            self.probe_done_flag = False

        def _worker():
            headers = {"User-Agent": "Mozilla/5.0 PocketAI/1.1"}
            total_found = 0
            found_hosts: list[str] = []
            try:
                self.my_ip, self.lan_prefix = _detect_lan_info()
                for lg, prov, port in (
                    ("ollama", "Ollama LAN", 11434),
                    ("lmstudio", "LM Studio LAN", 1234),
                ):
                    # 1. Check saved host first (instant!)
                    saved = (self.config.get("lan_hosts", {}).get(lg) or "").strip().rstrip("/")
                    cands: list[str] = []
                    if saved:
                        cands.append(saved)
                    # 2. Try saved host first; if no models found, scan the /24 subnet!
                    matched = False
                    for base in cands:
                        mods = self._query_lan_models(base, lg == "ollama", headers)
                        if mods:
                            self._register_lan_models(lg, prov, base, mods)
                            total_found += len(mods)
                            found_hosts.append(f"{prov.split()[0]}@{base.replace('http://', '')}")
                            matched = True
                            break
                    if not matched and self.lan_prefix:
                        ips = _scan_lan_port(self.lan_prefix, port, skip_ip=self.my_ip)
                        for ip in ips:
                            base = f"http://{ip}:{port}"
                            mods = self._query_lan_models(base, lg == "ollama", headers)
                            if mods:
                                self._register_lan_models(lg, prov, base, mods)
                                total_found += len(mods)
                                found_hosts.append(f"{prov.split()[0]}@{ip}:{port}")
                                break

                with self.lock:
                    if total_found > 0:
                        self.probe_ok = True
                        self.probe_msg = f"Found {total_found} FREE PC model(s) on {', '.join(found_hosts)}!"
                    else:
                        self.probe_ok = False
                        self.probe_msg = "No PC Ollama/LM Studio found on Wi-Fi • [X] Set IP/Key • [SEL] Rescan"
            except Exception as exc:
                with self.lock:
                    self.probe_ok = False
                    self.probe_msg = f"LAN scan error: {str(exc)[:54]}"
            finally:
                with self.lock:
                    self.probing = False
                    self.probe_done_flag = True

        threading.Thread(target=_worker, daemon=True).start()

    def probe_async(self, item: dict):
        """Reload online_providers.json and test cloud key OR scan Wi-Fi for PC LAN servers."""
        self.load_config()
        refreshed = next((m for m in self.list_models() if m["id"] == item["id"]), item)

        # For LAN items, run full auto-discover scan (checks saved IP first, then subnet!)
        if refreshed.get("is_lan"):
            self.auto_discover_lan_async(force=True)
            return

        with self.lock:
            if self.probing:
                return
            self.probing = True
            self.probe_msg = f"Testing {refreshed['provider']}..."
            self.probe_ok = False
            self.probe_done_flag = False

        def _worker():
            ok = False
            msg = ""
            try:
                ctx = ssl.create_default_context()
                headers = {"User-Agent": "Mozilla/5.0 PocketAI/1.1"}
                key = refreshed.get("api_key") or ""
                if key:
                    headers["Authorization"] = f"Bearer {key}"

                if refreshed.get("requires_key") and not key:
                    msg = f"No {refreshed['provider']} API key — press [X] or edit online_providers.json"
                else:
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
