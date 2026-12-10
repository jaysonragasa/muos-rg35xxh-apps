#!/usr/bin/env python3
"""Wi-Fi Scanning, Saved Profile Management & Async muOS Connection Engine."""

import json
import os
import re
import subprocess
import threading
import time

from wifi_core.constants import (
    PROFILES_PATH, APP_PROFILES_PATH, BACKUP_PROFILES_PATH,
    MUOS_NET_CONFIG_DIR, MUOS_NET_SCRIPT,
)


class WiFiEngine:
    def __init__(self):
        self.lock = threading.Lock()
        self.profiles = {}
        self.networks = []
        self.status = {"state": "disconnected", "ssid": "", "ip": "", "signal_dbm": None, "bitrate": ""}
        self.is_scanning = False
        self.connecting_msg = ""
        # Ensure wlan0 is brought up so scanning works whether connected or disconnected
        try:
            subprocess.run(["ip", "link", "set", "dev", "wlan0", "up"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass
        self.load_profiles()
        # Seed initial network list with saved profiles so screen is never blank
        with self.lock:
            for s_ssid, s_prof in self.profiles.items():
                self.networks.append({
                    "ssid": s_ssid,
                    "bssid": "",
                    "signal_dbm": -50.0,
                    "bars": 3,
                    "band": "Saved",
                    "channel": "-",
                    "security": s_prof.get("security", "WPA2"),
                    "is_saved": True,
                    "is_active": False
                })

    def load_profiles(self):
        with self.lock:
            loaded = False
            for p in [PROFILES_PATH, APP_PROFILES_PATH, BACKUP_PROFILES_PATH]:
                if os.path.exists(p):
                    try:
                        with open(p, "r", encoding="utf-8") as f:
                            self.profiles = json.load(f)
                            loaded = True
                            break
                    except Exception:
                        pass
            if not loaded or not self.profiles:
                self.profiles = {}
                try:
                    ssid = open(f"{MUOS_NET_CONFIG_DIR}/ssid").read().strip()
                    pw = open(f"{MUOS_NET_CONFIG_DIR}/pass").read().strip()
                    if ssid:
                        self.profiles[ssid] = {
                            "ssid": ssid,
                            "password": pw,
                            "security": "WPA2/WPA3" if pw else "Open",
                            "saved_at": int(time.time()),
                            "last_connected": int(time.time())
                        }
                        self._save_profiles_locked()
                except Exception:
                    pass

    def _save_profiles_locked(self):
        data = json.dumps(self.profiles, indent=2)
        for p in [PROFILES_PATH, APP_PROFILES_PATH, BACKUP_PROFILES_PATH]:
            try:
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "w", encoding="utf-8") as f:
                    f.write(data)
            except Exception:
                pass

    def save_profile(self, ssid, password, security="WPA2/WPA3"):
        with self.lock:
            self.profiles[ssid] = {
                "ssid": ssid,
                "password": password if password is not None else "",
                "security": security,
                "saved_at": int(time.time()),
                "last_connected": int(time.time())
            }
            self._save_profiles_locked()

    def delete_profile(self, ssid):
        with self.lock:
            if ssid in self.profiles:
                del self.profiles[ssid]
                self._save_profiles_locked()
                return True
            return False

    def get_password(self, ssid):
        with self.lock:
            return self.profiles.get(ssid, {}).get("password", None)

    def is_saved(self, ssid):
        with self.lock:
            return ssid in self.profiles

    def update_status(self):
        st = {"state": "disconnected", "ssid": "", "ip": "", "signal_dbm": None, "bitrate": ""}
        try:
            ip_out = subprocess.check_output(["ip", "-4", "a", "show", "dev", "wlan0"], stderr=subprocess.DEVNULL).decode()
            m = re.search(r"inet ([0-9.]+)/", ip_out)
            if m:
                st["ip"] = m.group(1)
        except Exception:
            pass

        try:
            link_out = subprocess.check_output(["iw", "dev", "wlan0", "link"], stderr=subprocess.DEVNULL).decode()
            if "Connected to" in link_out:
                st["state"] = "connected"
                m_ssid = re.search(r"SSID:\s*(.+)", link_out)
                if m_ssid:
                    st["ssid"] = m_ssid.group(1).strip()
                m_sig = re.search(r"signal:\s*(-?[0-9]+)", link_out)
                if m_sig:
                    st["signal_dbm"] = int(m_sig.group(1))
                m_rate = re.search(r"tx bitrate:\s*(.+)", link_out)
                if m_rate:
                    st["bitrate"] = m_rate.group(1).strip()
        except Exception:
            pass

        with self.lock:
            self.status = st
            active_ssid = st["ssid"] if st["state"] == "connected" else ""
            for n in self.networks:
                n["is_active"] = bool(active_ssid and n["ssid"] == active_ssid)

    def scan_thread_fn(self):
        self.is_scanning = True
        # Ensure wlan0 is UP so the wireless chip can receive beacons
        try:
            subprocess.run(["ip", "link", "set", "dev", "wlan0", "up"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass

        try:
            subprocess.run(["iw", "dev", "wlan0", "scan", "trigger"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2)
            time.sleep(1.5)
        except Exception:
            pass

        try:
            dump_proc = subprocess.run(["iw", "dev", "wlan0", "scan", "dump"], capture_output=True, text=True)
            dump_out = dump_proc.stdout if dump_proc.returncode == 0 else ""
            self.update_status()
            active_ssid = self.status.get("ssid", "") if self.status.get("state") == "connected" else ""

            raw_blocks = dump_out.split("BSS ")
            nets_map = {}

            with self.lock:
                saved_set = set(self.profiles.keys())

            # 1. Add all scanned access points
            for block in raw_blocks:
                if not block.strip():
                    continue
                lines = block.splitlines()
                first = lines[0]
                mac = first.split("(")[0].strip()

                ssid = ""
                dbm = -100
                freq = 0
                sec = "Open"
                is_priv = False

                for l in lines[1:]:
                    ls = l.strip()
                    if ls.startswith("SSID:"):
                        ssid = ls.split("SSID:", 1)[1].strip()
                    elif ls.startswith("signal:"):
                        try:
                            dbm = float(ls.split("signal:", 1)[1].replace("dBm", "").strip())
                        except Exception:
                            pass
                    elif ls.startswith("freq:"):
                        try:
                            freq = int(ls.split("freq:", 1)[1].strip())
                        except Exception:
                            pass
                    elif "RSN:" in ls or "Authentication suites: PSK" in ls:
                        sec = "WPA2/WPA3"
                    elif "WPA:" in ls and sec != "WPA2/WPA3":
                        sec = "WPA"
                    elif "Privacy" in ls:
                        is_priv = True

                if not ssid:
                    continue

                if sec == "Open" and is_priv:
                    sec = "WEP/WPA"

                band = "2.4G" if freq < 2500 else "5G"
                ch = (freq - 2407) // 5 if freq <= 2484 else (14 if freq < 2500 else (freq - 5000) // 5)
                quality = max(0, min(100, int(2 * (dbm + 100))))
                bars = 1
                if quality >= 75: bars = 4
                elif quality >= 50: bars = 3
                elif quality >= 25: bars = 2

                is_active = bool(active_ssid and (ssid == active_ssid) and (self.status.get("state") == "connected"))
                item = {
                    "ssid": ssid,
                    "bssid": mac,
                    "signal_dbm": round(dbm, 1),
                    "bars": bars,
                    "band": band,
                    "channel": ch,
                    "security": sec,
                    "is_saved": ssid in saved_set,
                    "is_active": is_active
                }
                if ssid not in nets_map or item["signal_dbm"] > nets_map[ssid]["signal_dbm"]:
                    nets_map[ssid] = item

            # 2. Merge all saved profiles even if out of range or not yet beaconing
            for s_ssid, s_prof in self.profiles.items():
                if s_ssid not in nets_map:
                    nets_map[s_ssid] = {
                        "ssid": s_ssid,
                        "bssid": "",
                        "signal_dbm": -85.0,
                        "bars": 1,
                        "band": "Saved",
                        "channel": "-",
                        "security": s_prof.get("security", "WPA2/WPA3"),
                        "is_saved": True,
                        "is_active": False
                    }

            res = list(nets_map.values())
            res.sort(key=lambda x: (1 if x["is_active"] else 0, 1 if x["is_saved"] else 0, x["signal_dbm"]), reverse=True)

            with self.lock:
                self.networks = res
        except Exception as e:
            print("Scan error:", e)
        finally:
            self.is_scanning = False

    def trigger_scan(self):
        if not self.is_scanning:
            threading.Thread(target=self.scan_thread_fn, daemon=True).start()

    def connect_async(self, ssid, password=None):
        if password is None:
            password = self.get_password(ssid) or ""

        def worker():
            self.connecting_msg = f"Connecting to {ssid}..."
            try:
                os.makedirs(MUOS_NET_CONFIG_DIR, exist_ok=True)
                with open(f"{MUOS_NET_CONFIG_DIR}/ssid", "w") as f: f.write(ssid + "\n")
                with open(f"{MUOS_NET_CONFIG_DIR}/pass", "w") as f: f.write(password + "\n")
                with open(f"{MUOS_NET_CONFIG_DIR}/scan", "w") as f: f.write("0\n")
                with open(f"{MUOS_NET_CONFIG_DIR}/type", "w") as f: f.write("0\n")

                self.save_profile(ssid, password)
                p = subprocess.run([MUOS_NET_SCRIPT, "connect"], capture_output=True, timeout=35)
                if p.returncode == 0:
                    self.connecting_msg = "Connected!"
                else:
                    self.connecting_msg = "Connection failed!"
            except Exception as e:
                self.connecting_msg = "Error connecting"
            finally:
                time.sleep(2)
                self.connecting_msg = ""
                self.update_status()
                self.trigger_scan()

        threading.Thread(target=worker, daemon=True).start()

    def disconnect_async(self):
        def worker():
            self.connecting_msg = "Disconnecting..."
            try:
                subprocess.run([MUOS_NET_SCRIPT, "disconnect"], capture_output=True, timeout=10)
                # Immediately bring wlan0 back UP so scanning and re-connecting work seamlessly!
                subprocess.run(["ip", "link", "set", "dev", "wlan0", "up"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.connecting_msg = "Disconnected"
            except Exception:
                pass
            finally:
                time.sleep(1.0)
                self.connecting_msg = ""
                self.update_status()
                self.trigger_scan()

        threading.Thread(target=worker, daemon=True).start()

