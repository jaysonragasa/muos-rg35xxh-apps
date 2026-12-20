#!/bin/sh
# HELP: Philippine Online Radio Player (807 Stations) — Supports Background Playback & ALT+TAB
# ICON: music

. /opt/muos/script/var/func.sh

echo app >/tmp/act_go
echo ondemand > "$(GET_VAR "device" "cpu/governor")" 2>/dev/null || true

# Clean up any lingering UI/FFT instances (preserve live background mpv so UI can re-attach seamlessly!)
pkill -9 -f "ph_radio.py" 2>/dev/null
pkill -9 -f "pw-record.*stream.capture.sink" 2>/dev/null

SETUP_SDL_ENVIRONMENT
SET_VAR "system" "foreground_process" "python3"

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
export XDG_RUNTIME_DIR="/var/run"
export PIPEWIRE_RUNTIME_DIR="/var/run"

python3 "$APP_DIR/ph_radio.py" 2>"$APP_DIR/ph_radio_err.log"

# Always stop FFT capture on exit; keep mpv alive when Background Playback / ALT+TAB is active!
pkill -f "pw-record.*stream.capture.sink" 2>/dev/null
if [ ! -f /tmp/ph_radio_bg_keep ]; then
	pkill -f "ph_radio_mpv.sock" 2>/dev/null
fi
unset SDL_ASSERT SDL_HQ_SCALER SDL_ROTATION SDL_BLITTER_DISABLED
