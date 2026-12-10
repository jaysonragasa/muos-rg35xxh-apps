#!/usr/bin/env python3
"""
Deploy ROM Downloader (Modular SOLID Package) to Anbernic muOS Applications:
/mnt/mmc/MUOS/application/ROM Downloader/.
"""

import glob
import os
import sys
import paramiko

HOST = os.environ.get("ANBERNIC_HOST", "192.168.1.57")
USER = os.environ.get("ANBERNIC_USER", "root")
PASS = os.environ.get("ANBERNIC_PASS", "root")

LOCAL_DIR = os.path.dirname(os.path.abspath(__file__))
WIN8_GFX  = os.path.normpath(os.path.join(LOCAL_DIR, "..", "Win8", "metro_gfx.py"))
REMOTE_APP_DIR = "/mnt/mmc/MUOS/application/ROM Downloader"
PKG_DIRS = ["core", "providers", "ui"]


def upload_text_lf(sftp, local_path: str, remote_path: str):
    with open(local_path, "rb") as f:
        data = f.read().replace(b"\r\n", b"\n")
    with sftp.open(remote_path, "wb") as rf:
        rf.write(data)


def main():
    uploads = [
        (os.path.join(LOCAL_DIR, "rom_downloader.py"), "rom_downloader.py"),
        (WIN8_GFX,                                     "metro_gfx.py"),
        (os.path.join(LOCAL_DIR, "mux_launch.sh"),     "mux_launch.sh"),
    ]
    for pkg in PKG_DIRS:
        for p in sorted(glob.glob(os.path.join(LOCAL_DIR, pkg, "*.py"))):
            uploads.append((p, f"{pkg}/{os.path.basename(p)}"))

    for lp, _ in uploads:
        if not os.path.exists(lp):
            print(f"ERROR: Missing {lp}")
            sys.exit(1)

    print(f"Connecting to {USER}@{HOST}...")
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(HOST, username=USER, password=PASS, timeout=15)

    mkdirs = " ".join(f'"{REMOTE_APP_DIR}/{d}"' for d in PKG_DIRS)
    cleans = " ".join(f'"{REMOTE_APP_DIR}/{d}/__pycache__"' for d in PKG_DIRS)
    _, mout, _ = ssh.exec_command(
        f'mkdir -p "{REMOTE_APP_DIR}" {mkdirs}; '
        f'rm -rf "{REMOTE_APP_DIR}/__pycache__" {cleans}'
    )
    mout.channel.recv_exit_status()

    sftp = ssh.open_sftp()
    for lp, rname in uploads:
        rp = f"{REMOTE_APP_DIR}/{rname}"
        print(f"  Uploading {rname:30s} ({os.path.getsize(lp)/1024:5.1f} KB)")
        upload_text_lf(sftp, lp, rp)
    sftp.close()

    py_files = " ".join(f'"{REMOTE_APP_DIR}/{r}"' for _, r in uploads if r.endswith(".py"))
    _, out, err = ssh.exec_command(
        f'chmod +x "{REMOTE_APP_DIR}/mux_launch.sh" "{REMOTE_APP_DIR}/rom_downloader.py"; '
        f'sh -n "{REMOTE_APP_DIR}/mux_launch.sh" && echo "MUX_LAUNCH_OK"; '
        f'python3 -m py_compile {py_files} && echo "PY_COMPILE_OK"; '
        f'sync'
    )
    print(out.read().decode("utf-8", "ignore"))
    e = err.read().decode("utf-8", "ignore").strip()
    if e:
        print("STDERR:", e)

    ssh.close()
    print("Deployment complete! Launch 'ROM Downloader' from muOS Applications or Windows 8!")


if __name__ == "__main__":
    main()
