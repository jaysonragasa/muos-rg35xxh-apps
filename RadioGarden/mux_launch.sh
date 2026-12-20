#!/bin/sh
# HELP: Earth Radio — Live 3D Global Radio Globe (12,845 Cities) — Supports Background Playback & ALT+TAB
# ICON: music

. /opt/muos/script/var/func.sh

echo app >/tmp/act_go
echo ondemand > "$(GET_VAR "device" "cpu/governor")" 2>/dev/null || true

# Clean up any lingering UI/FFT instances (preserve live background mpv so UI can re-attach seamlessly!)
pkill -9 -f "radio_garden.py" 2>/dev/null
pkill -9 -f "pw-record.*stream.capture.sink" 2>/dev/null
rm -rf "/mnt/mmc/MUOS/application/Radio Garden" 2>/dev/null

SETUP_SDL_ENVIRONMENT
SET_VAR "system" "foreground_process" "python3"

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
export XDG_RUNTIME_DIR="/var/run"
export PIPEWIRE_RUNTIME_DIR="/var/run"

python3 "$APP_DIR/radio_garden.py" 2>"$APP_DIR/radio_garden_err.log"

pkill -f "pw-record.*stream.capture.sink" 2>/dev/null
if [ ! -f /tmp/earth_radio_bg_keep ]; then
	pkill -f "radio_garden_mpv.sock" 2>/dev/null
fi
unset SDL_ASSERT SDL_HQ_SCALER SDL_ROTATION SDL_BLITTER_DISABLED
