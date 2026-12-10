#!/bin/sh
# HELP: Windows 3.1 — KRNL386 Multitasking OS & Microsoft SkiFree
# ICON: app

. /opt/muos/script/var/func.sh

echo app >/tmp/act_go
echo performance > "$(GET_VAR "device" "cpu/governor")"

pkill -9 -f "win31.py" 2>/dev/null

SETUP_SDL_ENVIRONMENT
SET_VAR "system" "foreground_process" "python3"

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
export XDG_RUNTIME_DIR="/var/run"
export PIPEWIRE_RUNTIME_DIR="/var/run"

python3 "$APP_DIR/win31.py" 2>"$APP_DIR/win31_err.log"

unset SDL_ASSERT SDL_HQ_SCALER SDL_ROTATION SDL_BLITTER_DISABLED
