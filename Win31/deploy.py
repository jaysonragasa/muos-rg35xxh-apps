#!/usr/bin/env python3
"""
Deploy Win3.1.Clone (Modular SOLID Package: apps/, KRNL386, GDI, SkiFree)
to Anbernic muOS Applications: /mnt/mmc/MUOS/application/Win3.1.Clone/.
"""

import glob
import os
import sys
import paramiko

HOST = os.environ.get("ANBERNIC_HOST", "192.168.1.57")
USER = os.environ.get("ANBERNIC_USER", "root")
PASS = os.environ.get("ANBERNIC_PASS", "root")

LOCAL_DIR = os.path.dirname(os.path.abspath(__file__))
REMOTE_APP_DIR = "/mnt/mmc/MUOS/application/Win3.1.Clone"
OLD_APP_DIR = "/mnt/mmc/MUOS/application/Windows 3.1"


def upload_text_lf(sftp, local_path: str, remote_path: str):
    with open(local_path, "rb") as f:
        data = f.read().replace(b"\r\n", b"\n")
    with sftp.open(remote_path, "wb") as rf:
        rf.write(data)


def main():
    rel_files = ["kernel.py", "gdi.py", "skifree.py", "win31.py", "mux_launch.sh"]
    for p in sorted(glob.glob(os.path.join(LOCAL_DIR, "apps", "*.py"))):
        rel_files.append(f"apps/{os.path.basename(p)}")

    for rel in rel_files:
        p = os.path.join(LOCAL_DIR, rel.replace("/", os.sep))
        if not os.path.exists(p):
            print(f"ERROR: Missing {p}")
            sys.exit(1)

    print(f"Connecting to {USER}@{HOST}...")
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(HOST, username=USER, password=PASS, timeout=15)

    _, m_out, _ = ssh.exec_command(
        f'mkdir -p "{REMOTE_APP_DIR}/apps"; '
        f'if [ -d "{OLD_APP_DIR}" ]; then '
        f'  [ -f "{OLD_APP_DIR}/win31_ini.json" ] && [ ! -f "{REMOTE_APP_DIR}/win31_ini.json" ] && cp -p "{OLD_APP_DIR}/win31_ini.json" "{REMOTE_APP_DIR}/win31_ini.json"; '
        f'  rm -rf "{OLD_APP_DIR}"; '
        f'fi; '
        f'rm -f "{REMOTE_APP_DIR}/win31_apps.py"; '
        f'rm -rf "{REMOTE_APP_DIR}/__pycache__" "{REMOTE_APP_DIR}/apps/__pycache__"'
    )
    m_out.channel.recv_exit_status()

    sftp = ssh.open_sftp()
    for rel in rel_files:
        lp = os.path.join(LOCAL_DIR, rel.replace("/", os.sep))
        rp = f"{REMOTE_APP_DIR}/{rel}"
        print(f"  Uploading {rel:26s} ({os.path.getsize(lp)/1024:5.1f} KB)")
        upload_text_lf(sftp, lp, rp)
    sftp.close()

    py_files = " ".join(f'"{REMOTE_APP_DIR}/{f}"' for f in rel_files if f.endswith(".py"))
    _, out, err = ssh.exec_command(
        f'chmod +x "{REMOTE_APP_DIR}/mux_launch.sh" "{REMOTE_APP_DIR}/win31.py"; '
        f'sh -n "{REMOTE_APP_DIR}/mux_launch.sh" && echo "MUX_LAUNCH_OK"; '
        f'python3 -m py_compile {py_files} && echo "PY_COMPILE_OK"; '
        f'sync'
    )
    print(out.read().decode("utf-8", "ignore"))
    e = err.read().decode("utf-8", "ignore").strip()
    if e:
        print("STDERR:", e)

    ssh.close()
    print("Deployment complete! Launch 'Win3.1.Clone' from muOS Applications menu.")


if __name__ == "__main__":
    main()
