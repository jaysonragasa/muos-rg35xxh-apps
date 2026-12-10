#!/bin/sh
# HELP: File Explorer — Windows-Style File Manager with Folder Tree
# ICON: dingux

. /opt/muos/script/var/func.sh

echo app >/tmp/act_go
echo performance > "$(GET_VAR "device" "cpu/governor")"

# Clean up any lingering instances or audio preview processes
pkill -9 -f "file_explorer.py" 2>/dev/null
pkill -9 -f "fe_audio_mpv.sock" 2>/dev/null

SETUP_SDL_ENVIRONMENT
SET_VAR "system" "foreground_process" "python3"

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
export XDG_RUNTIME_DIR="/var/run"
export PIPEWIRE_RUNTIME_DIR="/var/run"

python3 "$APP_DIR/file_explorer.py" 2>"$APP_DIR/file_explorer_err.log"

pkill -f "fe_audio_mpv.sock" 2>/dev/null
unset SDL_ASSERT SDL_HQ_SCALER SDL_ROTATION SDL_BLITTER_DISABLED
