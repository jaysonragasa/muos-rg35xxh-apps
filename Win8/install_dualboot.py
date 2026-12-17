#!/usr/bin/env python3
"""
Install (or --uninstall) the safe, reversible MuOS Live Tiles Dual-Boot Manager hook
into /opt/muos/script/mux/frontend.sh on Anbernic RG35XX H (muOS).

Safety guarantees:
  1. Preserves an untouched backup at /opt/muos/script/mux/frontend.sh.bak
  2. Syntax-validates the patched script with `sh -n` BEFORE replacing frontend.sh
  3. Controlled by /mnt/mmc/MUOS/application/MuOS Live Tiles/boot_manager.enabled
     (deleting that file on SD card or toggling OFF in Settings disables dual-boot)
  4. Any error in boot_manager.py falls through safely to stock muOS launcher
"""

import os
import sys
import paramiko

HOST = os.environ.get("ANBERNIC_HOST", "192.168.137.68")
USER = os.environ.get("ANBERNIC_USER", "root")
PASS = os.environ.get("ANBERNIC_PASS", "root")

FRONTEND = "/opt/muos/script/mux/frontend.sh"
BACKUP   = "/opt/muos/script/mux/frontend.sh.bak"
FLAG     = "/mnt/mmc/MUOS/application/MuOS Live Tiles/boot_manager.enabled"

BOOT_HOOK = """# WIN8_DUALBOOT_START
WIN8_DIR="/mnt/mmc/MUOS/application/MuOS Live Tiles"
if [ $SKIP -eq 0 ] && [ -f "$WIN8_DIR/boot_manager.enabled" ] && [ -f "$WIN8_DIR/boot_manager.py" ]; then
\trm -f /tmp/boot_choice /tmp/win8_next_act /tmp/win8_from_boot
\tSETUP_SDL_ENVIRONMENT
\tSET_VAR "system" "foreground_process" "python3"
\tXDG_RUNTIME_DIR="/var/run" PIPEWIRE_RUNTIME_DIR="/var/run" python3 "$WIN8_DIR/boot_manager.py" 2>"$WIN8_DIR/boot_err.log" || true
\tunset SDL_ASSERT SDL_HQ_SCALER SDL_ROTATION SDL_BLITTER_DISABLED
\tBOOT_CHOICE="muos"
\t[ -s /tmp/boot_choice ] && IFS= read -r BOOT_CHOICE </tmp/boot_choice
\trm -f /tmp/boot_choice
\tcase "$BOOT_CHOICE" in
\t\t"win8")
\t\t\tprintf '%s\\n' "$WIN8_DIR" >"$APP_GO"
\t\t\techo app >"$ACT_GO"
\t\t\techo 1 >/tmp/win8_from_boot
\t\t\t;;
\t\t"win31")
\t\t\tprintf '%s\\n' "/mnt/mmc/MUOS/application/Win3.1.Clone" >"$APP_GO"
\t\t\techo app >"$ACT_GO"
\t\t\techo 1 >/tmp/win8_from_boot
\t\t\t;;
\t\t*)
\t\t\techo launcher >"$ACT_GO"
\t\t\t;;
\tesac
fi
# WIN8_DUALBOOT_END

"""

LAUNCHER_TARGET = '\t\t\t"launcher")\n'
LAUNCHER_REPLACEMENT = """\t\t\t"launcher")
\t\t\t\t# WIN8_RETURN_START
\t\t\t\tif [ -f /tmp/win8_return_on_launcher ] && [ -f "/mnt/mmc/MUOS/application/MuOS Live Tiles/mux_launch.sh" ]; then
\t\t\t\t\trm -f /tmp/win8_return_on_launcher
\t\t\t\t\tprintf '%s\\n' "/mnt/mmc/MUOS/application/MuOS Live Tiles" >"$APP_GO"
\t\t\t\t\techo app >"$ACT_GO"
\t\t\t\t\tcontinue
\t\t\t\tfi
\t\t\t\t# WIN8_RETURN_END
"""

