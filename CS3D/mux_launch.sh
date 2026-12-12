#!/bin/sh
# HELP: Counter-Strike 3D — 5v5 Tactical FPS with Smart CT/T Bots, Buy Menu, AWP Scope & C4 Bomb
# ICON: game

. /opt/muos/script/var/func.sh

echo app >/tmp/act_go
echo ondemand > "$(GET_VAR "device" "cpu/governor")"

pkill -9 -f "cs3d.py" 2>/dev/null

SETUP_SDL_ENVIRONMENT
SET_VAR "system" "foreground_process" "python3"

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
export XDG_RUNTIME_DIR="/var/run"
export PIPEWIRE_RUNTIME_DIR="/var/run"

python3 "$APP_DIR/cs3d.py" 2>"$APP_DIR/cs3d_err.log"

rm -rf /tmp/cs3d_sfx 2>/dev/null
unset SDL_ASSERT SDL_HQ_SCALER SDL_ROTATION SDL_BLITTER_DISABLED
