#!/usr/bin/env python3
"""Deploy Pocket AI (Offline Local LLM Chat + ARM64 llama.cpp Engine) to Anbernic RG35XX H (muOS)."""

import glob
import os
import posixpath
import sys
import tarfile
import paramiko

HOST = os.environ.get("ANBERNIC_HOST", "192.168.1.57")
USER = os.environ.get("ANBERNIC_USER", "root")
PASS = os.environ.get("ANBERNIC_PASS", "root")

LOCAL_DIR = os.path.dirname(os.path.abspath(__file__))
REMOTE_DIR = "/mnt/mmc/MUOS/application/Pocket AI"

ROOT_FILES = ["pocket_ai.py", "mux_launch.sh"]
PKG_DIRS = ["ai_core"]

# ExFAT-safe SONAME map for llama.cpp Ubuntu ARM64 tarball (zero symlinks!)
SONAME_MAP = {
    "llama-server": "llama-server",
    "libllama-server-impl.so": "libllama-server-impl.so",
    "libllama-common.so.1.2.0": "libllama-common.so.1",
    "libllama.so.1.2.0": "libllama.so.1",
    "libmtmd.so.1.2.0": "libmtmd.so.1",
    "libggml.so.1.3.0": "libggml.so.1",
    "libggml-base.so.1.3.0": "libggml-base.so.1",
    "libggml-cpu-armv8.0_1.so": "libggml-cpu-armv8.0_1.so",
}


def upload_text_lf(sftp, local_path: str, remote_path: str, mode: int = 0o644):
    with open(local_path, "rb") as f:
        data = f.read().replace(b"\r\n", b"\n")
    with sftp.open(remote_path, "wb") as rf:
        rf.write(data)
    sftp.chmod(remote_path, mode)


def upload_engine_from_tarball(sftp, tgz_path: str, remote_bin_dir: str):
    """Extract & upload the 8 ARMv8.0 Cortex-A53 llama-server files directly to bin/."""
    print(f"  Uploading ARM64 llama.cpp engine from {os.path.basename(tgz_path)}...")
    with tarfile.open(tgz_path, "r:gz") as tf:
        for m in tf.getmembers():
            if not m.isfile():
                continue
            bn = os.path.basename(m.name)
            out_name = SONAME_MAP.get(bn)
            if not out_name:
                continue
            rp = posixpath.join(remote_bin_dir, out_name)
            src = tf.extractfile(m)
            if not src:
                continue
            data = src.read()
            with sftp.open(rp, "wb") as rf:
                rf.write(data)
            sftp.chmod(rp, 0o755)
            print(f"    + bin/{out_name} ({len(data)/1048576:.2f} MB)")


def main():
    tgz_arg = os.environ.get("LLAMA_TGZ", "")
    print(f"Deploying Pocket AI -> {USER}@{HOST}:{REMOTE_DIR}")
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(HOST, username=USER, password=PASS, timeout=15)

    mkdir_cmd = (
        f'mkdir -p "{REMOTE_DIR}" "{REMOTE_DIR}/bin" "{REMOTE_DIR}/models" '
        + " ".join(f'"{REMOTE_DIR}/{d}"' for d in PKG_DIRS)
        + f' && rm -rf "{REMOTE_DIR}/__pycache__" '
        + " ".join(f'"{REMOTE_DIR}/{d}/__pycache__"' for d in PKG_DIRS)
    )
    _, out, _ = ssh.exec_command(mkdir_cmd)
    out.channel.recv_exit_status()

    sftp = ssh.open_sftp()
    py_targets = []

    for fn in ROOT_FILES:
        lp = os.path.join(LOCAL_DIR, fn)
        rp = posixpath.join(REMOTE_DIR, fn)
        mode = 0o755 if fn in ("mux_launch.sh", "pocket_ai.py") else 0o644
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

    if tgz_arg and os.path.isfile(tgz_arg):
        upload_engine_from_tarball(sftp, tgz_arg, posixpath.join(REMOTE_DIR, "bin"))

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
