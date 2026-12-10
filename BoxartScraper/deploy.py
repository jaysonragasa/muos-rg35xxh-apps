#!/usr/bin/env python3
"""
Deploy Boxart Scraper (Windows 8-style Libretro Boxart Downloader & ROM Name Cleaner)
to Anbernic muOS Applications: /mnt/mmc/MUOS/application/Boxart Scraper/.
"""

import os
import sys
import paramiko

HOST = os.environ.get("ANBERNIC_HOST", "192.168.1.57")
USER = os.environ.get("ANBERNIC_USER", "root")
PASS = os.environ.get("ANBERNIC_PASS", "root")

LOCAL_DIR = os.path.dirname(os.path.abspath(__file__))
WIN8_GFX  = os.path.normpath(os.path.join(LOCAL_DIR, "..", "Win8", "metro_gfx.py"))
REMOTE_APP_DIR = "/mnt/mmc/MUOS/application/Boxart Scraper"


def upload_text_lf(sftp, local_path: str, remote_path: str):
    with open(local_path, "rb") as f:
        data = f.read().replace(b"\r\n", b"\n")
    with sftp.open(remote_path, "wb") as rf:
        rf.write(data)


def main():
    uploads = [
        (os.path.join(LOCAL_DIR, "scraper_engine.py"), "scraper_engine.py"),
        (os.path.join(LOCAL_DIR, "boxart_scraper.py"), "boxart_scraper.py"),
        (WIN8_GFX,                                     "metro_gfx.py"),
        (os.path.join(LOCAL_DIR, "mux_launch.sh"),     "mux_launch.sh"),
    ]
    for lp, _ in uploads:
        if not os.path.exists(lp):
            print(f"ERROR: Missing {lp}")
            sys.exit(1)

    print(f"Connecting to {USER}@{HOST}...")
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(HOST, username=USER, password=PASS, timeout=15)

    _, mout, _ = ssh.exec_command(f'mkdir -p "{REMOTE_APP_DIR}"')
    mout.channel.recv_exit_status()

    sftp = ssh.open_sftp()
    for lp, rname in uploads:
        rp = f"{REMOTE_APP_DIR}/{rname}"
        print(f"  Uploading {rname} ({os.path.getsize(lp)/1024:.1f} KB) -> {rp}")
        upload_text_lf(sftp, lp, rp)
    sftp.close()

    py_files = " ".join(f'"{REMOTE_APP_DIR}/{r}"' for _, r in uploads if r.endswith(".py"))
    _, out, err = ssh.exec_command(
        f'chmod +x "{REMOTE_APP_DIR}/mux_launch.sh" "{REMOTE_APP_DIR}/boxart_scraper.py"; '
        f'sh -n "{REMOTE_APP_DIR}/mux_launch.sh" && echo "MUX_LAUNCH_OK"; '
        f'python3 -m py_compile {py_files} && echo "PY_COMPILE_OK"; '
        f'ls -la "{REMOTE_APP_DIR}"'
    )
    print(out.read().decode("utf-8", "ignore"))
    e = err.read().decode("utf-8", "ignore").strip()
    if e:
        print("STDERR:", e)

    ssh.close()
    print("Deployment complete! Launch 'Boxart Scraper' from muOS Applications or Windows 8!")


if __name__ == "__main__":
    main()
