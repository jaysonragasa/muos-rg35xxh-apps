#!/usr/bin/env python3
"""Deploy Sea Simulator (OpenGL ES 2.0 Top-Down Pixel Ocean Simulation) to Anbernic RG35XX H (muOS)."""

import glob
import os
import posixpath
import sys
import paramiko

HOST = os.environ.get("ANBERNIC_HOST", "192.168.1.57")
USER = os.environ.get("ANBERNIC_USER", "root")
PASS = os.environ.get("ANBERNIC_PASS", "root")

LOCAL_DIR = os.path.dirname(os.path.abspath(__file__))
REMOTE_DIR = "/mnt/mmc/MUOS/application/Sea Simulator"

ROOT_FILES = ["sea_sim.py", "mux_launch.sh"]
BIN_FILES = ["coast_terrain_v2.bin.z"]
PKG_DIRS = ["sea_core"]


def upload_text_lf(sftp, local_path: str, remote_path: str, mode: int = 0o644):
    with open(local_path, "rb") as f:
        data = f.read().replace(b"\r\n", b"\n")
    with sftp.open(remote_path, "wb") as rf:
        rf.write(data)
    sftp.chmod(remote_path, mode)


def upload_bin(sftp, local_path: str, remote_path: str, mode: int = 0o644):
    sftp.put(local_path, remote_path)
    sftp.chmod(remote_path, mode)


def main():
    print(f"Deploying Sea Simulator -> {USER}@{HOST}:{REMOTE_DIR}")
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(HOST, username=USER, password=PASS, timeout=15)

    mkdir_cmd = f'mkdir -p "{REMOTE_DIR}" ' + " ".join(f'"{REMOTE_DIR}/{d}"' for d in PKG_DIRS)
    mkdir_cmd += (
        f' && rm -f "{REMOTE_DIR}/sea_noise_lut_v1.bin" "{REMOTE_DIR}/coast_terrain_v1.bin"'
        f' "{REMOTE_DIR}/coast_terrain_v2.bin" && rm -rf "{REMOTE_DIR}/__pycache__" '
        + " ".join(f'"{REMOTE_DIR}/{d}/__pycache__"' for d in PKG_DIRS)
    )
    _, out, _ = ssh.exec_command(mkdir_cmd)
    out.channel.recv_exit_status()

    sftp = ssh.open_sftp()
    py_targets = []

    for fn in ROOT_FILES:
        lp = os.path.join(LOCAL_DIR, fn)
        rp = posixpath.join(REMOTE_DIR, fn)
        mode = 0o755 if fn in ("mux_launch.sh", "sea_sim.py") else 0o644
        upload_text_lf(sftp, lp, rp, mode)
        print(f"  + {fn}")
        if fn.endswith(".py"):
            py_targets.append(rp)

    for fn in BIN_FILES:
        lp = os.path.join(LOCAL_DIR, fn)
        if os.path.isfile(lp):
            rp = posixpath.join(REMOTE_DIR, fn)
            upload_bin(sftp, lp, rp, 0o644)
            print(f"  + {fn}")

    for pkg in PKG_DIRS:
        for lp in sorted(glob.glob(os.path.join(LOCAL_DIR, pkg, "*.py"))):
            bn = os.path.basename(lp)
            rp = posixpath.join(REMOTE_DIR, pkg, bn)
            upload_text_lf(sftp, lp, rp, 0o644)
            print(f"  + {pkg}/{bn}")
            py_targets.append(rp)

    sftp.close()

    q_targets = " ".join(f'"{p}"' for p in py_targets)
    _, out, err = ssh.exec_command(
        f'sh -n "{REMOTE_DIR}/mux_launch.sh" && echo MUX_LAUNCH_OK && '
        f'python3 -m py_compile {q_targets} && sync && echo DEPLOY_OK'
    )
    print(out.read().decode("utf-8", "ignore").strip())
    e = err.read().decode("utf-8", "ignore").strip()
    rc = out.channel.recv_exit_status()
    ssh.close()
    if e or rc != 0:
        print("STDERR:", e)
        sys.exit(1)


if __name__ == "__main__":
    main()
