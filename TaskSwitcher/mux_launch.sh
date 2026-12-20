#!/bin/sh
# HELP: ALT+TAB Task Switcher & Background App Manager (Global MENU+R1 Hotkey)
# ICON: app

. /opt/muos/script/var/func.sh

echo app >/tmp/act_go
echo ondemand > "$(GET_VAR "device" "cpu/governor")" 2>/dev/null || true

pkill -9 -f "switcher_ui.py" 2>/dev/null

SETUP_SDL_ENVIRONMENT
SET_VAR "system" "foreground_process" "python3"

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
export XDG_RUNTIME_DIR="/var/run"
export PIPEWIRE_RUNTIME_DIR="/var/run"

python3 "$APP_DIR/switcher_ui.py" --standalone 2>"$APP_DIR/switcher_err.log"

unset SDL_ASSERT SDL_HQ_SCALER SDL_ROTATION SDL_BLITTER_DISABLED
