#!/usr/bin/env python3
"""Deploy muOS ALT+TAB Task Switcher to Anbernic RG35XX H (muOS)."""

import glob
import os
import posixpath
import sys
import paramiko

HOST = os.environ.get("ANBERNIC_HOST", "192.168.1.57")
USER = os.environ.get("ANBERNIC_USER", "root")
PASS = os.environ.get("ANBERNIC_PASS", "root")

LOCAL_DIR = os.path.dirname(os.path.abspath(__file__))
REMOTE_DIR = "/mnt/mmc/MUOS/application/Task Switcher"

ROOT_FILES = ["switcher_ui.py", "task_daemon.py", "mux_launch.sh"]
PKG_DIRS = ["switcher_core"]


def upload_text_lf(sftp, local_path: str, remote_path: str, mode: int = 0o644):
    with open(local_path, "rb") as f:
        data = f.read().replace(b"\r\n", b"\n")
    with sftp.open(remote_path, "wb") as rf:
        rf.write(data)
    sftp.chmod(remote_path, mode)


def main():
    print(f"Deploying Task Switcher -> {USER}@{HOST}:{REMOTE_DIR}")
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(HOST, username=USER, password=PASS, timeout=15)

    mkdir_cmd = f'mkdir -p "{REMOTE_DIR}" ' + " ".join(f'"{REMOTE_DIR}/{d}"' for d in PKG_DIRS)
    mkdir_cmd += f' && pkill -f "task_daemon.py" 2>/dev/null || true'
    mkdir_cmd += f'; rm -rf "{REMOTE_DIR}/__pycache__" ' + " ".join(
        f'"{REMOTE_DIR}/{d}/__pycache__"' for d in PKG_DIRS
    )
    _, out, _ = ssh.exec_command(mkdir_cmd)
    out.channel.recv_exit_status()

    sftp = ssh.open_sftp()
    py_targets = []

    for fn in ROOT_FILES:
        lp = os.path.join(LOCAL_DIR, fn)
        rp = posixpath.join(REMOTE_DIR, fn)
        mode = 0o755 if fn in ("mux_launch.sh", "switcher_ui.py", "task_daemon.py") else 0o644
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

    # Enable global daemon by default on deploy
    with sftp.open(posixpath.join(REMOTE_DIR, "daemon.enabled"), "wb") as f:
        f.write(b"1\n")
    sftp.close()

    q_targets = " ".join(f'"{p}"' for p in py_targets)
    _, out, err = ssh.exec_command(
        f'sh -n "{REMOTE_DIR}/mux_launch.sh" && echo MUX_LAUNCH_OK && '
        f'python3 -m py_compile {q_targets} && '
        f'mkdir -p /tmp/alttab && '
        f'nohup env XDG_RUNTIME_DIR=/var/run PIPEWIRE_RUNTIME_DIR=/var/run '
        f'python3 "{REMOTE_DIR}/task_daemon.py" >/dev/null 2>/tmp/alttab/daemon.log </dev/null & '
        f'sleep 0.3 && pgrep -f "task_daemon.py" >/dev/null && echo DAEMON_RUNNING_OK && '
        f'sync && echo DEPLOY_OK'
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
