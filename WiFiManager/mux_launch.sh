#!/bin/sh
# HELP: Standalone Wi-Fi Scanner & Profile Manager
# ICON: muxnetscan

. /opt/muos/script/var/func.sh

echo app >/tmp/act_go
echo ondemand > "$(GET_VAR "device" "cpu/governor")"

# Terminate any lingering browser or Xorg processes
pkill -9 -f "web_browser.*/browser.py" 2>/dev/null
pkill -9 -f "matchbox-window-manager" 2>/dev/null
pkill -9 -f "Xorg.*:0" 2>/dev/null
pkill -9 -f "native_wifi.py" 2>/dev/null

SETUP_SDL_ENVIRONMENT
SET_VAR "system" "foreground_process" "python3"

APP_DIR="$(cd "$(dirname "$0")" && pwd)"

# Run pure native standalone SDL2 Wi-Fi application (ZERO WebKit, ZERO Xorg)
if [ -f "$APP_DIR/native_wifi.py" ]; then
    python3 "$APP_DIR/native_wifi.py"
elif [ -f "/mnt/mmc/MUOS/application/WiFi Manager/native_wifi.py" ]; then
    python3 "/mnt/mmc/MUOS/application/WiFi Manager/native_wifi.py"
elif [ -f "/mnt/mmc/native_wifi.py" ]; then
    python3 /mnt/mmc/native_wifi.py
fi

unset SDL_ASSERT SDL_HQ_SCALER SDL_ROTATION SDL_BLITTER_DISABLED
