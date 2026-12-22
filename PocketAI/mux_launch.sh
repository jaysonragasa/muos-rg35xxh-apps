#!/bin/sh
# HELP: Pocket AI — 100% Offline Local LLM Chat (llama.cpp ARM64 + Tiny GGUF Models)
# ICON: app

. /opt/muos/script/var/func.sh

echo app >/tmp/act_go
echo ondemand > "$(GET_VAR "device" "cpu/governor")" 2>/dev/null || true

pkill -9 -f "pocket_ai.py" 2>/dev/null
pkill -9 -f "llama-server.*18088" 2>/dev/null

SETUP_SDL_ENVIRONMENT
SET_VAR "system" "foreground_process" "python3"

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
export XDG_RUNTIME_DIR="/var/run"
export PIPEWIRE_RUNTIME_DIR="/var/run"
export LD_LIBRARY_PATH="$APP_DIR/bin:${LD_LIBRARY_PATH:-}"

python3 "$APP_DIR/pocket_ai.py" 2>"$APP_DIR/pocket_ai_err.log"

pkill -f "llama-server.*18088" 2>/dev/null
unset SDL_ASSERT SDL_HQ_SCALER SDL_ROTATION SDL_BLITTER_DISABLED
