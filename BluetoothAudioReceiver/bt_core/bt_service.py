#!/usr/bin/env python3
"""Bluetooth A2DP Sink hardware service, BlueZ daemon manager, and Just-Works Pairing Agent."""

import os
import pty
import re
import select
import subprocess
import threading
import time

from bt_core.constants import (
    A2DP_SINK_UUID,
    BT_DAEMON_BIN,
    BT_HCI_BIN,
    BT_MAIN_CONF,
    BT_UART_DEV,
)

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07|\r")
MAC_RE = re.compile(r"([0-9A-F]{2}(?::[0-9A-F]{2}){5})")


def _run(cmd, timeout=5.0) -> tuple[int, str]:
    try:
        p = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout,
            text=True,
            errors="ignore",
        )
        return p.returncode, p.stdout or ""
    except Exception as exc:
        return 1, str(exc)


class BluetoothService:
    """Manages RTL8821CS hci0 bring-up, bluetoothd, A2DP Sink readiness, and auto-accept pairing."""

    def __init__(self, alias: str = "Anbernic Speaker"):
        self.lock = threading.Lock()
        self.running = True
        self.alias = alias

        # Live status fields
        self.phase = "starting"  # starting | ready | connected | error
        self.step_msg = "Initializing Bluetooth radio..."
        self.error_msg = ""
        self.adapter_mac = ""
        self.powered = False
        self.discoverable = False
        self.pairable = False
        self.a2dp_sink_ready = False
        self.paired_devices: list[dict] = []
        self.connected_mac = ""
        self.connected_name = ""
        self.events: list[tuple[float, str]] = []
        self.last_toast = ""
        self.last_toast_ts = 0.0

        self._agent_proc: subprocess.Popen | None = None
        self._agent_master_fd: int | None = None
        self._agent_lock = threading.Lock()
        self._init_thread: threading.Thread | None = None
        self._poll_thread: threading.Thread | None = None

    def start(self):
        self._init_thread = threading.Thread(target=self._bootstrap, daemon=True)
        self._init_thread.start()

    def _log_event(self, msg: str, toast: bool = False):
        now = time.time()
        with self.lock:
            self.events.append((now, msg))
            if len(self.events) > 20:
                self.events = self.events[-20:]
            if toast:
                self.last_toast = msg
                self.last_toast_ts = now

    def _set_step(self, msg: str, phase: str | None = None):
        with self.lock:
            self.step_msg = msg
            if phase:
                self.phase = phase

    def _write_main_conf(self, alias: str):
        conf = (
            "[General]\n"
            f"Name = {alias}\n"
            "Class = 0x240414\n"
            "DiscoverableTimeout = 0\n"
            "PairableTimeout = 0\n"
            "JustWorksRepairing = always\n"
            "AutoEnable = true\n"
            "\n"
            "[Policy]\n"
            "AutoEnable = true\n"
        )
        try:
            os.makedirs(os.path.dirname(BT_MAIN_CONF), exist_ok=True)
            with open(BT_MAIN_CONF, "w", encoding="utf-8") as f:
                f.write(conf)
        except OSError:
            pass

    def _ensure_hci0(self) -> bool:
        self._set_step("Checking RTL8821CS Bluetooth chip...")
        rc, out = _run(["hciconfig", "hci0"], timeout=3.0)
        if rc == 0 and "BD Address:" in out:
            self._log_event("hci0 already online")
            return True

        _run(["rfkill", "unblock", "bluetooth"], timeout=3.0)
        self._set_step("Uploading RTL8821CS Bluetooth firmware...")
        if not os.path.exists(BT_HCI_BIN) or not os.path.exists(BT_UART_DEV):
            with self.lock:
                self.phase = "error"
                self.error_msg = "RTL8821CS Bluetooth UART or rtk_hciattach missing"
            return False

        try:
            # Start rtk_hciattach detached so it stays alive cleanly
            subprocess.Popen(
                [BT_HCI_BIN, "-n", "-s", "115200", BT_UART_DEV, "rtk_h5"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except Exception as exc:
            with self.lock:
                self.phase = "error"
                self.error_msg = f"Failed to start rtk_hciattach: {exc}"
            return False

        for _ in range(16):
            if not self.running:
                return False
            time.sleep(0.5)
            rc, out = _run(["hciconfig", "hci0"], timeout=2.0)
            if rc == 0 and "BD Address:" in out:
                self._log_event("RTL8821CS hci0 initialized")
                return True

        with self.lock:
            self.phase = "error"
            self.error_msg = "Timed out waiting for hci0"
        return False

    def _ensure_bluetoothd(self) -> bool:
        self._set_step("Starting BlueZ daemon...")
        self._write_main_conf(self.alias)
        rc, _ = _run(["pgrep", "-x", "bluetoothd"], timeout=2.0)
        if rc != 0:
            os.makedirs("/var/lib/bluetooth", exist_ok=True)
            try:
                subprocess.Popen(
                    [BT_DAEMON_BIN, "--experimental"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
            except Exception as exc:
                with self.lock:
                    self.phase = "error"
                    self.error_msg = f"Failed to start bluetoothd: {exc}"
                return False

        for _ in range(14):
            if not self.running:
                return False
            time.sleep(0.4)
            rc, out = _run(["bluetoothctl", "show"], timeout=3.0)
            if rc == 0 and "Controller " in out:
                self._log_event("BlueZ daemon ready")
                return True

        with self.lock:
            self.phase = "error"
            self.error_msg = "BlueZ controller did not appear on D-Bus"
        return False

    def _stop_agent_proc(self):
        with self._agent_lock:
            proc = self._agent_proc
            mfd = self._agent_master_fd
            self._agent_proc = None
            self._agent_master_fd = None
        if proc:
            try:
                proc.terminate()
                proc.wait(timeout=1.0)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        if mfd is not None:
            try:
                os.close(mfd)
            except OSError:
                pass

    def _start_pairing_agent(self):
        """Run a persistent PTY bluetoothctl NoInputNoOutput agent that auto-accepts phones."""
        self._set_step("Enabling A2DP Speaker & Pairing Agent...")
        self._stop_agent_proc()
        # Clear any orphaned bluetoothctl instances holding an old DisplayYesNo agent
        _run(["pkill", "-9", "-x", "bluetoothctl"], timeout=2.0)

        try:
            master_fd, slave_fd = pty.openpty()
            proc = subprocess.Popen(
                ["bluetoothctl"],
                stdin=slave_fd,
                stdout=slave_fd,
                stderr=slave_fd,
                close_fds=True,
            )
            os.close(slave_fd)
            with self._agent_lock:
                self._agent_proc = proc
                self._agent_master_fd = master_fd
        except Exception as exc:
            self._log_event(f"Agent start error: {exc}")
            return

        threading.Thread(target=self._agent_reader_loop, args=(proc, master_fd), daemon=True).start()

        # Wait briefly for bluetoothctl's initial startup auto-agent registration, then replace it!
        time.sleep(0.65)
        init_cmds = [
            "agent off",
            "agent NoInputNoOutput",
            "default-agent",
            "power on",
            f"system-alias {self.alias}",
            "pairable on",
            "discoverable-timeout 0",
            "discoverable on",
        ]
        for c in init_cmds:
            self._send_agent_cmd(c)
            time.sleep(0.22)

        # Reinforce Audio/Loudspeaker CoD if adapter allows
        _run(["hciconfig", "hci0", "class", "0x240414"], timeout=2.0)

    def _send_agent_cmd(self, cmd: str):
        with self._agent_lock:
            proc = self._agent_proc
            mfd = self._agent_master_fd
            if proc and proc.poll() is None and mfd is not None:
                try:
                    os.write(mfd, (cmd + "\n").encode("utf-8"))
                except OSError:
                    pass

    def _handle_agent_text(self, text: str, last_yes_ts: float) -> float:
        low = text.lower()
        now = time.time()
        # Auto-confirm any pairing / passkey / service authorization prompts (even without trailing newline!)
        if (
            "(yes/no)" in low
            or "confirm passkey" in low
            or "authorize service" in low
            or "request confirmation" in low
            or "accept pairing" in low
        ):
            if now - last_yes_ts > 0.30:
                self._send_agent_cmd("yes")
                self._log_event("Auto-accepted pairing & audio!", toast=True)
                return now
        elif "paired: yes" in low:
            m = MAC_RE.search(text)
            if m:
                self._send_agent_cmd(f"trust {m.group(1)}")
            self._log_event("Phone paired & trusted!", toast=True)
        elif "connected: yes" in low:
            m = MAC_RE.search(text)
            if m:
                self._send_agent_cmd(f"trust {m.group(1)}")
            self._log_event("Phone connected!", toast=True)
        elif "connected: no" in low:
            self._log_event("Phone disconnected", toast=True)
        return last_yes_ts

    def _agent_reader_loop(self, proc: subprocess.Popen, master_fd: int):
        buf = ""
        last_yes_ts = 0.0
        while self.running and proc.poll() is None:
            try:
                ready, _, _ = select.select([master_fd], [], [], 0.15)
            except Exception:
                break
            if not ready:
                continue
            try:
                raw = os.read(master_fd, 4096)
            except OSError:
                break
            if not raw:
                break
            chunk = ANSI_RE.sub("", raw.decode("utf-8", "ignore"))
            buf += chunk

            while "\n" in buf:
                line, buf = buf.split("\n", 1)
                line = line.strip()
                if line:
                    last_yes_ts = self._handle_agent_text(line, last_yes_ts)

            # Critical: inspect unterminated tail buffer immediately for prompts like
            # "[agent] Confirm passkey 123456 (yes/no):" or "[agent] Authorize service ... (yes/no):"
            tail = buf.strip()
            if tail:
                new_ts = self._handle_agent_text(tail, last_yes_ts)
                if new_ts != last_yes_ts:
                    last_yes_ts = new_ts
                    buf = ""
            if len(buf) > 2048:
                buf = buf[-512:]

    def _bootstrap(self):
        if not self._ensure_hci0():
            return
        if not self._ensure_bluetoothd():
            return
        self._start_pairing_agent()
        time.sleep(0.5)
        self._refresh_state()
        with self.lock:
            if self.phase != "error":
                self.phase = "connected" if self.connected_mac else "ready"
                self.step_msg = (
                    f"Connected to {self.connected_name}"
                    if self.connected_mac
                    else f"Ready — Pair with '{self.alias}'"
                )
        self._log_event(f"Speaker ready as '{self.alias}'", toast=True)

        self._poll_thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._poll_thread.start()

    def _poll_loop(self):
        while self.running:
            self._refresh_state()
            # If the agent died unexpectedly, restart it
            if self._agent_proc and self._agent_proc.poll() is not None and self.running:
                self._start_pairing_agent()
            for _ in range(15):
                if not self.running:
                    return
                time.sleep(0.1)

    def _refresh_state(self):
        rc, out = _run(["bluetoothctl", "show"], timeout=3.0)
        if rc != 0 or "Controller " not in out:
            return

        mac = ""
        alias = self.alias
        powered = False
        discoverable = False
        pairable = False
        a2dp_ready = False

        for line in out.splitlines():
            s = line.strip()
            if s.startswith("Controller "):
                m = MAC_RE.search(s)
                if m:
                    mac = m.group(1)
            elif s.startswith("Alias:"):
                alias = s.split(":", 1)[1].strip() or alias
            elif s.startswith("Powered:"):
                powered = s.split(":", 1)[1].strip().lower() == "yes"
            elif s.startswith("Discoverable:"):
                discoverable = s.split(":", 1)[1].strip().lower() == "yes"
            elif s.startswith("Pairable:"):
                pairable = s.split(":", 1)[1].strip().lower() == "yes"
            elif A2DP_SINK_UUID in s.lower() or "audio sink" in s.lower():
                a2dp_ready = True

        # Query paired & connected devices
        rc_d, out_d = _run(["bluetoothctl", "devices"], timeout=3.0)
        devices = []
        conn_mac = ""
        conn_name = ""
        if rc_d == 0:
            for line in out_d.splitlines():
                s = line.strip()
                if not s.startswith("Device "):
                    continue
                parts = s.split(" ", 2)
                if len(parts) < 2:
                    continue
                dmac = parts[1]
                dname = parts[2] if len(parts) >= 3 else dmac
                rc_i, info = _run(["bluetoothctl", "info", dmac], timeout=2.5)
                is_paired = "Paired: yes" in info
                is_conn = "Connected: yes" in info
                is_trusted = "Trusted: yes" in info
                if is_paired or is_conn:
                    devices.append({
                        "mac": dmac,
                        "name": dname,
                        "paired": is_paired,
                        "connected": is_conn,
                        "trusted": is_trusted,
                    })
                    if is_conn and not conn_mac:
                        conn_mac = dmac
                        conn_name = dname

        devices.sort(key=lambda d: (not d["connected"], d["name"].lower()))

        with self.lock:
            self.adapter_mac = mac
            self.alias = alias
            self.powered = powered
            self.discoverable = discoverable
            self.pairable = pairable
            self.a2dp_sink_ready = a2dp_ready
            self.paired_devices = devices
            self.connected_mac = conn_mac
            self.connected_name = conn_name
            if self.phase != "error":
                self.phase = "connected" if conn_mac else "ready"
                self.step_msg = (
                    f"Connected: {conn_name}"
                    if conn_mac
                    else (
                        f"Discoverable as '{alias}'"
                        if discoverable
                        else f"Waiting for paired device..."
                    )
                )

    def toggle_discoverable(self):
        with self.lock:
            want = not self.discoverable
        if want:
            self._send_agent_cmd("power on")
            self._send_agent_cmd("pairable on")
            self._send_agent_cmd("discoverable-timeout 0")
            self._send_agent_cmd("discoverable on")
            self._log_event(f"Pairing Mode ON ({self.alias})", toast=True)
        else:
            self._send_agent_cmd("discoverable off")
            self._log_event("Pairing Mode OFF (Hidden)", toast=True)
        threading.Thread(target=self._delayed_refresh, daemon=True).start()

    def set_alias(self, new_alias: str):
        new_alias = new_alias.strip() or "Anbernic Speaker"
        with self.lock:
            self.alias = new_alias
        self._write_main_conf(new_alias)
        self._send_agent_cmd(f"system-alias {new_alias}")
        self._log_event(f"Renamed to '{new_alias}'", toast=True)
        threading.Thread(target=self._delayed_refresh, daemon=True).start()

    def connect_device(self, mac: str, name: str = ""):
        self._log_event(f"Connecting to {name or mac}...", toast=True)
        self._send_agent_cmd(f"trust {mac}")
        self._send_agent_cmd(f"connect {mac}")
        threading.Thread(target=self._delayed_refresh, args=(1.2,), daemon=True).start()

    def disconnect_device(self, mac: str, name: str = ""):
        self._log_event(f"Disconnecting {name or mac}...", toast=True)
        self._send_agent_cmd(f"disconnect {mac}")
        threading.Thread(target=self._delayed_refresh, args=(0.8,), daemon=True).start()

    def remove_device(self, mac: str, name: str = ""):
        self._log_event(f"Forgot {name or mac}", toast=True)
        self._send_agent_cmd(f"remove {mac}")
        threading.Thread(target=self._delayed_refresh, args=(0.8,), daemon=True).start()

    def _delayed_refresh(self, delay: float = 0.45):
        time.sleep(delay)
        if self.running:
            self._refresh_state()

    def snapshot(self) -> dict:
        with self.lock:
            return {
                "phase": self.phase,
                "step_msg": self.step_msg,
                "error_msg": self.error_msg,
                "adapter_mac": self.adapter_mac,
                "alias": self.alias,
                "powered": self.powered,
                "discoverable": self.discoverable,
                "pairable": self.pairable,
                "a2dp_sink_ready": self.a2dp_sink_ready,
                "paired_devices": [dict(d) for d in self.paired_devices],
                "connected_mac": self.connected_mac,
                "connected_name": self.connected_name,
                "events": list(self.events[-6:]),
                "last_toast": self.last_toast,
                "last_toast_ts": self.last_toast_ts,
            }

    def shutdown(self, keep_background: bool = False):
        self.running = False
        if not keep_background:
            # Hide discoverable & disconnect cleanly on exit unless background play is requested
            self._send_agent_cmd("discoverable off")
            with self.lock:
                cmac = self.connected_mac
            if cmac:
                self._send_agent_cmd(f"disconnect {cmac}")
            time.sleep(0.15)
        self._stop_agent_proc()
