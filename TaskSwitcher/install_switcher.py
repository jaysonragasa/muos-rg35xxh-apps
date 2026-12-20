#!/usr/bin/env python3
"""
Safe, Idempotent, Reversible Installer for the Global muOS ALT+TAB Task Switcher Hook
in /opt/muos/script/mux/frontend.sh (100% compatible with Win8 Dual-Boot Manager!).

Safety guarantees:
  1. Preserves an untouched original backup at /opt/muos/script/mux/frontend.sh.bak
  2. Coexists cleanly with MuOS Live Tiles Dual-Boot hooks (strips only # ALTTAB_* blocks)
  3. Syntax-validates the patched script with `sh -n` BEFORE atomically replacing frontend.sh
  4. Controlled by /mnt/mmc/MUOS/application/Task Switcher/daemon.enabled (deleting disables daemon)
  5. Supports `--uninstall` to cleanly remove only the ALT+TAB hooks
"""

import os
import re
import sys
import paramiko

HOST = os.environ.get("ANBERNIC_HOST", "192.168.1.57")
USER = os.environ.get("ANBERNIC_USER", "root")
PASS = os.environ.get("ANBERNIC_PASS", "root")

FRONTEND = "/opt/muos/script/mux/frontend.sh"
BACKUP   = "/opt/muos/script/mux/frontend.sh.bak"
SWITCHER_DIR = "/mnt/mmc/MUOS/application/Task Switcher"
FLAG     = f"{SWITCHER_DIR}/daemon.enabled"

DAEMON_BOOT_HOOK = """# ALTTAB_DAEMON_START
ALTTAB_DIR="/mnt/mmc/MUOS/application/Task Switcher"
if [ -f "$ALTTAB_DIR/daemon.enabled" ] && [ -f "$ALTTAB_DIR/task_daemon.py" ]; then
\tif ! pgrep -f "task_daemon.py" >/dev/null 2>&1; then
\t\tmkdir -p /tmp/alttab
\t\tXDG_RUNTIME_DIR="/var/run" PIPEWIRE_RUNTIME_DIR="/var/run" python3 "$ALTTAB_DIR/task_daemon.py" >/dev/null 2>/tmp/alttab/daemon.log &
\tfi
fi
# ALTTAB_DAEMON_END

"""

LOOP_ROUTE_HOOK = """\t# ALTTAB_ROUTE_START
\tALTTAB_DIR="/mnt/mmc/MUOS/application/Task Switcher"
\tif [ -f /tmp/alttab/trigger ] && [ -f "$ALTTAB_DIR/switcher_ui.py" ]; then
\t\trm -f /tmp/win8_return_on_appmenu
\t\tdd if=/dev/zero of=/dev/fb0 bs=1228800 count=2 >/dev/null 2>&1 || true
\t\tsleep 0.05
\t\tSETUP_SDL_ENVIRONMENT
\t\tSET_VAR "system" "foreground_process" "python3"
\t\tXDG_RUNTIME_DIR="/var/run" PIPEWIRE_RUNTIME_DIR="/var/run" python3 "$ALTTAB_DIR/switcher_ui.py" 2>"$ALTTAB_DIR/switcher_err.log" || true
\t\tunset SDL_ASSERT SDL_HQ_SCALER SDL_ROTATION SDL_BLITTER_DISABLED
\t\tdd if=/dev/zero of=/dev/fb0 bs=1228800 count=2 >/dev/null 2>&1 || true
\t\tsleep 0.04
\tfi
\tif [ -s /tmp/alttab/next_act ]; then
\t\tIFS= read -r ALTTAB_ACT </tmp/alttab/next_act
\t\trm -f /tmp/alttab/next_act /tmp/win8_return_on_launcher
\t\tif [ "$ALTTAB_ACT" = "app" ] && [ -s /tmp/alttab/next_app ]; then
\t\t\tIFS= read -r ALTTAB_APP </tmp/alttab/next_app
\t\t\trm -f /tmp/alttab/next_app
\t\t\tprintf '%s\\n' "$ALTTAB_APP" >"$APP_GO"
\t\tfi
\t\tprintf '%s\\n' "$ALTTAB_ACT" >"$ACT_GO"
\t\tdd if=/dev/zero of=/dev/fb0 bs=1228800 count=2 >/dev/null 2>&1 || true
\t\tsleep 0.04
\telif [ -f /tmp/win8_return_on_appmenu ] && [ -s "$ACT_GO" ] && [ "$(cat "$ACT_GO")" = "appmenu" ]; then
\t\trm -f /tmp/win8_return_on_appmenu
\t\tif [ -f "/mnt/mmc/MUOS/application/MuOS Live Tiles/mux_launch.sh" ]; then
\t\t\tprintf '%s\\n' "/mnt/mmc/MUOS/application/MuOS Live Tiles" >"$APP_GO"
\t\t\techo app >"$ACT_GO"
\t\t\tdd if=/dev/zero of=/dev/fb0 bs=1228800 count=2 >/dev/null 2>&1 || true
\t\t\tsleep 0.04
\t\tfi
\tfi
\t# ALTTAB_ROUTE_END
"""


