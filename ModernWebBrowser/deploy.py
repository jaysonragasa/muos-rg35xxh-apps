#!/usr/bin/env python3
"""
Deploy Modern Web Browser (Modular SOLID Package: browser.py + browser_core/)
to Anbernic muOS Applications: /mnt/mmc/MUOS/application/Modern Web Browser/.
(Leaves the 231 MB browser_runtime.squashfs on the SD card untouched!)
"""

import glob
import os
import sys
import paramiko

HOST = os.environ.get("ANBERNIC_HOST", "192.168.137.74")
USER = os.environ.get("ANBERNIC_USER", "root")
PASS = os.environ.get("ANBERNIC_PASS", "root")

LOCAL_DIR = os.path.dirname(os.path.abspath(__file__))
REMOTE_APP_DIR = "/mnt/mmc/MUOS/application/Modern Web Browser"


def upload_text_lf(sftp, local_path: str, remote_path: str):
    with open(local_path, "rb") as f:
        data = f.read().replace(b"\r\n", b"\n")
    with sftp.open(remote_path, "wb") as rf:
        rf.write(data)


def main():
    rel_files = [
        "browser.py",
        "browser.gptk",
        "mux_launch.sh",
        "home.html",
        "pipes.html",
        "weather.html",
    ]
    for p in sorted(glob.glob(os.path.join(LOCAL_DIR, "browser_core", "*.py"))):
        rel_files.append(f"browser_core/{os.path.basename(p)}")

    for rel in rel_files:
        p = os.path.join(LOCAL_DIR, rel.replace("/", os.sep))
        if not os.path.exists(p):
            print(f"ERROR: Missing {p}")
            sys.exit(1)

    print(f"Connecting to {USER}@{HOST}...")
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(HOST, username=USER, password=PASS, timeout=15)

    _, mout, _ = ssh.exec_command(
        f'mkdir -p "{REMOTE_APP_DIR}/browser_core"; '
        f'rm -rf "{REMOTE_APP_DIR}/__pycache__" "{REMOTE_APP_DIR}/browser_core/__pycache__"'
    )
    mout.channel.recv_exit_status()

    sftp = ssh.open_sftp()
    for rel in rel_files:
        lp = os.path.join(LOCAL_DIR, rel.replace("/", os.sep))
        rp = f"{REMOTE_APP_DIR}/{rel}"
        print(f"  Uploading {rel:28s} ({os.path.getsize(lp)/1024:5.1f} KB)")
        upload_text_lf(sftp, lp, rp)
    sftp.close()

    py_files = " ".join(f'"{REMOTE_APP_DIR}/{r}"' for r in rel_files if r.endswith(".py"))
    _, out, err = ssh.exec_command(
        f'chmod +x "{REMOTE_APP_DIR}/mux_launch.sh" "{REMOTE_APP_DIR}/browser.py"; '
        f'sh -n "{REMOTE_APP_DIR}/mux_launch.sh" && echo "MUX_LAUNCH_OK"; '
        f'python3 -m py_compile {py_files} && echo "PY_COMPILE_OK"; '
        f'sync'
    )
    print(out.read().decode("utf-8", "ignore"))
    e = err.read().decode("utf-8", "ignore").strip()
    if e:
        print("STDERR:", e)

    ssh.close()
    print("Deployment complete! Launch 'Modern Web Browser' from muOS Applications menu.")


if __name__ == "__main__":
    main()
