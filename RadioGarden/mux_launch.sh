#!/bin/sh
# HELP: Earth Radio — Live 3D Global Radio Globe (12,845 Cities)
# ICON: music

. /opt/muos/script/var/func.sh

echo app >/tmp/act_go
echo performance > "$(GET_VAR "device" "cpu/governor")"

# Clean up any lingering instances or legacy Radio Garden folder
pkill -9 -f "radio_garden.py" 2>/dev/null
pkill -9 -f "radio_garden_mpv.sock" 2>/dev/null
pkill -9 -f "pw-record.*stream.capture.sink" 2>/dev/null
rm -rf "/mnt/mmc/MUOS/application/Radio Garden" 2>/dev/null

SETUP_SDL_ENVIRONMENT
SET_VAR "system" "foreground_process" "python3"

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
export XDG_RUNTIME_DIR="/var/run"
export PIPEWIRE_RUNTIME_DIR="/var/run"

python3 "$APP_DIR/radio_garden.py" 2>"$APP_DIR/radio_garden_err.log"

pkill -f "radio_garden_mpv.sock" 2>/dev/null
pkill -f "pw-record.*stream.capture.sink" 2>/dev/null
unset SDL_ASSERT SDL_HQ_SCALER SDL_ROTATION SDL_BLITTER_DISABLED