APP_TARGET = '\t\t\t\t\t"$RUN_APP"/mux_launch.sh "$RUN_APP"\n\t\t\t\t\techo appmenu >$ACT_GO'
APP_REPLACEMENT = """\t\t\t\t\t"$RUN_APP"/mux_launch.sh "$RUN_APP"
\t\t\t\t\t# WIN8_ACTION_ROUTE_START
\t\t\t\t\tif [ -s /tmp/win8_next_act ]; then
\t\t\t\t\t\tIFS= read -r NEXT_ACT </tmp/win8_next_act
\t\t\t\t\t\trm -f /tmp/win8_next_act
\t\t\t\t\t\t[ -f /tmp/win8_return_on_launcher ] || rm -f /tmp/win8_from_boot
\t\t\t\t\t\tprintf '%s\\n' "$NEXT_ACT" >"$ACT_GO"
\t\t\t\t\telif [ -f /tmp/win8_from_boot ]; then
\t\t\t\t\t\trm -f /tmp/win8_from_boot
\t\t\t\t\t\techo launcher >"$ACT_GO"
\t\t\t\t\telse
\t\t\t\t\t\techo appmenu >$ACT_GO
\t\t\t\t\tfi
\t\t\t\t\t# WIN8_ACTION_ROUTE_END"""


def main():
    uninstall = "--uninstall" in sys.argv
    print(f"Connecting to {USER}@{HOST}...")
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(HOST, username=USER, password=PASS, timeout=15)

    if uninstall:
        cmd = (
            f'rm -f "{FLAG}"; '
            f'if [ -f "{BACKUP}" ]; then cp "{BACKUP}" "{FRONTEND}" && chmod +x "{FRONTEND}" && sh -n "{FRONTEND}" && echo "RESTORED_OK"; '
            f'else echo "NO_BACKUP_FOUND"; fi'
        )
        _, out, err = ssh.exec_command(cmd)
        print(out.read().decode("utf-8", "ignore"))
        e = err.read().decode("utf-8", "ignore").strip()
        if e:
            print("STDERR:", e)
        ssh.close()
        return

    # Ensure untouched original backup exists first
    _, bout, _ = ssh.exec_command(f'[ -f "{BACKUP}" ] || cp -p "{FRONTEND}" "{BACKUP}"')
    bout.channel.recv_exit_status()

    sftp = ssh.open_sftp()
    # Always patch cleanly from the untouched backup so re-runs are 100% idempotent!
    with sftp.open(BACKUP, "rb") as f:
        orig = f.read().decode("utf-8")

    MAIN_LOOP_ANCHOR = 'SET_VAR "system" "start_time" "$START_TIME"\n\nwhile :; do\n'
    if MAIN_LOOP_ANCHOR not in orig:
        raise RuntimeError("Could not find main loop anchor in frontend.sh")
    if LAUNCHER_TARGET not in orig:
        raise RuntimeError("Could not find launcher anchor in frontend.sh")
    if APP_TARGET not in orig:
        raise RuntimeError("Could not find app launch anchor in frontend.sh")

    patched = orig.replace(
        MAIN_LOOP_ANCHOR,
        'SET_VAR "system" "start_time" "$START_TIME"\n\n' + BOOT_HOOK + "while :; do\n",
        1,
    )
    patched = patched.replace(LAUNCHER_TARGET, LAUNCHER_REPLACEMENT, 1)
    patched = patched.replace(APP_TARGET, APP_REPLACEMENT, 1)

    tmp_remote = FRONTEND + ".win8tmp"
    with sftp.open(tmp_remote, "wb") as f:
        f.write(patched.replace("\r\n", "\n").encode("utf-8"))

    # Enable the SD-card toggle flag
    with sftp.open(FLAG, "wb") as f:
        f.write(b"1\n")
    sftp.close()

    # Validate syntax with `sh -n` BEFORE atomically replacing frontend.sh!
    cmd = (
        f'sh -n "{tmp_remote}" && chmod +x "{tmp_remote}" && mv "{tmp_remote}" "{FRONTEND}" '
        f'&& sh -n "{FRONTEND}" && echo "DUALBOOT_HOOK_INSTALLED_OK"'
    )
    _, out, err = ssh.exec_command(cmd)
    print(out.read().decode("utf-8", "ignore"))
    e = err.read().decode("utf-8", "ignore").strip()
    if e:
        print("STDERR:", e)
        sys.exit(1)
    ssh.close()


if __name__ == "__main__":
    main()
