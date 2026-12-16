#!/bin/sh
# HELP: MuOS Live Tiles — Live Tiles, Open-Meteo Weather, News, MuBox Games & App Launcher
# ICON: app

. /opt/muos/script/var/func.sh

echo app >/tmp/act_go
echo ondemand > "$(GET_VAR "device" "cpu/governor")" 2>/dev/null || true

pkill -9 -f "win8.py" 2>/dev/null
rm -f /tmp/win8_next_act

SETUP_SDL_ENVIRONMENT
SET_VAR "system" "foreground_process" "python3"

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
export XDG_RUNTIME_DIR="/var/run"
export PIPEWIRE_RUNTIME_DIR="/var/run"

python3 "$APP_DIR/win8.py" 2>"$APP_DIR/win8_err.log"

unset SDL_ASSERT SDL_HQ_SCALER SDL_ROTATION SDL_BLITTER_DISABLED
