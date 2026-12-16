#!/usr/bin/env python3
"""
Deploy MuOS Live Tiles (Modular SOLID Packages: apps/, screensavers/, NTKernel,
Live Tiles, Open-Meteo Weather, Live News, MuBox Games & Anbernic App Launcher)
to Anbernic muOS Applications: /mnt/mmc/MUOS/application/MuOS Live Tiles/.
"""

import glob
import os
import sys
import paramiko

HOST = os.environ.get("ANBERNIC_HOST", "192.168.1.57")
USER = os.environ.get("ANBERNIC_USER", "root")
PASS = os.environ.get("ANBERNIC_PASS", "root")

LOCAL_DIR = os.path.dirname(os.path.abspath(__file__))
REMOTE_APP_DIR = "/mnt/mmc/MUOS/application/MuOS Live Tiles"
OLD_APP_DIR = "/mnt/mmc/MUOS/application/Windows 8"

TOP_FILES = [
    "feeds.py",
    "nt_kernel.py",
    "metro_gfx.py",
    "win8.py",
    "boot_manager.py",
    "mux_launch.sh",
]
PKG_DIRS = ["shell", "apps", "screensavers"]
LEGACY_FILES = ["screensavers.py", "metro_apps.py"]


def upload_text_lf(sftp, local_path: str, remote_path: str):
    with open(local_path, "rb") as f:
        data = f.read().replace(b"\r\n", b"\n")
    with sftp.open(remote_path, "wb") as rf:
        rf.write(data)


def main():
    rel_files = []
    for fname in TOP_FILES:
        p = os.path.join(LOCAL_DIR, fname)
        if not os.path.exists(p):
            print(f"ERROR: Missing {p}")
            sys.exit(1)
        rel_files.append(fname)

    for pkg in PKG_DIRS:
        pkg_files = sorted(glob.glob(os.path.join(LOCAL_DIR, pkg, "*.py")))
        if not pkg_files:
            print(f"ERROR: No .py files found in package {pkg}/")
            sys.exit(1)
        for p in pkg_files:
            rel_files.append(f"{pkg}/{os.path.basename(p)}")

    print(f"Connecting to {USER}@{HOST}...")
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(HOST, username=USER, password=PASS, timeout=15)

    mkdir_cmds = " ".join(f'"{REMOTE_APP_DIR}/{d}"' for d in PKG_DIRS)
    rm_legacy = " ".join(f'"{REMOTE_APP_DIR}/{f}"' for f in LEGACY_FILES)
    _, m_out, _ = ssh.exec_command(
        f'mkdir -p "{REMOTE_APP_DIR}" {mkdir_cmds}; '
        f'if [ -d "{OLD_APP_DIR}" ]; then '
        f'  [ -f "{OLD_APP_DIR}/win8_state.json" ] && [ ! -f "{REMOTE_APP_DIR}/win8_state.json" ] && cp -p "{OLD_APP_DIR}/win8_state.json" "{REMOTE_APP_DIR}/win8_state.json"; '
        f'  [ -f "{OLD_APP_DIR}/boot_manager.enabled" ] && [ ! -f "{REMOTE_APP_DIR}/boot_manager.enabled" ] && cp -p "{OLD_APP_DIR}/boot_manager.enabled" "{REMOTE_APP_DIR}/boot_manager.enabled"; '
        f'  rm -rf "{OLD_APP_DIR}"; '
        f'fi; '
        f'rm -f {rm_legacy}; '
        f'rm -rf "{REMOTE_APP_DIR}/__pycache__" "{REMOTE_APP_DIR}/shell/__pycache__" "{REMOTE_APP_DIR}/apps/__pycache__" "{REMOTE_APP_DIR}/screensavers/__pycache__"'
    )
    m_out.channel.recv_exit_status()

    sftp = ssh.open_sftp()
    for rel in rel_files:
        lp = os.path.join(LOCAL_DIR, rel.replace("/", os.sep))
        rp = f"{REMOTE_APP_DIR}/{rel}"
        print(f"  Uploading {rel:30s} ({os.path.getsize(lp)/1024:5.1f} KB)")
        upload_text_lf(sftp, lp, rp)
    sftp.close()

    py_files = " ".join(f'"{REMOTE_APP_DIR}/{f}"' for f in rel_files if f.endswith(".py"))
    _, out, err = ssh.exec_command(
        f'chmod +x "{REMOTE_APP_DIR}/mux_launch.sh" "{REMOTE_APP_DIR}/win8.py"; '
        f'sh -n "{REMOTE_APP_DIR}/mux_launch.sh" && echo "MUX_LAUNCH_OK"; '
        f'python3 -m py_compile {py_files} && echo "PY_COMPILE_OK"; '
        f'sync; '
        f'ls -la "{REMOTE_APP_DIR}" "{REMOTE_APP_DIR}/shell" "{REMOTE_APP_DIR}/apps" "{REMOTE_APP_DIR}/screensavers"'
    )
    print(out.read().decode("utf-8", "ignore"))
    e = err.read().decode("utf-8", "ignore").strip()
    if e:
        print("STDERR:", e)

    ssh.close()
    print("Deployment complete! Launch 'MuOS Live Tiles' from muOS Applications menu.")


if __name__ == "__main__":
    main()
