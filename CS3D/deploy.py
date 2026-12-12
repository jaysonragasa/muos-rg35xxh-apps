#!/usr/bin/env python3
"""Deploy Counter-Strike 3D (CS 3D) to Anbernic RG35XX H (muOS)."""

import glob
import os
import posixpath
import sys
import paramiko

HOST = os.environ.get("ANBERNIC_HOST", "192.168.1.57")
USER = os.environ.get("ANBERNIC_USER", "root")
PASS = os.environ.get("ANBERNIC_PASS", "root")

LOCAL_DIR = os.path.dirname(os.path.abspath(__file__))
REMOTE_DIR = "/mnt/mmc/MUOS/application/CS 3D"

ROOT_FILES = ["cs3d.py", "mux_launch.sh"]
PKG_DIRS = ["cs_core"]


def upload_text_lf(sftp, local_path: str, remote_path: str, mode: int = 0o644):
    with open(local_path, "rb") as f:
        data = f.read().replace(b"\r\n", b"\n")
    with sftp.open(remote_path, "wb") as rf:
        rf.write(data)
    sftp.chmod(remote_path, mode)


def main():
    print(f"Deploying CS 3D (Counter-Strike 3D) -> {USER}@{HOST}:{REMOTE_DIR}")
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(HOST, username=USER, password=PASS, timeout=12)

    mkdir_cmd = f'mkdir -p "{REMOTE_DIR}" ' + " ".join(f'"{REMOTE_DIR}/{d}"' for d in PKG_DIRS)
    mkdir_cmd += f' && rm -rf "{REMOTE_DIR}/__pycache__" ' + " ".join(
        f'"{REMOTE_DIR}/{d}/__pycache__"' for d in PKG_DIRS
    )
    _, out, _ = ssh.exec_command(mkdir_cmd)
    out.channel.recv_exit_status()

    sftp = ssh.open_sftp()
    py_targets = []

    for fn in ROOT_FILES:
        lp = os.path.join(LOCAL_DIR, fn)
        rp = posixpath.join(REMOTE_DIR, fn)
        mode = 0o755 if fn in ("mux_launch.sh", "cs3d.py") else 0o644
        upload_text_lf(sftp, lp, rp, mode)
        print(f"  + {fn}")
        if fn.endswith(".py"):
            py_targets.append(rp)

    for pkg in PKG_DIRS:
        for lp in sorted(glob.glob(os.path.join(LOCAL_DIR, pkg, "*.py"))):
            bn = os.path.basename(lp)
            rp = posixpath.join(REMOTE_DIR, pkg, bn)
            upload_text_lf(sftp, lp, rp, 0o644)
            print(f"  + {pkg}/{bn}")
            py_targets.append(rp)

    sftp.close()

    q_targets = " ".join(f'"{p}"' for p in py_targets)
    _, out, err = ssh.exec_command(f"python3 -m py_compile {q_targets} && sync && echo DEPLOY_OK")
    print(out.read().decode("utf-8", "ignore").strip())
    e = err.read().decode("utf-8", "ignore").strip()
    rc = out.channel.recv_exit_status()
    ssh.close()
    if e or rc != 0:
        print("STDERR:", e)
        sys.exit(1)


if __name__ == "__main__":
    main()
