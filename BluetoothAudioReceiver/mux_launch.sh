#!/bin/sh
# HELP: Bluetooth A2DP Audio Receiver (Use Anbernic as a Wireless Speaker for Spotify / Phone)
# ICON: bluetooth

. /opt/muos/script/var/func.sh

echo app >/tmp/act_go
echo ondemand > "$(GET_VAR "device" "cpu/governor")"

# Clean up any lingering instances of this app
pkill -9 -f "bt_receiver.py" 2>/dev/null
pkill -9 -x "bluetoothctl" 2>/dev/null
pkill -9 -f "pw-record.*stream.capture.sink" 2>/dev/null

SETUP_SDL_ENVIRONMENT
SET_VAR "system" "foreground_process" "python3"

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
export XDG_RUNTIME_DIR="/var/run"
export PIPEWIRE_RUNTIME_DIR="/var/run"

python3 "$APP_DIR/bt_receiver.py" 2>"$APP_DIR/bt_receiver_err.log"

pkill -f "pw-record.*stream.capture.sink" 2>/dev/null
unset SDL_ASSERT SDL_HQ_SCALER SDL_ROTATION SDL_BLITTER_DISABLED
