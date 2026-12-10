#!/usr/bin/env python3
"""
Deploy File Explorer (Modular SOLID Package) to Anbernic muOS device via SSH/SFTP.
Installs into /mnt/mmc/MUOS/application/File Explorer/.
"""

import glob
import os
import sys
import paramiko

HOST = os.environ.get("ANBERNIC_HOST", "192.168.1.57")
USER = os.environ.get("ANBERNIC_USER", "root")
PASS = os.environ.get("ANBERNIC_PASS", "root")

LOCAL_DIR = os.path.dirname(os.path.abspath(__file__))
REMOTE_APP_DIR = "/mnt/mmc/MUOS/application/File Explorer"


def upload_text_lf(sftp, local_path: str, remote_path: str):
    with open(local_path, "rb") as f:
        data = f.read().replace(b"\r\n", b"\n")
    with sftp.open(remote_path, "wb") as rf:
        rf.write(data)


def main():
    rel_files = ["file_explorer.py", "code_editor.py", "image_editor.py", "mux_launch.sh"]
    for p in sorted(glob.glob(os.path.join(LOCAL_DIR, "explorer", "*.py"))):
        rel_files.append(f"explorer/{os.path.basename(p)}")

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
        f'mkdir -p "{REMOTE_APP_DIR}/explorer"; '
        f'rm -rf "{REMOTE_APP_DIR}/__pycache__" "{REMOTE_APP_DIR}/explorer/__pycache__"'
    )
    m_out.channel.recv_exit_status()

    sftp = ssh.open_sftp()
    for rel in rel_files:
        lp = os.path.join(LOCAL_DIR, rel.replace("/", os.sep))
        rp = f"{REMOTE_APP_DIR}/{rel}"
        print(f"  Uploading {rel:28s} ({os.path.getsize(lp)/1024:5.1f} KB)")
        upload_text_lf(sftp, lp, rp)
    sftp.close()

    py_files = " ".join(f'"{REMOTE_APP_DIR}/{f}"' for f in rel_files if f.endswith(".py"))
    _, out, err = ssh.exec_command(
        f'chmod +x "{REMOTE_APP_DIR}/mux_launch.sh" "{REMOTE_APP_DIR}/file_explorer.py"; '
        f'sh -n "{REMOTE_APP_DIR}/mux_launch.sh" && echo "MUX_LAUNCH_OK"; '
        f'python3 -m py_compile {py_files} && echo "PY_COMPILE_OK"; '
        f'sync'
    )
    print(out.read().decode("utf-8", "ignore"))
    e = err.read().decode("utf-8", "ignore").strip()
    if e:
        print("STDERR:", e)

    ssh.close()
    print("Deployment complete! Launch 'File Explorer' from muOS Applications menu.")


if __name__ == "__main__":
    main()
