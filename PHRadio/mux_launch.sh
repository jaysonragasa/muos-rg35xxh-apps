#!/bin/sh
# HELP: Philippine Online Radio Player (807 Stations)
# ICON: music

. /opt/muos/script/var/func.sh

echo app >/tmp/act_go
echo performance > "$(GET_VAR "device" "cpu/governor")"

# Clean up any lingering instances
pkill -9 -f "ph_radio.py" 2>/dev/null
pkill -9 -f "ph_radio_mpv.sock" 2>/dev/null
pkill -9 -f "pw-record.*stream.capture.sink" 2>/dev/null

SETUP_SDL_ENVIRONMENT
SET_VAR "system" "foreground_process" "python3"

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
export XDG_RUNTIME_DIR="/var/run"
export PIPEWIRE_RUNTIME_DIR="/var/run"

python3 "$APP_DIR/ph_radio.py" 2>"$APP_DIR/ph_radio_err.log"

# Ensure mpv and pw-record are stopped on exit
pkill -f "ph_radio_mpv.sock" 2>/dev/null
pkill -f "pw-record.*stream.capture.sink" 2>/dev/null
unset SDL_ASSERT SDL_HQ_SCALER SDL_ROTATION SDL_BLITTER_DISABLED
