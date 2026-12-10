#!/usr/bin/env python3
"""
Deploy Earth Radio (Modular SOLID Package) to Anbernic muOS device via SSH/SFTP.
Installs into /mnt/mmc/MUOS/application/Earth Radio/.
"""

import glob
import os
import sys
import paramiko

HOST = os.environ.get("ANBERNIC_HOST", "192.168.1.57")
USER = os.environ.get("ANBERNIC_USER", "root")
PASS = os.environ.get("ANBERNIC_PASS", "root")

LOCAL_DIR = os.path.dirname(os.path.abspath(__file__))
REMOTE_APP_DIR = "/mnt/mmc/MUOS/application/Earth Radio"
OLD_REMOTE_DIR = "/mnt/mmc/MUOS/application/Radio Garden"


def upload_text_lf(sftp, local_path: str, remote_path: str):
    with open(local_path, "rb") as f:
        data = f.read().replace(b"\r\n", b"\n")
    with sftp.open(remote_path, "wb") as rf:
        rf.write(data)


def main():
    files = [
        ("radio_garden.py", True),
        ("mux_launch.sh", True),
        ("earth_2048.jpg", False),
        ("coastlines.bin", False),
        ("places.json", False),
    ]
    for p in sorted(glob.glob(os.path.join(LOCAL_DIR, "earth_radio", "*.py"))):
        files.append((f"earth_radio/{os.path.basename(p)}", True))

    for rel, _ in files:
        p = os.path.join(LOCAL_DIR, rel.replace("/", os.sep))
        if not os.path.exists(p):
            print(f"ERROR: Missing {p}. Run prepare_assets.py first.")
            sys.exit(1)

    print(f"Connecting to {USER}@{HOST}...")
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(HOST, username=USER, password=PASS, timeout=15)

    _, m_out, _ = ssh.exec_command(
        f'mkdir -p "{REMOTE_APP_DIR}/earth_radio"; '
        f'if [ -f "{OLD_REMOTE_DIR}/garden_state.json" ] && [ ! -f "{REMOTE_APP_DIR}/garden_state.json" ]; then '
        f'cp "{OLD_REMOTE_DIR}/garden_state.json" "{REMOTE_APP_DIR}/garden_state.json"; fi; '
        f'rm -rf "{OLD_REMOTE_DIR}" "{REMOTE_APP_DIR}/__pycache__" "{REMOTE_APP_DIR}/earth_radio/__pycache__"'
    )
    m_out.channel.recv_exit_status()

    sftp = ssh.open_sftp()
    for rel, is_text in files:
        lp = os.path.join(LOCAL_DIR, rel.replace("/", os.sep))
        rp = f"{REMOTE_APP_DIR}/{rel}"
        print(f"  Uploading {rel:28s} ({os.path.getsize(lp)/1024:6.1f} KB)")
        if is_text:
            upload_text_lf(sftp, lp, rp)
        else:
            sftp.put(lp, rp)
    sftp.close()

    py_files = " ".join(f'"{REMOTE_APP_DIR}/{r}"' for r, _ in files if r.endswith(".py"))
    _, out, err = ssh.exec_command(
        f'chmod +x "{REMOTE_APP_DIR}/mux_launch.sh" "{REMOTE_APP_DIR}/radio_garden.py"; '
        f'sh -n "{REMOTE_APP_DIR}/mux_launch.sh" && echo "MUX_LAUNCH_OK"; '
        f'python3 -m py_compile {py_files} && echo "PY_COMPILE_OK"; '
        f'sync'
    )
    print(out.read().decode("utf-8", "ignore"))
    e = err.read().decode("utf-8", "ignore").strip()
    if e:
        print("STDERR:", e)

    ssh.close()
    print("Deployment complete! Launch 'Earth Radio' from muOS Applications menu.")


if __name__ == "__main__":
    main()
