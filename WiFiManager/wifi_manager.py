#!/usr/bin/env python3
"""
Wi-Fi Manager Backend for muOS (Anbernic Handhelds)
Provides scanning, persistent credential storage, connection status,
and integration with muOS native network scripts.
"""

import os
import sys
import time
import json
import subprocess
import threading
import re

PROFILES_PATH = "/mnt/mmc/MUOS/config/wifi_profiles.json"
BACKUP_PROFILES_PATH = "/opt/muos/config/network/saved_profiles.json"
MUOS_NET_CONFIG_DIR = "/opt/muos/config/network"
MUOS_NET_SCRIPT = "/opt/muos/script/system/network.sh"

class WiFiManager:
    def __init__(self):
        self.lock = threading.Lock()
        self.profiles = {}
        self.is_scanning = False
        self.last_scan_results = []
        self.last_scan_time = 0
        self.connecting_ssid = None
        self.connect_status = "idle" # idle, connecting, success, failed
        self.connect_error = ""
        self._ensure_config_dir()
        self.load_profiles()

    def _ensure_config_dir(self):
        try:
            os.makedirs(os.path.dirname(PROFILES_PATH), exist_ok=True)
            os.makedirs(os.path.dirname(BACKUP_PROFILES_PATH), exist_ok=True)
        except Exception as e:
            print(f"[WiFiManager] Error creating dirs: {e}", file=sys.stderr)

    def load_profiles(self):
        """Load profiles from persistent storage or seed from current muOS config."""
        with self.lock:
            # 1. Try reading from main persistent storage on SD card
            loaded = False
            for p in [PROFILES_PATH, BACKUP_PROFILES_PATH]:
                if os.path.exists(p):
                    try:
                        with open(p, "r", encoding="utf-8") as f:
                            self.profiles = json.load(f)
                            loaded = True
                            break
                    except Exception as e:
                        print(f"[WiFiManager] Failed to read {p}: {e}", file=sys.stderr)

            # 2. If no profiles exist yet, seed from current muOS config
            if not loaded or not self.profiles:
                self.profiles = {}
                current_ssid = self._read_file(f"{MUOS_NET_CONFIG_DIR}/ssid").strip()
                current_pass = self._read_file(f"{MUOS_NET_CONFIG_DIR}/pass").strip()
                if current_ssid:
                    self.profiles[current_ssid] = {
                        "ssid": current_ssid,
                        "password": current_pass,
                        "security": "WPA2/WPA3" if len(current_pass) > 0 else "Open",
                        "saved_at": int(time.time()),
                        "last_connected": int(time.time()),
                        "auto_connect": True
                    }
                    self._save_profiles_locked()

    def _save_profiles_locked(self):
        """Save profiles to both primary and backup paths."""
        data = json.dumps(self.profiles, indent=2)
        for p in [PROFILES_PATH, BACKUP_PROFILES_PATH]:
            try:
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "w", encoding="utf-8") as f:
                    f.write(data)
            except Exception as e:
                print(f"[WiFiManager] Error saving {p}: {e}", file=sys.stderr)

    def get_profiles(self):
        with self.lock:
            # Return list of profiles with masked passwords for security if needed,
            # or full info
            res = {}
            for ssid, info in self.profiles.items():
                res[ssid] = {
                    "ssid": ssid,
                    "has_password": bool(info.get("password")),
                    "security": info.get("security", "WPA2"),
                    "saved_at": info.get("saved_at", 0),
                    "last_connected": info.get("last_connected", 0),
                    "auto_connect": info.get("auto_connect", True)
                }
            return res

    def save_profile(self, ssid, password, security="WPA2/WPA3", auto_connect=True):
        if not ssid:
            return False
        with self.lock:
            self.profiles[ssid] = {
                "ssid": ssid,
                "password": password if password is not None else "",
                "security": security,
                "saved_at": int(time.time()),
                "last_connected": int(time.time()),
                "auto_connect": auto_connect
            }
            self._save_profiles_locked()
            return True

    def delete_profile(self, ssid):
        with self.lock:
            if ssid in self.profiles:
                del self.profiles[ssid]
                self._save_profiles_locked()
                return True
            return False

    def get_profile_password(self, ssid):
        with self.lock:
            if ssid in self.profiles:
                return self.profiles[ssid].get("password", "")
            return None

    def _read_file(self, path):
        try:
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    return f.read().strip()
        except Exception:
            pass
        return ""

    def _write_file(self, path, content):
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(str(content).strip() + "\n")
            return True
        except Exception as e:
            print(f"[WiFiManager] Error writing {path}: {e}", file=sys.stderr)
            return False

    def get_status(self):
        """Get live Wi-Fi link and IP information."""
        status = {
            "interface": "wlan0",
            "state": "disconnected",
            "ssid": "",
            "bssid": "",
            "ip": "",
            "signal_dbm": None,
            "signal_percent": 0,
            "freq": "",
            "bitrate": "",
            "connecting_ssid": self.connecting_ssid,
            "connect_status": self.connect_status,
            "connect_error": self.connect_error
        }

        # 1. Check IP address
        try:
            ip_out = subprocess.check_output(["ip", "-4", "a", "show", "dev", "wlan0"], stderr=subprocess.DEVNULL).decode()
            m = re.search(r"inet ([0-9.]+)/", ip_out)
            if m:
                status["ip"] = m.group(1)
        except Exception:
            pass

        # 2. Check link status
        try:
            link_out = subprocess.check_output(["iw", "dev", "wlan0", "link"], stderr=subprocess.DEVNULL).decode()
            if "Connected to" in link_out:
                status["state"] = "connected"
                m_bssid = re.search(r"Connected to ([0-9a-f:]{17})", link_out)
                if m_bssid:
                    status["bssid"] = m_bssid.group(1)
                m_ssid = re.search(r"SSID:\s*(.+)", link_out)
                if m_ssid:
                    status["ssid"] = m_ssid.group(1).strip()
                m_freq = re.search(r"freq:\s*([0-9]+)", link_out)
                if m_freq:
                    status["freq"] = m_freq.group(1).strip()
                m_sig = re.search(r"signal:\s*(-?[0-9]+)", link_out)
                if m_sig:
                    dbm = int(m_sig.group(1))
                    status["signal_dbm"] = dbm
                    # Convert dBm to percentage (-100 dBm = 0%, -30 dBm = 100%)
                    status["signal_percent"] = max(0, min(100, int(2 * (dbm + 100))))
                m_rate = re.search(r"tx bitrate:\s*(.+)", link_out)
                if m_rate:
                    status["bitrate"] = m_rate.group(1).strip()
        except Exception:
            pass

        if self.connect_status == "connecting":
            status["state"] = "connecting"

        return status

    def scan(self, force_refresh=True):
        """Trigger scan and return structured list of detected networks."""
        if self.is_scanning:
            return self.last_scan_results

        self.is_scanning = True
        try:
            # Ensure wlan0 is brought up so scanning works even when disconnected
            try:
                subprocess.run(["ip", "link", "set", "dev", "wlan0", "up"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:
                pass

            # 1. Trigger fresh scan in hardware
            if force_refresh:
                try:
                    subprocess.run(["iw", "dev", "wlan0", "scan", "trigger"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2)
                    time.sleep(1.5) # Wait for hardware scan to complete
                except Exception:
                    pass

            # 2. Dump scan cache from kernel
            dump_proc = subprocess.run(["iw", "dev", "wlan0", "scan", "dump"], capture_output=True, text=True)
            dump_out = dump_proc.stdout if dump_proc.returncode == 0 else ""

            current_status = self.get_status()
            active_ssid = current_status.get("ssid", "")

            # 3. Parse BSS entries
            raw_blocks = dump_out.split("BSS ")
            networks_by_ssid = {}

            with self.lock:
                saved_ssids = set(self.profiles.keys())

            for block in raw_blocks:
                if not block.strip():
                    continue
                lines = block.splitlines()
                first_line = lines[0]
                mac = first_line.split("(")[0].strip()
                is_associated = "-- associated" in first_line

                ssid = ""
                signal_dbm = -100
                freq = 0
                security = "Open"
                is_privacy = False
                wps = False

                for line in lines[1:]:
                    line_s = line.strip()
                    if line_s.startswith("SSID:"):
                        ssid = line_s.split("SSID:", 1)[1].strip()
                    elif line_s.startswith("signal:"):
                        try:
                            val_str = line_s.split("signal:", 1)[1].replace("dBm", "").strip()
                            signal_dbm = float(val_str)
                        except Exception:
                            pass
                    elif line_s.startswith("freq:"):
                        try:
                            freq = int(line_s.split("freq:", 1)[1].strip())
                        except Exception:
                            pass
                    elif "RSN:" in line_s or "Authentication suites: PSK" in line_s:
                        security = "WPA2/WPA3"
                    elif "WPA:" in line_s and security != "WPA2/WPA3":
                        security = "WPA"
                    elif "Privacy" in line_s:
                        is_privacy = True
                    elif "WPS:" in line_s:
                        wps = True

                if not ssid:
                    continue # Ignore hidden networks without SSID for now

                if security == "Open" and is_privacy:
                    security = "WEP/WPA"

                # Calculate Channel & Band
                band = "2.4 GHz"
                channel = 1
                if freq < 2500:
                    band = "2.4 GHz"
                    channel = (freq - 2407) // 5 if freq <= 2484 else 14
                elif freq > 4900:
                    band = "5 GHz"
                    channel = (freq - 5000) // 5

                # Calculate Signal Quality % & Bars (1-4)
                quality = max(0, min(100, int(2 * (signal_dbm + 100))))
                bars = 1
                if quality >= 75:
                    bars = 4
                elif quality >= 50:
                    bars = 3
                elif quality >= 25:
                    bars = 2

                is_saved = ssid in saved_ssids
                is_active = bool(active_ssid and (ssid == active_ssid) and (current_status.get("state") == "connected"))

                item = {
                    "ssid": ssid,
                    "bssid": mac,
                    "signal_dbm": round(signal_dbm, 1),
                    "signal_percent": quality,
                    "bars": bars,
                    "freq": freq,
                    "channel": channel,
                    "band": band,
                    "security": security,
                    "is_saved": is_saved,
                    "is_active": is_active,
                    "wps": wps
                }

                # Deduplicate: keep the strongest signal if multiple APs have same SSID
                if ssid not in networks_by_ssid or item["signal_dbm"] > networks_by_ssid[ssid]["signal_dbm"]:
                    networks_by_ssid[ssid] = item

            # Merge all saved profiles even if out of range so they are always selectable
            for s_ssid, s_info in self.profiles.items():
                if s_ssid not in networks_by_ssid:
                    networks_by_ssid[s_ssid] = {
                        "ssid": s_ssid,
                        "bssid": "",
                        "signal_dbm": -85.0,
                        "signal_percent": 15,
                        "bars": 1,
                        "freq": 2412,
                        "channel": "-",
                        "band": "Saved",
                        "security": s_info.get("security", "WPA2"),
                        "is_saved": True,
                        "is_active": False,
                        "wps": False
                    }

            # Sort: Active first, then Saved, then strongest signal
            sorted_nets = list(networks_by_ssid.values())
            sorted_nets.sort(
                key=lambda x: (
                    1 if x["is_active"] else 0,
                    1 if x["is_saved"] else 0,
                    x["signal_dbm"]
                ),
                reverse=True
            )

            self.last_scan_results = sorted_nets
            self.last_scan_time = time.time()
            return sorted_nets
        finally:
            self.is_scanning = False

    def connect(self, ssid, password=None, auto_save=True):
        """Connect to a Wi-Fi network using muOS network scripts."""
        if not ssid:
            return {"success": False, "error": "SSID cannot be empty"}

        # If no password provided, check saved profiles
        if password is None:
            password = self.get_profile_password(ssid)
            if password is None:
                return {"success": False, "error": "No password found for this network"}

        # Start asynchronous connection worker
        def worker():
            self.connecting_ssid = ssid
            self.connect_status = "connecting"
            self.connect_error = ""

            try:
                # 1. Update muOS network config files
                self._write_file(f"{MUOS_NET_CONFIG_DIR}/ssid", ssid)
                self._write_file(f"{MUOS_NET_CONFIG_DIR}/pass", password)
                self._write_file(f"{MUOS_NET_CONFIG_DIR}/scan", "0")
                self._write_file(f"{MUOS_NET_CONFIG_DIR}/type", "0") # DHCP

                # 2. Save to persistent profiles if requested
                if auto_save:
                    # Detect security type from scan cache if available
                    sec = "WPA2/WPA3"
                    for net in self.last_scan_results:
                        if net["ssid"] == ssid:
                            sec = net["security"]
                            break
                    self.save_profile(ssid, password, security=sec)

                # 3. Invoke muOS network script connect
                print(f"[WiFiManager] Calling {MUOS_NET_SCRIPT} connect for '{ssid}'...")
                proc = subprocess.run([MUOS_NET_SCRIPT, "connect"], capture_output=True, text=True, timeout=35)

                if proc.returncode == 0:
                    self.connect_status = "success"
                    # Update last_connected timestamp
                    with self.lock:
                        if ssid in self.profiles:
                            self.profiles[ssid]["last_connected"] = int(time.time())
                            self._save_profiles_locked()
                    print(f"[WiFiManager] Connected successfully to '{ssid}'")
                else:
                    self.connect_status = "failed"
                    self.connect_error = "Connection failed. Please check password or signal."
                    print(f"[WiFiManager] Connection failed: {proc.stderr}")

            except subprocess.TimeoutExpired:
                self.connect_status = "failed"
                self.connect_error = "Connection attempt timed out"
            except Exception as e:
                self.connect_status = "failed"
                self.connect_error = str(e)
            finally:
                time.sleep(3)
                if self.connect_status in ("success", "failed"):
                    self.connecting_ssid = None
                    self.connect_status = "idle"

        t = threading.Thread(target=worker, daemon=True)
        t.start()
        return {"success": True, "message": f"Connecting to {ssid}..."}

    def disconnect(self):
        """Disconnect active Wi-Fi connection."""
        try:
            subprocess.run([MUOS_NET_SCRIPT, "disconnect"], capture_output=True, timeout=10)
            # Bring wlan0 UP immediately so scan and reconnecting work without delay!
            subprocess.run(["ip", "link", "set", "dev", "wlan0", "up"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return {"success": True, "message": "Disconnected"}
        except Exception as e:
            return {"success": False, "error": str(e)}

if __name__ == "__main__":
    mgr = WiFiManager()
    print("Saved profiles:", mgr.get_profiles())
    print("\nScanning networks...")
    nets = mgr.scan()
    print(f"Found {len(nets)} networks:")
    for n in nets:
        active = " [*ACTIVE*]" if n["is_active"] else ""
        saved = " [SAVED]" if n["is_saved"] else ""
        print(f"  {n['ssid']:<24} {n['signal_dbm']} dBm ({n['bars']} bars) {n['band']} Ch:{n['channel']:<2} {n['security']}{saved}{active}")
    print("\nCurrent Status:", mgr.get_status())
