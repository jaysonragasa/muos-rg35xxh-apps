#!/bin/sh
# HELP: ROM Downloader — Download & Auto-Extract ROMs for Anbernic muOS
# ICON: archive

. /opt/muos/script/var/func.sh

APP_DIR="$1"
[ -z "$APP_DIR" ] && APP_DIR="$(cd "$(dirname "$0")" && pwd)"

echo app >/tmp/act_go
GOV_PATH="/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor"
[ -w "$GOV_PATH" ] && echo "ondemand" >"$GOV_PATH" 2>/dev/null

export XDG_RUNTIME_DIR="/var/run"
export PIPEWIRE_RUNTIME_DIR="/var/run"
export SDL_GAMECONTROLLERCONFIG_FILE="/usr/lib/gamecontrollerdb.txt"

cd "$APP_DIR" || exit 1
python3 "$APP_DIR/rom_downloader.py" 2>"$APP_DIR/romdl_err.log"
sync