def strip_alttab_blocks(text: str) -> str:
    text = re.sub(r"# ALTTAB_DAEMON_START.*?# ALTTAB_DAEMON_END\n*", "", text, flags=re.S)
    text = re.sub(r"\t?# ALTTAB_ROUTE_START.*?# ALTTAB_ROUTE_END\n?", "", text, flags=re.S)
    return text


def patch_frontend_source(src: str) -> str:
    clean = strip_alttab_blocks(src)
    # Match ONLY the unindented column-0 main loop `while :; do`, never nested indented loops!
    anchor = "\nwhile :; do\n"
    if anchor not in clean:
        raise RuntimeError("Could not locate column-0 `while :; do` main loop anchor in frontend.sh")
    return clean.replace(anchor, "\n" + DAEMON_BOOT_HOOK + "while :; do\n" + LOOP_ROUTE_HOOK, 1)


def main():
    uninstall = "--uninstall" in sys.argv
    print(f"Connecting to {USER}@{HOST}...")
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(HOST, username=USER, password=PASS, timeout=15)

    # Always preserve untouched stock backup if not yet present
    _, bout, _ = ssh.exec_command(f'[ -f "{BACKUP}" ] || cp -p "{FRONTEND}" "{BACKUP}"')
    bout.channel.recv_exit_status()

    sftp = ssh.open_sftp()
    with sftp.open(FRONTEND, "rb") as f:
        cur = f.read().decode("utf-8")

    if uninstall:
        new_src = strip_alttab_blocks(cur)
        tmp_remote = FRONTEND + ".alttabtmp"
        with sftp.open(tmp_remote, "wb") as f:
            f.write(new_src.replace("\r\n", "\n").encode("utf-8"))
        sftp.close()
        cmd = (
            f'rm -f "{FLAG}"; pkill -f "task_daemon.py" 2>/dev/null || true; '
            f'sh -n "{tmp_remote}" && chmod +x "{tmp_remote}" && mv "{tmp_remote}" "{FRONTEND}" '
            f'&& sh -n "{FRONTEND}" && sync && echo "ALTTAB_HOOK_REMOVED_OK"'
        )
        _, out, err = ssh.exec_command(cmd)
        print(out.read().decode("utf-8", "ignore").strip())
        e = err.read().decode("utf-8", "ignore").strip()
        ssh.close()
        if e:
            print("STDERR:", e)
            sys.exit(1)
        return

    patched = patch_frontend_source(cur)
    tmp_remote = FRONTEND + ".alttabtmp"
    with sftp.open(tmp_remote, "wb") as f:
        f.write(patched.replace("\r\n", "\n").encode("utf-8"))
    try:
        with sftp.open(FLAG, "wb") as f:
            f.write(b"1\n")
    except OSError:
        pass
    sftp.close()

    cmd = (
        f'sh -n "{tmp_remote}" && chmod +x "{tmp_remote}" && mv "{tmp_remote}" "{FRONTEND}" '
        f'&& sh -n "{FRONTEND}" && sync && echo "ALTTAB_HOOK_INSTALLED_OK"'
    )
    _, out, err = ssh.exec_command(cmd)
    print(out.read().decode("utf-8", "ignore").strip())
    e = err.read().decode("utf-8", "ignore").strip()
    rc = out.channel.recv_exit_status()
    ssh.close()
    if e or rc != 0:
        print("STDERR:", e)
        sys.exit(1)


if __name__ == "__main__":
    main()
